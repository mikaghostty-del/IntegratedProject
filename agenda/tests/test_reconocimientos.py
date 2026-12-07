"""Reglas puras de felicitaciones y reclamos individuales, sin modelos ni correo."""
from datetime import date, datetime
from decimal import Decimal

from django.core import mail
from django.test import SimpleTestCase

from agenda.reconocimientos import (
    MOTIVO_CONCENTRACION,
    MOTIVO_RECURRENCIA,
    PISO_INDIVIDUAL,
    TOPE_INDIVIDUAL,
    Trimestre,
    ajuste_individual,
    evaluar_alerta,
    referencia_meta,
    trimestre_de,
)


class AjusteIndividualTests(SimpleTestCase):
    def test_ejemplos_del_usuario(self):
        felicitacion = ajuste_individual(80, 1, 0)
        self.assertEqual(felicitacion.puntaje, Decimal('90'))
        reclamo = ajuste_individual(80, 0, 1)
        self.assertEqual(reclamo.puntaje, Decimal('50'))

    def test_registros_multiples_suman_sobre_la_misma_base(self):
        self.assertEqual(ajuste_individual(80, 2, 0).puntaje, Decimal('100'))
        self.assertEqual(ajuste_individual(80, 2, 1).puntaje, Decimal('70'))
        self.assertEqual(ajuste_individual(60, 0, 2).puntaje, Decimal('0'))
        self.assertEqual(ajuste_individual(90, 3, 1).puntaje, Decimal('90'))

    def test_tope_inferior_cero_y_superior_ciento_veinte(self):
        piso = ajuste_individual(10, 0, 1)
        self.assertEqual(piso.puntaje, Decimal('0'))
        self.assertTrue(piso.recortado)
        self.assertEqual(piso.sin_tope, Decimal('-20'))
        techo = ajuste_individual(110, 2, 0)
        self.assertEqual(techo.puntaje, Decimal('120'))
        self.assertTrue(techo.recortado)
        self.assertEqual(techo.sin_tope, Decimal('130'))
        for base, felicitaciones, reclamos, esperado in (
                (0, 0, 0, '0'), (120, 1, 0, '120'), (119, 0, 0, '119'), (0, 12, 0, '120')):
            with self.subTest(base=base, felicitaciones=felicitaciones, reclamos=reclamos):
                self.assertEqual(ajuste_individual(base, felicitaciones, reclamos).puntaje,
                                 Decimal(esperado))

    def test_aritmetica_decimal_exacta(self):
        ajuste = ajuste_individual(Decimal('80.5'), 1, 0)
        self.assertEqual(ajuste.puntaje, Decimal('90.5'))
        self.assertIsInstance(ajuste.puntaje, Decimal)
        self.assertEqual(str(ajuste_individual(Decimal('33.33'), 0, 1).puntaje), '3.33')
        self.assertEqual(str(ajuste_individual(Decimal('0.05'), 0, 0).puntaje), '0.05')

    def test_expone_base_delta_y_ajustado(self):
        ajuste = ajuste_individual(80, 2, 1)
        self.assertEqual(ajuste.base, Decimal('80'))
        self.assertEqual(ajuste.delta, Decimal('-10'))
        self.assertEqual(ajuste.sin_tope, Decimal('70'))
        self.assertEqual(ajuste.puntaje, Decimal('70'))
        self.assertEqual((ajuste.felicitaciones, ajuste.reclamos), (2, 1))
        self.assertFalse(ajuste.recortado)
        self.assertEqual(ajuste.delta, ajuste.puntaje - ajuste.base)

    def test_porcentajes_unitarios_y_tope_declarado(self):
        self.assertEqual(ajuste_individual(0, 1, 0).delta, Decimal('10'))
        self.assertEqual(ajuste_individual(0, 0, 1).delta, Decimal('-30'))
        self.assertEqual(PISO_INDIVIDUAL, Decimal('0'))
        self.assertEqual(TOPE_INDIVIDUAL, Decimal('120'))

    def test_cantidades_invalidas(self):
        for felicitaciones, reclamos in ((-1, 0), (0, -1), (True, 0), (0, 1.5)):
            with self.subTest(felicitaciones=felicitaciones, reclamos=reclamos):
                with self.assertRaises(ValueError):
                    ajuste_individual(80, felicitaciones, reclamos)

    def test_no_comparte_estado_entre_funcionarios(self):
        primero = ajuste_individual(80, 1, 0)
        segundo = ajuste_individual(80, 0, 2)
        self.assertEqual(primero.puntaje, Decimal('90'))
        self.assertEqual(segundo.puntaje, Decimal('20'))
        self.assertEqual(ajuste_individual(80, 1, 0), primero)

    def test_las_metas_nunca_entran_al_puntaje(self):
        with self.assertRaises(TypeError):
            ajuste_individual(80, 1, 0, meta_felicitaciones=4)


