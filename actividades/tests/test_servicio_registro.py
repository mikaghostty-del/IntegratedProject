"""Contratos de registro mediante entidades sin formulario."""
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError

from actividades import ingreso
from actividades.cupos import CupoDiario
from actividades.models import Actividad, Evidencia
from actividades.solicitudes import MovimientoSolicitud, Solicitud
from .base import BaseActividades, HOY, imagen_png


class ServicioRegistro(BaseActividades):
    def setUp(self) -> None:
        """Fija el día de realización para probar el plazo."""
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def compromiso(self) -> Solicitud:
        """Arma la solicitud futura sin persistirla."""
        return Solicitud(funcionario=self.funcionario, item=self.item,
                         fecha_limite=HOY + timedelta(days=1),
                         descripcion='Visita futura', contacto='Vecino Demo')

    def test_registros_comparten_cupo_y_conservan_el_flujo_de_evidencia(self) -> None:
        """Una foto original queda pendiente; la futura deja dos movimientos."""
        actividad = Actividad(funcionario=self.funcionario, item=self.item,
                             fecha=HOY, descripcion='Visita realizada')
        self.assertIs(ingreso.registrar_actividad(actividad, imagen_png()), actividad)
        self.assertEqual(Evidencia.objects.get(actividad=actividad).estado, 'pendiente')

        solicitud = ingreso.registrar_compromiso(self.funcionario, self.compromiso(), imagen_png())
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, Solicitud.Estado.POR_VERIFICAR)
        self.assertEqual(solicitud.revision, 2)
        self.assertTrue(solicitud.foto)
        self.assertEqual(MovimientoSolicitud.objects.filter(solicitud=solicitud).count(), 2)
        self.assertEqual(CupoDiario.objects.get(funcionario=self.funcionario).usados, 2)

    def test_foto_invalida_revierte_el_compromiso_y_el_cupo(self) -> None:
        """Un error del segundo paso revierte también el alta y su movimiento."""
        with self.assertRaises(ValidationError):
            ingreso.registrar_compromiso(self.funcionario, self.compromiso(), imagen_png('foto.txt'))
        self.assertFalse(Solicitud.objects.exists())
        self.assertFalse(MovimientoSolicitud.objects.exists())
        self.assertFalse(CupoDiario.objects.exists())
