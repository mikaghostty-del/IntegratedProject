"""Período real que anuncia la cabecera de delegación (sólo lectura)."""
from datetime import date
from types import SimpleNamespace

from django.template import Context, Template
from django.test import SimpleTestCase, TestCase

from indicadores.models import Periodo

CABECERA = (
    '{% load periodo_actual %}{% periodo_cabecera as cabecera %}'
    '{% if cabecera.0 %}{{ cabecera.0.nombre }}'
    '{% elif cabecera.1 %}Varios períodos abiertos'
    '{% else %}Sin período abierto{% endif %}'
)


def cabecera(contexto):
    return Template(CABECERA).render(Context(contexto))


class PeriodoExplicitoTests(SimpleTestCase):
    """Sin base de datos: la vista ya eligió el período de la cabecera."""

    def test_usa_el_periodo_que_la_vista_dejo_en_el_contexto(self):
        periodo = SimpleNamespace(nombre='Trimestre de prueba')
        self.assertEqual(cabecera({'periodo': periodo}), 'Trimestre de prueba')


class PeriodoAbiertoTests(TestCase):
    def crear(self, nombre, inicio, fin, abierto):
        return Periodo.objects.create(
            nombre=nombre, fecha_inicio=inicio, fecha_fin=fin, abierto=abierto)

    def test_sin_periodo_abierto_lo_dice_explicitamente(self):
        self.crear('Cerrado', date(2025, 1, 1), date(2025, 6, 30), False)
        self.assertEqual(cabecera({}), 'Sin período abierto')

    def test_muestra_el_unico_periodo_abierto_real(self):
        self.crear('Cerrado', date(2025, 1, 1), date(2025, 6, 30), False)
        self.crear('Gestión abierta', date(2026, 1, 1), date(2026, 6, 30), True)
        self.assertEqual(cabecera({}), 'Gestión abierta')

    def test_con_varios_abiertos_no_inventa_uno(self):
        self.crear('Primero', date(2026, 1, 1), date(2026, 3, 31), True)
        self.crear('Segundo', date(2026, 4, 1), date(2026, 6, 30), True)
        self.assertEqual(cabecera({}), 'Varios períodos abiertos')

    def test_un_periodo_explicito_cerrado_tambien_se_muestra(self):
        cerrado = self.crear('Período cerrado', date(2025, 1, 1), date(2025, 6, 30), False)
        self.crear('Otro abierto', date(2026, 1, 1), date(2026, 6, 30), True)
        self.assertEqual(cabecera({'periodo': cerrado}), 'Período cerrado')
