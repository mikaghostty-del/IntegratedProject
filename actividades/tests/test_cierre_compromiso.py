"""Contratos HTTP de aprobación de un compromiso y su evidencia."""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.cupos import CupoDiario
from actividades.historial import CambioActividad
from actividades.models import Actividad, Evidencia, Validacion
from actividades.solicitudes import Solicitud
from .base import BaseActividades, HOY, imagen_png


class CierreCompromiso(BaseActividades):
    def setUp(self) -> None:
        """Ingresa un compromiso con foto por HTTP antes de revisarlo."""
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)
        respuesta = self.client.post(reverse("actividades:registrar"), {
            "fecha": (HOY + timedelta(days=4)).isoformat(), "item": self.item.pk,
            "descripcion": "Visita de prueba", "contacto": "Vecino Demo",
            "telefono": "+56912345678", "foto": imagen_png(),
        })
        self.assertEqual(respuesta.status_code, 302)
        self.solicitud = Solicitud.objects.get()
        self.assertEqual(self.solicitud.estado, Solicitud.Estado.POR_VERIFICAR)
        self.revision = self.solicitud.revision
        self.destino = reverse("actividades:solicitud_revisar", args=[self.solicitud.pk])
        self.client.force_login(self.delegado)
        self.assertEqual(CupoDiario.objects.get(funcionario=self.funcionario).usados, 1)

    def test_aprobar_y_repetir_post_cierra_una_vez_sin_cobrar_otro_cupo(self) -> None:
        """El POST repetido no recrea la constancia, la evidencia ni el historial."""
        datos = {"revision": self.revision, "accion": "aprobar"}
        fecha_aprobacion = HOY + timedelta(days=1)
        with patch("django.utils.timezone.localdate", return_value=fecha_aprobacion):
            respuesta = self.client.post(self.destino, datos)
        self.assertRedirects(respuesta, reverse("actividades:solicitud_detalle",
                                               args=[self.solicitud.pk]), fetch_redirect_response=False)
        repetida = self.client.post(self.destino, datos)
        self.assertContains(repetida, "La solicitud cambió.", status_code=409)
        self.solicitud.refresh_from_db()
        actividad = Actividad.objects.get()
        evidencia = Evidencia.objects.get()
        self.assertEqual(self.solicitud.actividad_id, actividad.pk)
        self.assertEqual(self.solicitud.estado, Solicitud.Estado.REALIZADO)
        self.assertEqual(self.solicitud.revision, self.revision + 1)
        self.assertEqual(actividad.funcionario_id, self.funcionario.pk)
        self.assertEqual(actividad.fecha, fecha_aprobacion)
        self.assertEqual(evidencia.actividad_id, actividad.pk)
        self.assertEqual(evidencia.archivo.name, self.solicitud.foto.name)
        self.assertEqual(evidencia.estado, Evidencia.Estado.APROBADA)
        validacion = Validacion.objects.get(evidencia=evidencia)
        self.assertEqual(validacion.verificador_id, self.delegado.pk)
        accion = CambioActividad.Accion
        self.assertEqual(list(CambioActividad.objects.order_by("pk").values_list("accion", flat=True)),
                         [accion.REGISTRADA, accion.EVIDENCIA_ENTREGADA, accion.APROBADA])
        movimiento = self.solicitud.movimientos.first()
        self.assertEqual(self.solicitud.movimientos.count(), 3)
        self.assertEqual(movimiento.actor_id, self.delegado.pk)
        self.assertEqual(movimiento.detalle, "Realizado · Foto aprobada · " + actividad.codigo)
        self.assertEqual(CupoDiario.objects.count(), 1)
        self.assertEqual(CupoDiario.objects.get(funcionario=self.funcionario).usados, 1)

    def test_periodo_cerrado_revierte_constancia_y_reclamo(self) -> None:
        """Si la fecha no admite el cierre, también se revierte la revisión."""
        self.periodo.abierto = False
        self.periodo.save(update_fields=["abierto"])
        respuesta = self.client.post(self.destino, {"revision": self.revision, "accion": "aprobar"})
        self.assertContains(respuesta, "La fecha debe caer dentro de un período abierto.", status_code=409)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.estado, Solicitud.Estado.POR_VERIFICAR)
        self.assertEqual(self.solicitud.revision, self.revision)
        self.assertIsNone(self.solicitud.actividad_id)
        self.assertEqual(self.solicitud.movimientos.count(), 2)
        for modelo in (Actividad, Evidencia, Validacion, CambioActividad):
            self.assertFalse(modelo.objects.exists(), modelo.__name__)
        self.assertEqual(CupoDiario.objects.get(funcionario=self.funcionario).usados, 1)
