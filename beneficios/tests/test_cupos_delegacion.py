"""Cupo por delegación (RN-11 y RN-13): límite positivo, único y delegación activa."""

from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from beneficios.models import CupoDelegacion, Festividad
from organizacion.models import Delegacion


class BaseCupos(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.festividad = Festividad.objects.create(
            nombre='Navidad',
            anio=2026,
            fecha_evento=date(2026, 12, 24),
            apertura_inscripcion=date(2026, 11, 2),
            cierre_inscripcion=date(2026, 12, 15),
        )
        cls.otra_festividad = Festividad.objects.create(
            nombre='Día del niño',
            anio=2026,
            fecha_evento=date(2026, 8, 10),
            apertura_inscripcion=date(2026, 7, 1),
            cierre_inscripcion=date(2026, 8, 5),
        )
        cls.delegacion = Delegacion.objects.create(nombre='Delegación Centro')
        cls.otra_delegacion = Delegacion.objects.create(nombre='Delegación Rural')
        cls.delegacion_inactiva = Delegacion.objects.create(nombre='Delegación Histórica')
        cls.delegacion_inactiva.desactivar()


class LimiteCupoDelegacionTests(BaseCupos):
    def test_rechaza_limite_cero_y_negativo_sin_crear_registro(self):
        for limite in (0, -1):
            with self.subTest(limite=limite), self.assertRaises(ValidationError):
                CupoDelegacion.objects.create(
                    festividad=self.festividad, delegacion=self.delegacion, limite=limite)
        self.assertEqual(CupoDelegacion.objects.count(), 0)

    def test_acepta_limite_uno_como_limite_inferior(self):
        cupo = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=1)
        self.assertEqual(cupo.limite, 1)


class UnicidadCupoDelegacionTests(BaseCupos):
    def test_rechaza_segundo_cupo_de_la_misma_festividad_y_delegacion(self):
        CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        with self.assertRaises(ValidationError):
            CupoDelegacion.objects.create(
                festividad=self.festividad, delegacion=self.delegacion, limite=20)
        self.assertEqual(CupoDelegacion.objects.count(), 1)

    def test_permite_misma_delegacion_en_otra_festividad(self):
        CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        otro = CupoDelegacion.objects.create(
            festividad=self.otra_festividad, delegacion=self.delegacion, limite=10)
        self.assertEqual(otro.festividad, self.otra_festividad)

    def test_permite_otra_delegacion_en_la_misma_festividad(self):
        CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        otro = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.otra_delegacion, limite=10)
        self.assertEqual(otro.delegacion, self.otra_delegacion)


class DelegacionActivaTests(BaseCupos):
    def test_rechaza_delegacion_inactiva_sin_crear_registro(self):
        with self.assertRaises(ValidationError):
            CupoDelegacion.objects.create(
                festividad=self.festividad,
                delegacion=self.delegacion_inactiva,
                limite=10,
            )
        self.assertEqual(CupoDelegacion.objects.count(), 0)

    def test_acepta_delegacion_activa(self):
        cupo = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        self.assertTrue(cupo.delegacion.activa)

    def test_rechaza_cambiar_un_cupo_a_una_delegacion_inactiva(self):
        cupo = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        cupo.delegacion = self.delegacion_inactiva
        with self.assertRaises(ValidationError):
            cupo.save()
        cupo.refresh_from_db()
        self.assertEqual(cupo.delegacion, self.delegacion)

    def test_conserva_el_cupo_historico_si_la_delegacion_se_desactiva(self):
        cupo = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        self.delegacion.desactivar()
        cupo.limite = 5
        cupo.save(update_fields=['limite'])
        self.assertEqual(CupoDelegacion.objects.get(pk=cupo.pk).limite, 5)


class PresentacionCupoDelegacionTests(BaseCupos):
    def test_descripcion_legible(self):
        cupo = CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion, limite=10)
        self.assertIn('Navidad', str(cupo))
        self.assertIn('Delegación Centro', str(cupo))
