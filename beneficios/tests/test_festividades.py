"""Reglas de fecha y cupo de la festividad (S1-S2, REQ-01 y RN-11)."""

from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase

from beneficios.models import Festividad

INICIO = date(2026, 11, 2)
CIERRE = date(2026, 12, 15)
EVENTO = date(2026, 12, 24)


def datos(**cambios):
    datos_base = dict(
        nombre='Navidad',
        anio=2026,
        fecha_evento=EVENTO,
        apertura_inscripcion=INICIO,
        cierre_inscripcion=CIERRE,
        cupo=100,
    )
    datos_base.update(cambios)
    return datos_base


class VentanaInscripcionTests(TestCase):
    """La apertura no puede quedar después del cierre; el mismo día es válido."""

    def test_rechaza_apertura_posterior_al_cierre_sin_crear_registro(self):
        with self.assertRaises(ValidationError):
            Festividad.objects.create(**datos(cierre_inscripcion=INICIO - timedelta(days=1)))
        self.assertEqual(Festividad.objects.count(), 0)

    def test_acepta_apertura_igual_al_cierre_como_limite(self):
        festividad = Festividad.objects.create(**datos(cierre_inscripcion=INICIO))
        self.assertEqual(festividad.apertura_inscripcion, festividad.cierre_inscripcion)

    def test_acepta_apertura_anterior_al_cierre(self):
        festividad = Festividad.objects.create(**datos())
        self.assertLess(festividad.apertura_inscripcion, festividad.cierre_inscripcion)


class FechaLecturaEventoTests(TestCase):
    """El evento no puede ocurrir antes de abrir la ventana; sí después del cierre."""

    def test_rechaza_evento_anterior_a_la_apertura_sin_crear_registro(self):
        with self.assertRaises(ValidationError):
            Festividad.objects.create(**datos(fecha_evento=INICIO - timedelta(days=1)))
        self.assertEqual(Festividad.objects.count(), 0)

    def test_acepta_evento_el_dia_de_la_apertura_como_limite(self):
        festividad = Festividad.objects.create(**datos(fecha_evento=INICIO))
        self.assertEqual(festividad.fecha_evento, festividad.apertura_inscripcion)

    def test_acepta_evento_posterior_al_cierre(self):
        festividad = Festividad.objects.create(
            **datos(fecha_evento=CIERRE + timedelta(days=9)))
        self.assertGreater(festividad.fecha_evento, festividad.cierre_inscripcion)


class CupoFestividadTests(TestCase):
    """El cupo es opcional, pero si existe debe ser positivo."""

    def test_rechaza_cupo_cero_y_negativo_sin_crear_registro(self):
        for cupo in (0, -1):
            with self.subTest(cupo=cupo), self.assertRaises(ValidationError):
                Festividad.objects.create(**datos(cupo=cupo))
        self.assertEqual(Festividad.objects.count(), 0)

    def test_acepta_cupo_uno_como_limite(self):
        festividad = Festividad.objects.create(**datos(cupo=1))
        self.assertEqual(festividad.cupo, 1)

    def test_acepta_cupo_ausente(self):
        festividad = Festividad.objects.create(**datos(cupo=None))
        self.assertIsNone(festividad.cupo)


class UnicidadNombreYAnioTests(TestCase):
    """Dos festividades no pueden compartir nombre y año."""

    def test_rechaza_segundo_registro_con_mismo_nombre_y_anio(self):
        Festividad.objects.create(**datos())
        with self.assertRaises(ValidationError):
            Festividad.objects.create(**datos(cupo=None))
        self.assertEqual(Festividad.objects.count(), 1)

    def test_permite_mismo_nombre_en_otro_anio(self):
        Festividad.objects.create(**datos())
        otra = Festividad.objects.create(**datos(anio=2027))
        self.assertEqual(otra.anio, 2027)

    def test_permite_otro_nombre_en_el_mismo_anio(self):
        Festividad.objects.create(**datos())
        otra = Festividad.objects.create(**datos(nombre='Día del niño'))
        self.assertEqual(otra.nombre, 'Día del niño')


class PresentacionFestividadTests(TestCase):
    def test_activa_por_defecto_y_descripcion_legible(self):
        festividad = Festividad.objects.create(**datos())
        self.assertTrue(festividad.activa)
        self.assertIn('Navidad', str(festividad))
        self.assertIn('2026', str(festividad))