class TrimestreTests(SimpleTestCase):
    def test_trimestre_calendario_de_una_fecha(self):
        for fecha, anio, numero in (
                (date(2025, 1, 1), 2025, 1), (date(2025, 3, 31), 2025, 1),
                (date(2025, 4, 1), 2025, 2), (date(2025, 6, 30), 2025, 2),
                (date(2025, 7, 1), 2025, 3), (date(2025, 9, 30), 2025, 3),
                (date(2025, 10, 1), 2025, 4), (date(2025, 12, 31), 2025, 4),
                (datetime(2024, 2, 29, 23, 59), 2024, 1)):
            with self.subTest(fecha=fecha):
                self.assertEqual(trimestre_de(fecha), Trimestre(anio, numero))

    def test_inicio_fin_y_contiene(self):
        trimestre = trimestre_de(date(2025, 5, 17))
        self.assertEqual(trimestre.inicio, date(2025, 4, 1))
        self.assertEqual(trimestre.fin, date(2025, 6, 30))
        self.assertTrue(trimestre.contiene(date(2025, 4, 1)))
        self.assertTrue(trimestre.contiene(date(2025, 6, 30)))
        self.assertFalse(trimestre.contiene(date(2025, 3, 31)))
        self.assertFalse(trimestre.contiene(date(2025, 7, 1)))

    def test_trimestre_anterior_cruza_el_anio(self):
        self.assertEqual(Trimestre(2025, 2).anterior, Trimestre(2025, 1))
        self.assertEqual(Trimestre(2025, 4).anterior, Trimestre(2025, 3))
        self.assertEqual(Trimestre(2026, 1).anterior, Trimestre(2025, 4))
        self.assertEqual(trimestre_de(date(2026, 2, 10)).anterior, trimestre_de(date(2025, 12, 20)))

    def test_etiqueta_y_clave(self):
        trimestre = Trimestre(2025, 1)
        self.assertEqual(trimestre.etiqueta, 'Q1 2025')
        self.assertEqual(trimestre.clave, '2025-Q1')

    def test_trimestre_fuera_de_rango(self):
        for numero in (0, 5, -1):
            with self.subTest(numero=numero):
                with self.assertRaises(ValueError):
                    Trimestre(2025, numero)


