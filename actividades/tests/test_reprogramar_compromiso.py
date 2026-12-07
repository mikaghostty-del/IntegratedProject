"""Contratos de reprogramación desde la ficha protegida."""
from datetime import timedelta
from unittest.mock import patch

from django.test import Client
from django.urls import reverse

from actividades.solicitudes import Solicitud
from .base import BaseActividades, HOY


class ReprogramarCompromiso(BaseActividades):
    def setUp(self) -> None:
        """Crea un compromiso abierto con plazo vencido y un movimiento anterior."""
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.solicitud = Solicitud.objects.create(
            funcionario=self.funcionario, creador=self.funcionario, item=self.item,
            descripcion="Visita", contacto="Contacto de prueba",
            fecha_limite=HOY - timedelta(days=1), estado=Solicitud.Estado.PENDIENTE,
        )
        self.solicitud.movimientos.create(actor=self.funcionario, detalle="Ingreso de prueba")
        self.destino = self.detalle + "reprogramar/"
        self.datos = {"revision": self.solicitud.revision, "fecha_limite": HOY.isoformat(),
                      "motivo": "  Cambio acordado con la comunidad  "}
        self.client.force_login(self.delegado)

    @property
    def detalle(self) -> str:
        """Devuelve la ficha canónica del compromiso."""
        return reverse("actividades:solicitud_detalle", args=[self.solicitud.pk])

    def instantanea(self) -> tuple[dict, list[dict]]:
        """Captura todos los campos y los movimientos para detectar efectos parciales."""
        return (Solicitud.objects.filter(pk=self.solicitud.pk).values().get(),
                list(self.solicitud.movimientos.values()))

    def test_reprograma_y_rechaza_repeticion_obsoleta(self) -> None:
        """Hoy es válido, cambia la alerta y una revisión solo se consume una vez."""
        self.assertContains(self.client.get(self.detalle), self.destino)
        respuesta = self.client.post(self.destino, self.datos)
        self.assertRedirects(respuesta, self.detalle, fetch_redirect_response=False)
        self.solicitud.refresh_from_db()
        self.assertEqual(self.solicitud.fecha_limite, HOY)
        self.assertEqual(self.solicitud.estado, Solicitud.Estado.PENDIENTE)
        self.assertEqual(self.solicitud.revision, self.datos["revision"] + 1)
        self.assertEqual(self.solicitud.movimientos.count(), 2)
        movimiento = self.solicitud.movimientos.first()
        self.assertEqual(movimiento.actor, self.delegado)
        self.assertIsNotNone(movimiento.creada_en)
        self.assertEqual(movimiento.detalle,
                         "Reprogramación · 2026-10-14 → 2026-10-15 · Pendiente → Pendiente"
                         " · Motivo: Cambio acordado con la comunidad")
        self.assertEqual(self.solicitud.alerta, "por_vencer")
        antes = self.instantanea()
        self.assertContains(self.client.post(self.destino, self.datos), "La solicitud cambió.", status_code=409)
        self.assertEqual(self.instantanea(), antes)

    def test_rechaza_fecha_y_motivo_invalidos_sin_cambios(self) -> None:
        """Rechaza fechas mal formadas, pasadas o iguales y motivos vacíos."""
        antes = self.instantanea()
        for cambios, estado in [({"fecha_limite": "inválida"}, 400),
                                ({"fecha_limite": "2026-10-13"}, 409),
                                ({"fecha_limite": "2026-10-14"}, 409),
                                ({"motivo": "   "}, 400)]:
            with self.subTest(cambios=cambios):
                respuesta = self.client.post(self.destino, self.datos | cambios)
                self.assertTemplateUsed(respuesta, "actividades/solicitud_detalle.html")
                self.assertEqual(respuesta.status_code, estado)
                self.assertEqual(self.instantanea(), antes)

    def test_rechaza_estado_y_foto_enviada_sin_cambios(self) -> None:
        """No expone ni acepta reprogramación durante revisión o con foto previa."""
        for estado, foto in [(Solicitud.Estado.POR_VERIFICAR, ""),
                             (Solicitud.Estado.EN_PROCESO, "foto-previamente-enviada.png")]:
            with self.subTest(estado=estado):
                Solicitud.objects.filter(pk=self.solicitud.pk).update(estado=estado, foto=foto)
                antes = self.instantanea()
                self.assertNotContains(self.client.get(self.detalle), self.destino)
                self.assertEqual(self.client.post(self.destino, self.datos).status_code, 409)
                self.assertEqual(self.instantanea(), antes)

    def test_rechaza_rol_y_alcance_sin_cambios(self) -> None:
        """Ser responsable no habilita la operación; otra delegación no ve la ficha."""
        antes = self.instantanea()
        self.client.force_login(self.funcionario)
        self.assertNotContains(self.client.get(self.detalle), self.destino)
        self.assertEqual(self.client.post(self.destino, self.datos).status_code, 403)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.post(self.destino, self.datos).status_code, 404)
        self.assertEqual(self.instantanea(), antes)

    def test_exige_post_y_csrf(self) -> None:
        """Los intentos sin POST o sin token no producen escrituras."""
        antes = self.instantanea()
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)
        self.assertEqual(cliente.get(self.destino).status_code, 405)
        self.assertEqual(cliente.post(self.destino, self.datos).status_code, 403)
        self.assertEqual(self.instantanea(), antes)
