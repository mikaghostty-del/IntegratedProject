"""Catálogos de rango de edad y tramo RSH (REQ-03 y RN-04), sin texto libre."""

from django.core.exceptions import ValidationError
from django.test import TestCase

from beneficios.models import RangoEdad, TramoRSH


class RangoEdadTests(TestCase):
    def test_valor_por_defecto_activo_y_descripcion(self):
        rango = RangoEdad.objects.create(nombre='6-8', valor=6)
        self.assertTrue(rango.activo)
        self.assertEqual(str(rango), '6-8')

    def test_exige_nombre_y_valor(self):
        with self.assertRaises(ValidationError):
            RangoEdad.objects.create(nombre='  ', valor=0)
        with self.assertRaises(ValidationError):
            RangoEdad.objects.create(nombre='0-2')
        self.assertEqual(RangoEdad.objects.count(), 0)

    def test_ordena_por_valor(self):
        for nombre, valor in (('9-10', 9), ('0-2', 0), ('6-8', 6), ('3-5', 3)):
            RangoEdad.objects.create(nombre=nombre, valor=valor)
        self.assertEqual(
            list(RangoEdad.objects.values_list('nombre', flat=True)),
            ['0-2', '3-5', '6-8', '9-10'],
        )

    def test_admite_registros_inactivos(self):
        rango = RangoEdad.objects.create(nombre='Otro', valor=11, activo=False)
        self.assertFalse(rango.activo)


class TramoRSHTests(TestCase):
    def test_guarda_el_porcentaje_en_valor(self):
        tramo = TramoRSH.objects.create(nombre='40%', valor=40)
        self.assertEqual(TramoRSH.objects.get(pk=tramo.pk).valor, 40)
        self.assertTrue(tramo.activo)
        self.assertEqual(str(tramo), '40%')

    def test_rechaza_porcentaje_negativo(self):
        with self.assertRaises(ValidationError):
            TramoRSH.objects.create(nombre='Inválido', valor=-1)
        self.assertEqual(TramoRSH.objects.count(), 0)

    def test_ordena_por_porcentaje(self):
        for nombre, valor in (('60%', 60), ('40%', 40), ('80%', 80)):
            TramoRSH.objects.create(nombre=nombre, valor=valor)
        self.assertEqual(
            list(TramoRSH.objects.values_list('valor', flat=True)),
            [40, 60, 80],
        )

    def test_admite_registros_inactivos(self):
        tramo = TramoRSH.objects.create(nombre='100%', valor=100, activo=False)
        self.assertFalse(tramo.activo)
