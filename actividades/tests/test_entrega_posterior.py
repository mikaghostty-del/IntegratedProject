"""Primera evidencia posterior por HTTP, sin exigir asignación ni edad máxima."""
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, OperationalError
from django.urls import reverse

from actividades.models import Actividad, Evidencia, Validacion
from cuentas.validadores import Rol
from .base import BaseActividades, HOY, crear_usuario, imagen_png


class EntregaPosteriorTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.actividad = self.crear_actividad(fecha=HOY - timedelta(days=8),
                                               tipo_declarado="ejecucion", beneficiario_declarado="otro")
        self.url = reverse("actividades:entregar", args=[self.actividad.pk])
        self.client.force_login(self.funcionario)

    def estado(self):
        return (
            [list(modelo.objects.order_by("pk").values())
             for modelo in (Actividad, Evidencia, Validacion)],
            set(Path(settings.MEDIA_ROOT).rglob("*")),
            Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).count(),
        )

    def test_primera_foto_antigua_visible_pendiente_y_protegida(self):
        antes = list(Actividad.objects.values())
        listado = reverse("actividades:mis_actividades")
        self.assertContains(self.client.get(listado), self.url)
        self.assertContains(self.client.get(self.url), "foto")
        respuesta = self.client.post(self.url, {
            "foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro", "estado": "aprobada",
            "validador": self.delegado.pk, "funcionario": self.delegado.pk})
        self.assertRedirects(respuesta, listado, fetch_redirect_response=False)
        self.assertEqual(list(Actividad.objects.values()), antes)
        evidencia = Evidencia.objects.get(actividad=self.actividad)
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertIsNone(evidencia.validador_id)
        self.assertIsNone(evidencia.validada_en)
        self.assertEqual(evidencia.observacion, "")
        self.assertEqual(Validacion.objects.count(), 0)
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 0)
        self.assertNotContains(self.client.get(listado), self.url)
        foto = reverse("actividades:archivo_evidencia", args=[evidencia.pk])
        respuesta = self.client.get(foto)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(b"".join(respuesta.streaming_content).startswith(b"\x89PNG"))
        respuesta.close()
        self.client.force_login(self.delegado)
        self.assertContains(self.client.get(reverse("actividades:cola_validacion")),
                            self.actividad.codigo)
        respuesta = self.client.get(foto)
        self.assertEqual(respuesta.status_code, 200)
        respuesta.close()
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(foto).status_code, 404)

    def test_otros_duenos_delegaciones_y_roles_no_mutan(self):
        otro = crear_usuario("otro.posterior@example.com", Rol.FUNCIONARIO,
                             self.delegacion, self.cargo)
        ajeno = crear_usuario("ajeno.posterior@example.com", Rol.FUNCIONARIO,
                              self.otra_delegacion, self.cargo)
        antes = self.estado()
        for usuario, codigo in ((otro, 404), (ajeno, 404), (self.delegado, 403),
                                (self.delegado_ajeno, 403), (self.coordinador, 403),
                                (self.administrador, 403)):
            with self.subTest(rol=usuario.rol, usuario=usuario.pk):
                self.client.force_login(usuario)
                self.assertEqual(self.client.get(self.url).status_code, codigo)
                self.assertEqual(self.client.post(
                    self.url, {"foto": imagen_png()}).status_code, codigo)
                self.assertEqual(self.estado(), antes)

    def test_imagen_y_periodo_rechazados_sin_cambios(self):
        antes = self.estado()
        for archivo in (SimpleUploadedFile("falsa.png", b"no imagen", "image/png"),
                        imagen_png("foto.gif")):
            respuesta = self.client.post(self.url, {"foto": archivo})
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn("foto", respuesta.context["form"].errors)
            self.assertEqual(self.estado(), antes)
        self.periodo.abierto = False
        self.periodo.save()
        self.assertContains(self.client.post(self.url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}),
                            "El período de esta actividad está cerrado.")
        self.assertEqual(self.estado(), antes)

    def test_duplicada_y_conflictos_sin_cambios(self):
        antes = self.estado()
        for error in (IntegrityError("UNIQUE constraint failed"),
                      OperationalError("database is locked")):
            with self.subTest(error=error), patch(
                    "actividades.servicios.Evidencia.save", side_effect=error):
                self.assertContains(self.client.post(self.url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}),
                                    "La entrega cambió. Recargue antes de reintentar.",
                                    status_code=409)
                self.assertEqual(self.estado(), antes)
        self.assertEqual(self.client.post(self.url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}).status_code, 302)
        antes = self.estado()
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.post(self.url, {"foto": imagen_png()}).status_code, 404)
        self.assertEqual(self.estado(), antes)

    def test_dueno_inactivo_no_entrega(self):
        antes = self.estado()
        self.funcionario.is_active = False
        self.funcionario.save()
        respuesta = self.client.post(self.url, {"foto": imagen_png()})
        self.assertRedirects(respuesta, reverse("cuentas:login") + "?next=" + self.url,
                             fetch_redirect_response=False)
        self.assertEqual(self.estado(), antes)
