"""La asignación conserva la coerción y los errores canónicos de fecha."""
from datetime import date, datetime, timezone
from unittest.mock import patch

from django.core.exceptions import ValidationError

from actividades.models import Actividad, Evidencia, Solicitud, Validacion, CupoDiario
from actividades.servicios import asignar_actividad
from .test_vistas import BaseVistas


class ContratoFechaAsignada(BaseVistas):
    def estado(self):
        return [list(modelo.objects.order_by('pk').values()) for modelo in
                (Actividad, Evidencia, Solicitud, Validacion, CupoDiario)]

    def asignar(self, fecha):
        return asignar_actividad(self.delegado, Actividad(
            funcionario=self.funcionario, item=self.item, fecha=fecha,
            descripcion='Asignación válida'))

    @patch('django.utils.timezone.now', return_value=datetime(2026, 10, 13, 15, tzinfo=timezone.utc))
    def test_iso_actual_y_futuro_conservan_coercion_canonica(self, reloj):
        for texto in ('2026-10-12', '2026-10-14'):
            with self.subTest(fecha=texto):
                actividad = self.asignar(texto)
                self.assertEqual(actividad.fecha, date.fromisoformat(texto))
                self.assertIsNotNone(actividad.pk)

    @patch('django.utils.timezone.now', return_value=datetime(2026, 10, 13, 15, tzinfo=timezone.utc))
    def test_nulo_e_invalido_conservan_validationerror_sin_efectos(self, reloj):
        for fecha in (None, 'not-a-date'):
            with self.subTest(fecha=fecha):
                antes = self.estado()
                with self.assertRaises(ValidationError) as error:
                    self.asignar(fecha)
                self.assertIn('fecha', error.exception.message_dict)
                if fecha is None:
                    self.assertEqual(error.exception.message_dict,
                                     {'fecha': ['Este campo no puede ser nulo.']})
                self.assertEqual(self.estado(), antes)