class AlertaTrimestralTests(SimpleTestCase):
    def test_dos_o_mas_reclamos_en_el_mismo_trimestre(self):
        for cantidad in (2, 3, 7):
            with self.subTest(cantidad=cantidad):
                alerta = evaluar_alerta(Trimestre(2025, 2), cantidad, 0)
                self.assertTrue(alerta.hay_alerta)
                self.assertEqual(alerta.motivo, MOTIVO_CONCENTRACION)

    def test_segundo_trimestre_consecutivo(self):
        alerta = evaluar_alerta(Trimestre(2025, 2), 1, 1)
        self.assertTrue(alerta.hay_alerta)
        self.assertEqual(alerta.motivo, MOTIVO_RECURRENCIA)
        self.assertEqual(evaluar_alerta(Trimestre(2025, 2), 1, 4).hay_alerta, True)

    def test_trimestre_actual_vacio_suprime_la_recurrencia(self):
        alerta = evaluar_alerta(Trimestre(2025, 2), 0, 3)
        self.assertFalse(alerta.hay_alerta)
        self.assertEqual(alerta.motivo, '')

    def test_un_solo_reclamo_sin_antecedente_no_alerta(self):
        self.assertFalse(evaluar_alerta(Trimestre(2025, 2), 1, 0).hay_alerta)

    def test_trimestres_no_consecutivos_no_alertan(self):
        alerta = evaluar_alerta(Trimestre(2025, 3), 1, 0)
        self.assertFalse(alerta.hay_alerta)
        self.assertEqual((alerta.reclamos, alerta.reclamos_previos), (1, 0))

    def test_frontera_de_anio_entre_trimestres(self):
        cuarto = Trimestre(2025, 4)
        primero = Trimestre(2026, 1)
        self.assertEqual(primero.anterior, cuarto)
        self.assertTrue(evaluar_alerta(primero, 1, 1).hay_alerta)
        self.assertEqual(evaluar_alerta(primero, 1, 1).motivo, MOTIVO_RECURRENCIA)
        self.assertFalse(evaluar_alerta(cuarto, 1, 0).hay_alerta)

    def test_ambas_condiciones_informan_la_misma_alerta(self):
        alerta = evaluar_alerta(Trimestre(2025, 2), 2, 1)
        self.assertTrue(alerta.hay_alerta)
        self.assertEqual(alerta.motivo, MOTIVO_CONCENTRACION)
        self.assertEqual(alerta.trimestre, Trimestre(2025, 2))

    def test_cantidades_invalidas(self):
        for reclamos, previos in ((-1, 0), (0, -1), (True, 0)):
            with self.subTest(reclamos=reclamos, previos=previos):
                with self.assertRaises(ValueError):
                    evaluar_alerta(Trimestre(2025, 2), reclamos, previos)

    def test_no_envia_correo(self):
        evaluar_alerta(Trimestre(2025, 2), 2, 1)
        evaluar_alerta(Trimestre(2025, 2), 1, 1)
        self.assertEqual(len(mail.outbox), 0)


class ReferenciaMetaTests(SimpleTestCase):
    def test_meta_de_felicitaciones_es_un_minimo_de_referencia(self):
        self.assertTrue(referencia_meta(4, 4).alcanzada)
        self.assertTrue(referencia_meta(5, 4).alcanzada)
        self.assertFalse(referencia_meta(3, 4).alcanzada)
        self.assertTrue(referencia_meta(5, 4).excedida)

    def test_maximo_deseado_de_reclamos(self):
        self.assertFalse(referencia_meta(2, 2).excedida)
        self.assertTrue(referencia_meta(3, 2).excedida)
        self.assertEqual(referencia_meta(3, 2).cantidad, 3)

    def test_sin_meta_solo_cuando_no_hay_referencia(self):
        sin_meta = referencia_meta(3, None)
        self.assertIsNone(sin_meta.referencia)
        self.assertIsNone(sin_meta.alcanzada)
        self.assertIsNone(sin_meta.excedida)

    def test_cero_es_una_referencia_valida(self):
        maximo_cero = referencia_meta(0, 0)
        self.assertEqual(maximo_cero.referencia, 0)
        self.assertTrue(maximo_cero.alcanzada)
        self.assertFalse(maximo_cero.excedida)
        self.assertTrue(referencia_meta(1, 0).excedida)
        self.assertFalse(referencia_meta(0, 0).excedida)
        self.assertTrue(referencia_meta(3, 0).alcanzada)
        self.assertTrue(referencia_meta(3, 0).excedida)

    def test_cantidad_invalida(self):
        with self.assertRaises(ValueError):
            referencia_meta(-1, 4)
