"""Cierre semanal por las entradas públicas, sin bloquear el historial."""
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import override_settings

from actividades.cupos import CupoDiario
from actividades.formularios_ingreso import FormularioIngreso
from actividades.ingreso import registrar_actividad
from actividades.models import Actividad, Evidencia, Solicitud, Validacion
from actividades.servicios import asignar_actividad
from .base import imagen_png
from .test_vistas import BaseVistas, url


class CierreSemanal(BaseVistas):
    def estado(self):
        return ([list(modelo.objects.order_by('pk').values()) for modelo in
                 (Actividad, Evidencia, Solicitud, Validacion, CupoDiario)],
                set(Path(settings.MEDIA_ROOT).rglob('*')))

    def enviar(self, fecha, ruta='registrar'):
        return self.client.post(url(ruta), self.datos(fecha=fecha.isoformat(), foto=imagen_png()))

    def test_lunes_feriado_admite_toda_semana_incluso_fin_de_semana(self):
        self.entrar(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 10, 12)):
            # S7: calendario nativo en la vista, con revalidación del servidor.
            self.assertContains(self.client.get(url('registrar')), 'type="date"')
            antes = self.estado()
            self.assertContains(self.enviar(date(2026, 10, 4)),
                                'La semana de realización cerró el lunes siguiente inclusive.')
            self.assertEqual(self.estado(), antes)
            for dia in range(5, 12):
                self.assertEqual(self.enviar(date(2026, 10, dia)).status_code, 302)
            self.assertEqual(Actividad.objects.count(), 7)
            self.assertEqual(Evidencia.objects.count(), 7)
            self.assertEqual(self.enviar(date(2026, 10, 12)).status_code, 200)
            self.assertEqual(Actividad.objects.count(), 7)

    def test_martes_rechaza_semana_anterior_sin_efectos_y_admite_lunes(self):
        self.entrar(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 10, 13)):
            antes = self.estado()
            for dia in range(5, 12):
                for ruta in ('registrar', 'solicitud_nueva'):
                    respuesta = self.enviar(date(2026, 10, dia), ruta)
                    self.assertContains(respuesta, 'La semana de realización cerró el lunes siguiente inclusive.')
                    self.assertEqual(self.estado(), antes)
            self.assertEqual(self.enviar(date(2026, 10, 12)).status_code, 302)

    def test_servicios_revalidan_antes_de_cupo_y_archivos(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 10, 12)):
            formulario = FormularioIngreso(self.datos(fecha='2026-10-11'),
                                            {'foto': imagen_png()}, funcionario=self.funcionario)
            self.assertTrue(formulario.is_valid(), formulario.errors)
            original = formulario.destino.save(commit=False)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 10, 13)):
            antes = self.estado()
            with self.assertRaisesMessage(ValidationError, 'La semana de realización cerró'):
                registrar_actividad(original, formulario.cleaned_data['foto'])
            actividad = Actividad(funcionario=self.funcionario, item=self.item,
                                  fecha=date(2026, 10, 11), descripcion='Visita')
            with self.assertRaisesMessage(ValidationError, 'La semana de realización cerró'):
                asignar_actividad(self.delegado, actividad)
            self.assertEqual(self.estado(), antes)
            actividad.fecha = date(2026, 10, 12)
            asignar_actividad(self.delegado, actividad)
            self.assertEqual(Actividad.objects.count(), 1)

    @override_settings(TIME_ZONE='America/Santiago')
    def test_medianoche_usa_dia_local_no_utc(self):
        self.entrar(self.funcionario)
        # Martes UTC todavía es lunes en Santiago: no hay extensión por feriado.
        with patch('django.utils.timezone.now', return_value=datetime(2026, 10, 13, 1, tzinfo=dt_timezone.utc)):
            self.assertEqual(self.enviar(date(2026, 10, 5)).status_code, 302)
        with patch('django.utils.timezone.now', return_value=datetime(2026, 10, 13, 4, tzinfo=dt_timezone.utc)):
            antes = self.estado()
            self.assertEqual(self.enviar(date(2026, 10, 11)).status_code, 200)
            self.assertEqual(self.estado(), antes)
