"""Public tracking and detail checks for historical commitment closure."""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol


ETIQUETA = 'Cerrado fuera de plazo'


class CierreFueraDePlazoTests(BaseActividades):
    def crear_solicitud(self, dias: int | None, *, propia: bool = True) -> Solicitud:
        """Register an old deadline, optionally with a canonical closure date."""
        funcionario = self.funcionario if propia else crear_usuario(
            'otro.cierre@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        limite = HOY - timedelta(days=5)
        actividad = None if dias is None else self.crear_actividad(
            funcionario=funcionario, fecha=limite + timedelta(days=dias))
        return Solicitud.objects.create(
            funcionario=funcionario, creador=funcionario, item=self.item,
            descripcion='Compromiso histórico', fecha_limite=limite, actividad=actividad,
            estado=Solicitud.Estado.INGRESADO if actividad is None else Solicitud.Estado.REALIZADO,
        )

    def test_fechas_historicas_y_filtros(self) -> None:
        """Only strict lateness gets the label without changing urgency buckets."""
        self.client.force_login(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            for dias in (-1, 0, 1, None):
                with self.subTest(dias=dias):
                    solicitud = self.crear_solicitud(dias)
                    detalle = self.client.get(reverse('actividades:solicitud_detalle', args=[solicitud.pk]))
                    self.assertContains(detalle, ETIQUETA, count=int(dias == 1))
                    if dias is not None:
                        self.assertContains(detalle, 'Realizado · sin alerta de vencimiento.')
            for filtro, total, etiquetas in [('realizado', 3, 2), ('vencida', 1, 0)]:
                with self.subTest(filtro=filtro):
                    respuesta = self.client.get(reverse('agenda:tubo'), {'solicitud_urgencia': filtro})
                    self.assertEqual(respuesta.context['seguimiento']['total'], total)
                    self.assertEqual(respuesta.context['seguimiento']['avisos'], {
                        'realizado': 3, 'vencida': 1, 'por_vencer': 0, 'en_plazo': 0,
                    })
                    self.assertContains(respuesta, ETIQUETA, count=etiquetas)

    def test_privacidad(self) -> None:
        """Expose closure only to the owner and the authorized delegate."""
        solicitud = self.crear_solicitud(1, propia=False)
        tubo = reverse('agenda:tubo')
        detalle = reverse('actividades:solicitud_detalle', args=[solicitud.pk])
        for usuario, etiquetas, estado_detalle in (
            (self.funcionario, 0, 404), (self.delegado, 2, 200),
            (self.delegado_ajeno, 0, 404), (self.coordinador, 0, 403),
            (self.administrador, 0, 403),
        ):
            with self.subTest(rol=usuario.rol, usuario=usuario.pk):
                self.client.force_login(usuario)
                respuesta = self.client.get(tubo)
                self.assertContains(respuesta, ETIQUETA, count=etiquetas)
                if usuario in (self.coordinador, self.administrador):
                    self.assertNotIn('pagina', respuesta.context['seguimiento'])
                    self.assertEqual(respuesta.context['seguimiento']['avisos']['realizado'], 1)
                detalle_respuesta = self.client.get(detalle)
                self.assertEqual(detalle_respuesta.status_code, estado_detalle)
                if estado_detalle == 200:
                    self.assertContains(detalle_respuesta, ETIQUETA, count=1)
