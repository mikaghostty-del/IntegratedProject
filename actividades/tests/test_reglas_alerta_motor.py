from dataclasses import FrozenInstanceError
from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase

from actividades.alertas import cargar_configuracion, clasificar, condiciones_plazo, aviso_plazo
from actividades.models import Solicitud
from organizacion.models import ReglaAlerta
from .base import BaseActividades

HOY = date(2026, 10, 15)


class MotorTests(BaseActividades):
    def test_fronteras_consulta_y_avisos(self):
        solicitudes = []
        for dias, estado in [(-1, 'ingresado'), (0, 'por_verificar'), (7, 'pendiente'),
                             (8, 'ingresado'), (0, 'realizado')]:
            actividad = self.crear_actividad() if estado == 'realizado' else None
            solicitudes.append(Solicitud.objects.create(funcionario=self.funcionario, creador=self.funcionario,
                item=self.item, descripcion='Solicitud', contacto='Persona', fecha_limite=HOY + timedelta(days=dias),
                estado=estado, actividad=actividad))
        with self.assertNumQueries(1):
            config = cargar_configuracion()
        with self.assertRaises(FrozenInstanceError):
            config.dias_anticipacion = 1
        filtros = condiciones_plazo(config, hoy=HOY)
        esperados = ['vencida', 'por_vencer', 'por_vencer', 'en_plazo', 'realizado']
        self.assertEqual([clasificar(s.fecha_limite, s.estado, configuracion=config, hoy=HOY)
                          for s in solicitudes], esperados)
        for clase, condicion in filtros.items():
            ids = set(Solicitud.objects.filter(condicion).values_list('pk', flat=True))
            self.assertEqual(ids, {s.pk for s, esperado in zip(solicitudes, esperados) if esperado == clase})
        for dias, mensaje in [(2, 'Esta solicitud vence en 2 días'), (1, 'Esta solicitud vence en 1 día'),
                              (0, 'Esta solicitud vence hoy'), (-3, 'Está vencida hace 3 días'),
                              (-1, 'Está vencida hace 1 día')]:
            aviso = aviso_plazo(HOY + timedelta(days=dias), 'por_verificar', configuracion=config, hoy=HOY)
            self.assertEqual(aviso['mensaje'], mensaje)
            self.assertEqual(aviso['fecha_limite'], HOY + timedelta(days=dias))
            self.assertEqual(aviso['tipo'], 'vencida' if dias < 0 else 'por_vencer')
            self.assertEqual(aviso['prioridad'], 'critica' if dias < 0 else 'advertencia')
            self.assertTrue(aviso['nombre'])
        self.assertIsNone(aviso_plazo(HOY, 'realizado', configuracion=config, hoy=HOY))
        self.assertIsNone(aviso_plazo(HOY + timedelta(days=8), 'ingresado', configuracion=config, hoy=HOY))
        with patch('django.utils.timezone.localdate', return_value=HOY):
            self.assertEqual(clasificar(HOY, 'ingresado', configuracion=config), 'por_vencer')

    def test_configuracion_cambios_desactivacion_y_ausencia(self):
        solicitud = Solicitud.objects.create(funcionario=self.funcionario, creador=self.funcionario,
            item=self.item, descripcion='Solicitud', contacto='Persona', fecha_limite=HOY + timedelta(days=5),
            estado='por_verificar')
        regla = ReglaAlerta.objects.get(tipo='por_vencer')
        for dias in (0, 5):
            regla.dias_anticipacion = dias
            regla.activa = False
            regla.save()
            config = cargar_configuracion()
            self.assertEqual(clasificar(HOY + timedelta(days=dias), 'por_verificar', configuracion=config, hoy=HOY), 'por_vencer')
            self.assertEqual(clasificar(HOY + timedelta(days=dias + 1), 'ingresado', configuracion=config, hoy=HOY), 'en_plazo')
            self.assertIsNone(aviso_plazo(HOY, 'ingresado', configuracion=config, hoy=HOY))
            filtros = condiciones_plazo(config, hoy=HOY)
            clase = clasificar(solicitud.fecha_limite, solicitud.estado, configuracion=config, hoy=HOY)
            self.assertEqual(list(Solicitud.objects.filter(filtros[clase]).values_list('pk', flat=True)), [solicitud.pk])
        vencida = ReglaAlerta.objects.get(tipo='vencida')
        vencida.activa = False
        vencida.save()
        config = cargar_configuracion()
        self.assertEqual(clasificar(HOY - timedelta(days=1), 'ingresado', configuracion=config, hoy=HOY), 'vencida')
        self.assertIsNone(aviso_plazo(HOY - timedelta(days=1), 'ingresado', configuracion=config, hoy=HOY))
        ReglaAlerta.objects.all().delete()
        config = cargar_configuracion()
        self.assertEqual(clasificar(HOY + timedelta(days=7), 'ingresado', configuracion=config, hoy=HOY), 'por_vencer')
        self.assertIsNone(aviso_plazo(HOY, 'ingresado', configuracion=config, hoy=HOY))
        self.assertIsNone(aviso_plazo(HOY - timedelta(days=1), 'ingresado', configuracion=config, hoy=HOY))
