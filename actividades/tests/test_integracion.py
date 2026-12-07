"""Regresión del recorrido HTTP completo con usuarios ficticios y CSRF real."""

from unittest.mock import patch

from django.test import Client

from actividades.models import Actividad, Evidencia, Validacion

from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url


class IntegracionActividades(BaseVistas):
    def instantanea(self):
        return tuple(
            list(modelo.objects.order_by("pk").values())
            for modelo in (Actividad, Evidencia, Validacion)
        )

    def entrar_con_csrf(self, usuario):
        self.client.force_login(usuario)
        self.assertEqual(self.client.get("/cuentas/inicio/", follow=True).status_code, 200)
        return self.client.cookies["csrftoken"].value

    def comprobar_foto(self, evidencia, contenido):
        respuesta = self.client.get(url("archivo_evidencia", evidencia.pk))
        try:
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta["Content-Type"], "image/png")
            self.assertEqual(b"".join(respuesta.streaming_content), contenido)
        finally:
            respuesta.close()
        self.assertTrue(respuesta.closed)

    def test_registrar_rechazar_corregir_y_aprobar_con_permisos(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client = Client(enforce_csrf_checks=True)
        token = self.entrar_con_csrf(self.funcionario)
        inicial = self.instantanea()
        respuesta = self.client.post(url("registrar"), self.datos())
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.instantanea(), inicial)
        respuesta = self.client.post(
            url("registrar"), self.datos(descripcion=" ", csrfmiddlewaretoken=token))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.instantanea(), inicial)

        foto = imagen_png()
        contenido = foto.read()
        foto.seek(0)
        respuesta = self.client.post(
            url("registrar"), self.datos(foto=foto, csrfmiddlewaretoken=token))
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        evidencia = Evidencia.objects.get(actividad=actividad)
        self.assertEqual(actividad.funcionario_id, self.funcionario.pk)
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertFalse(Validacion.objects.exists())
        self.comprobar_foto(evidencia, contenido)

        for usuario, foto_estado, decision_estado in (
            (self.companero, 404, 403),
            (self.funcionario_b, 404, 403),
            (self.delegado_ajeno, 404, 404),
            (self.administrador, 403, 403),
            (self.coordinador, 403, 403),
        ):
            with self.subTest(usuario=usuario.email):
                token = self.entrar_con_csrf(usuario)
                antes = self.instantanea()
                self.assertEqual(self.client.get(
                    url("archivo_evidencia", evidencia.pk)).status_code, foto_estado)
                respuesta = self.client.post(url("validar", evidencia.pk), {
                    "accion": "aprobar", "csrfmiddlewaretoken": token})
                self.assertEqual(respuesta.status_code, decision_estado)
                self.assertEqual(self.instantanea(), antes)

        token = self.entrar_con_csrf(self.delegado)
        self.comprobar_foto(evidencia, contenido)
        antes = self.instantanea()
        respuesta = self.client.post(url("validar", evidencia.pk), {
            "accion": "rechazar", "observacion": " ", "csrfmiddlewaretoken": token})
        self.assertContains(respuesta, "El rechazo exige un motivo.")
        self.assertEqual(self.instantanea(), antes)
        motivo = "La foto no muestra el lugar"
        respuesta = self.client.post(url("validar", evidencia.pk), {
            "accion": "rechazar", "observacion": motivo, "csrfmiddlewaretoken": token})
        self.assertRedirects(respuesta, url("cola_validacion"), fetch_redirect_response=False)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.RECHAZADA)
        self.assertEqual(evidencia.observacion, motivo)
        self.assertEqual(evidencia.validador_id, self.delegado.pk)
        self.assertIsNotNone(evidencia.validada_en)
        primera = list(Validacion.objects.order_by("pk").values())
        self.assertEqual(len(primera), 1)
        self.assertEqual(primera[0]["resultado"], Evidencia.Estado.RECHAZADA)
        self.assertEqual(primera[0]["observacion"], motivo)
        self.assertEqual(primera[0]["verificador_id"], self.delegado.pk)

        token = self.entrar_con_csrf(self.funcionario)
        self.assertContains(self.client.get(url("mis_actividades")), motivo)
        nueva = imagen_png("corregida.png")
        contenido_nuevo = nueva.read()
        nueva.seek(0)
        respuesta = self.client.post(url("corregir", evidencia.pk), {
            "foto": nueva, "csrfmiddlewaretoken": token})
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertEqual(evidencia.observacion, "")
        self.assertIsNone(evidencia.validador_id)
        self.assertIsNone(evidencia.validada_en)
        self.assertEqual(list(Validacion.objects.order_by("pk").values()), primera)
        self.assertEqual(list(Actividad.objects.values()), antes[0])
        self.comprobar_foto(evidencia, contenido_nuevo)

        token = self.entrar_con_csrf(self.delegado)
        self.comprobar_foto(evidencia, contenido_nuevo)
        respuesta = self.client.post(url("validar", evidencia.pk), {
            "accion": "aprobar", "csrfmiddlewaretoken": token})
        self.assertRedirects(respuesta, url("cola_validacion"), fetch_redirect_response=False)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.APROBADA)
        self.assertEqual(evidencia.validador_id, self.delegado.pk)
        self.assertIsNotNone(evidencia.validada_en)
        self.assertEqual(evidencia.observacion, "")
        historial = list(Validacion.objects.order_by("registrada_en", "pk").values())
        self.assertEqual(len(historial), 2)
        self.assertEqual(historial[0], primera[0])
        self.assertEqual(historial[1]["resultado"], Evidencia.Estado.APROBADA)
        self.assertEqual(historial[1]["observacion"], "")
        self.assertEqual(historial[1]["verificador_id"], self.delegado.pk)
        self.assertGreaterEqual(historial[1]["registrada_en"], historial[0]["registrada_en"])
        antes = self.instantanea()
        respuesta = self.client.post(url("validar", evidencia.pk), {
            "accion": "rechazar", "observacion": motivo, "csrfmiddlewaretoken": token})
        self.assertContains(respuesta, "Esta evidencia ya fue resuelta.", status_code=409)
        self.assertEqual(respuesta.context["error"], "Esta evidencia ya fue resuelta.")
        self.assertEqual(self.instantanea(), antes)
