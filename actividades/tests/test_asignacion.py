"""Asignación y entrega inicial por las interfaces públicas."""
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, OperationalError
from django.urls import reverse

from actividades.models import Actividad, Evidencia, Validacion
from cuentas.validadores import Rol
from .base import BaseActividades, HOY, crear_usuario, imagen_png


class AsignacionTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))

    def estado_guardado(self):
        return [list(modelo.objects.order_by("pk").values())
                for modelo in (Actividad, Evidencia, Validacion)]

    def test_imagen_invalida_no_muta_y_foto_real_se_acepta(self):
        actividad = self.actividad_asignada()
        self.crear_evidencia()
        antes = self.estado_guardado()
        self.client.force_login(self.funcionario)
        url = reverse("actividades:entregar", args=[actividad.pk])
        respuesta = self.client.post(url, {"foto": SimpleUploadedFile(
            "falsa.png", b"no es una imagen", content_type="image/png")})
        self.assertContains(respuesta, "Envíe una imagen válida. El fichero que ha enviado no era una imagen o se trataba de una imagen corrupta.")
        self.assertEqual(self.estado_guardado(), antes)
        self.assertEqual(self.client.post(url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}).status_code, 302)

    def test_sesiones_revocadas_no_mutan(self):
        actividad = self.actividad_asignada()
        self.crear_evidencia()
        antes = self.estado_guardado()
        for usuario, url, datos in (
            (self.delegado, reverse("actividades:asignar"), self.datos()),
            (self.funcionario, reverse("actividades:entregar", args=[actividad.pk]),
             {"foto": imagen_png()}),
        ):
            self.client.force_login(usuario)
            usuario.is_active = False
            usuario.save()
            usuario.is_active = True
            usuario.save()
            respuesta = self.client.post(url, datos)
            self.assertRedirects(respuesta, reverse("cuentas:login") + "?next=" + url,
                                 fetch_redirect_response=False)
            self.assertNotIn("_auth_user_id", self.client.session)
            self.assertEqual(self.estado_guardado(), antes)

    def test_limites_inclusivos_y_aprobacion_falsificada(self):
        for fecha in (self.periodo.fecha_inicio, self.periodo.fecha_fin):
            self.client.force_login(self.delegado)
            antes = self.estado_guardado()
            with patch("django.utils.timezone.localdate", return_value=fecha):
                respuesta = self.asignar(fecha=fecha.isoformat(), estado="aprobada",
                                         validador=self.delegado.pk, asignada_por=self.delegado_ajeno.pk)
            self.assertEqual(respuesta.status_code, 302)
            actividad = Actividad.objects.latest("pk")
            self.assertEqual(actividad.asignada_por, self.delegado)
            self.assertEqual(actividad.fecha, fecha)
            self.assertEqual(Evidencia.objects.count(), len(antes[1]))
            self.client.force_login(self.funcionario)
            respuesta = self.client.post(reverse("actividades:entregar", args=[actividad.pk]),
                                         {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro", "estado": "aprobada",
                                          "validador": self.delegado.pk, "observacion": "Aprobada"})
            self.assertEqual(respuesta.status_code, 302)
            evidencia = Evidencia.objects.get(actividad=actividad)
            self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
            self.assertIsNone(evidencia.validador_id)
            self.assertIsNone(evidencia.validada_en)
            self.assertEqual(evidencia.observacion, "")
            self.assertEqual(Validacion.objects.count(), 0)

    def test_conflictos_entrega_no_mutan(self):
        actividad = self.actividad_asignada()
        self.crear_evidencia()
        antes = self.estado_guardado()
        self.client.force_login(self.funcionario)
        for error in (IntegrityError("UNIQUE constraint failed"),
                      OperationalError("database is locked")):
            with self.subTest(error=error), patch(
                    "actividades.servicios.Evidencia.save", side_effect=error):
                respuesta = self.client.post(reverse("actividades:entregar", args=[actividad.pk]),
                                             {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"})
                self.assertContains(respuesta, "La entrega cambió. Recargue antes de reintentar.",
                                    status_code=409)
                self.assertEqual(self.estado_guardado(), antes)

    def datos(self, **cambios):
        datos = dict(funcionario=self.funcionario.pk, item=self.item.pk,
                     fecha=HOY.isoformat(), descripcion="Visita asignada")
        datos.update(cambios)
        return datos

    def asignar(self, **cambios):
        return self.client.post(reverse("actividades:asignar"), self.datos(**cambios))

    def sin_cambios(self, respuesta, estado=200):
        self.assertEqual(respuesta.status_code, estado)
        self.assertEqual((Actividad.objects.count(), Evidencia.objects.count(),
                          Validacion.objects.count()), (0, 0, 0))

    def test_asigna_solo_actividad_canonica(self):
        self.client.force_login(self.delegado)
        respuesta = self.asignar()
        self.assertRedirects(respuesta, reverse("actividades:asignar"), fetch_redirect_response=False)
        self.assertContains(self.client.get(respuesta.url), "Actividad ACT-2026-000001 asignada.")
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(actividad.asignada_por, self.delegado)
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)

    def test_rechaza_destinatarios_fuera_de_alcance(self):
        inactivo = crear_usuario("inactivo@example.com", Rol.FUNCIONARIO,
                                 self.delegacion, self.cargo)
        inactivo.is_active = False
        inactivo.save()
        ajeno = crear_usuario("ajeno@example.com", Rol.FUNCIONARIO,
                             self.otra_delegacion, self.cargo)
        self.client.force_login(self.delegado)
        for usuario in (inactivo, ajeno, self.delegado):
            with self.subTest(usuario=usuario):
                respuesta = self.asignar(funcionario=usuario.pk)
                self.sin_cambios(respuesta)
                self.assertContains(respuesta, "Escoja una opción válida. Esa opción no está entre las disponibles.")

    def test_roles_no_autorizados(self):
        for usuario in (self.funcionario, self.coordinador, self.administrador):
            self.client.force_login(usuario)
            self.sin_cambios(self.asignar(), 403)

    def test_items_y_periodo(self):
        self.client.force_login(self.delegado)
        for item in (self.item_otra_delegacion, self.item_otro_cargo):
            self.sin_cambios(self.asignar(item=item.pk))
        self.item.activo = False
        self.item.save()
        self.sin_cambios(self.asignar())
        self.item.activo = True
        self.item.save()
        for fecha in ("2026-09-30", "2027-01-01"):
            respuesta = self.asignar(fecha=fecha)
            self.sin_cambios(respuesta)
            self.assertContains(respuesta, "La fecha debe caer dentro de un período abierto.")
        self.periodo.abierto = False
        self.periodo.save()
        self.sin_cambios(self.asignar())

    def actividad_asignada(self):
        self.client.force_login(self.delegado)
        self.asignar()
        return Actividad.objects.get()

    def test_entrega_revision_y_correccion_canonicas(self):
        actividad = self.actividad_asignada()
        url = reverse("actividades:entregar", args=[actividad.pk])
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")), url)
        self.assertEqual(self.client.post(url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}).status_code, 302)
        evidencia = Evidencia.objects.get()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertEqual(self.client.post(url, {"foto": imagen_png()}).status_code, 404)
        self.client.force_login(self.delegado)
        revision = reverse("actividades:validar", args=[evidencia.pk])
        self.assertEqual(self.client.post(revision, {"accion": "rechazar", "observacion": "Repetir"}).status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(reverse("actividades:corregir", args=[evidencia.pk]), {"foto": imagen_png()}).status_code, 302)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(revision, {"accion": "aprobar"}).status_code, 302)
        self.assertEqual(Validacion.objects.count(), 2)
        self.assertEqual(Actividad.objects.get().codigo, actividad.codigo)

    def test_entrega_protegida_y_validada(self):
        actividad = self.actividad_asignada()
        url = reverse("actividades:entregar", args=[actividad.pk])
        otro = crear_usuario("otro@example.com", Rol.FUNCIONARIO, self.delegacion, self.cargo)
        for usuario, estado in ((otro, 404), (self.delegado, 403),
                                (self.coordinador, 403), (self.administrador, 403)):
            self.client.force_login(usuario)
            self.assertEqual(self.client.post(url, {"foto": imagen_png()}).status_code, estado)
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.post(url, {}), "Este campo es obligatorio.")
        self.periodo.abierto = False
        self.periodo.save()
        self.assertContains(self.client.post(url, {"foto": imagen_png(), "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}), "El período de esta actividad está cerrado.")
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)
        self.assertEqual(Actividad.objects.get().codigo, actividad.codigo)

    def test_registro_propio_admite_foto_opcional_sin_asignacion(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)
        datos = self.datos(tipo_declarado="ejecucion", beneficiario_declarado="otro")
        self.assertEqual(self.client.post(reverse("actividades:registrar"), datos).status_code, 302)
        self.assertIsNone(Actividad.objects.get().asignada_por)
        self.assertEqual(Evidencia.objects.count(), 0)
        datos["foto"] = imagen_png()
        self.assertEqual(self.client.post(reverse("actividades:registrar"), datos).status_code, 302)
        self.assertFalse(Actividad.objects.filter(asignada_por__isnull=False).exists())
        self.assertEqual(Evidencia.objects.count(), 1)
