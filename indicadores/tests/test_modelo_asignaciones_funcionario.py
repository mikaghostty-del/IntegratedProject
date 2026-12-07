"""Modelo y esquema de las asignaciones por funcionario (S1-S3).

Cubre la identidad propia (funcionario, ítem, período), los límites de cantidad y
ponderación, el presupuesto de 100 % de la persona y la conservación de las reglas
anteriores de la plantilla por cargo.
"""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from indicadores.models import AsignacionMetaFuncionario, Item, MetaItem
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones


class AsignacionModeloTests(BaseAsignaciones):
    def test_cada_funcionario_conserva_su_propia_cantidad_y_ponderacion(self):
        primera = AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.item,
                                            periodo=self.periodo, objetivo=10, peso=60)
        primera.full_clean()
        primera.save()
        segunda = AsignacionMetaFuncionario(funcionario=self.funcionario_2, item=self.item,
                                            periodo=self.periodo, objetivo=4, peso=25)
        segunda.full_clean()
        segunda.save()

        self.assertEqual([(a.funcionario_id, a.objetivo, a.peso) for a in
                          AsignacionMetaFuncionario.objects.filter(
                              funcionario_id=self.funcionario.pk, periodo=self.periodo)],
                         [(self.funcionario.pk, 10, 60)])
        self.assertEqual([(a.funcionario_id, a.objetivo, a.peso) for a in
                          AsignacionMetaFuncionario.objects.filter(
                              funcionario_id=self.funcionario_2.pk, periodo=self.periodo)],
                         [(self.funcionario_2.pk, 4, 25)])

    def test_expone_los_atributos_que_usa_el_calculo_existente(self):
        asignacion = AsignacionMetaFuncionario(
            funcionario=self.funcionario, item=self.item, periodo=self.periodo,
            objetivo=10, peso=60)
        asignacion.full_clean()
        asignacion.save()

        from agenda.cumplimiento import calcular_filas

        fila, = calcular_filas(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario, periodo=self.periodo), {asignacion.item_id: 5})
        self.assertEqual((fila.item, fila.peso, fila.meta), (self.item, 60, Decimal("10")))
        self.assertEqual((fila.porcentaje, fila.ponderado), (Decimal("50"), Decimal("30")))

    def test_cantidad_y_ponderacion_respetan_sus_limites(self):
        invalida = AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.item,
                                             periodo=self.periodo, objetivo=0, peso=0)
        with self.assertRaises(ValidationError) as error:
            invalida.full_clean()
        self.assertIn("objetivo", error.exception.message_dict)
        self.assertIn("peso", error.exception.message_dict)

        with self.assertRaises(ValidationError) as error:
            AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.item,
                                      periodo=self.periodo, objetivo=1, peso=101).full_clean()
        self.assertIn("El peso debe estar entre 1 y 100.", str(error.exception))

        for peso in (1, 100):
            with self.subTest(peso=peso):
                AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.item,
                                          periodo=self.periodo, objetivo=1, peso=peso).full_clean()

    def test_asignacion_duplicada_y_suma_mayor_a_100_se_rechazan(self):
        AsignacionMetaFuncionario.objects.create(
            funcionario=self.funcionario, item=self.item, periodo=self.periodo,
            objetivo=10, peso=60)
        with self.assertRaises(ValidationError) as error:
            AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.item,
                                      periodo=self.periodo, objetivo=1, peso=1).full_clean()
        self.assertIn("Este funcionario ya tiene una meta de este ítem en este período.",
                      str(error.exception))
        with self.assertRaises(IntegrityError), transaction.atomic():
            AsignacionMetaFuncionario.objects.create(
                funcionario=self.funcionario, item=self.item, periodo=self.periodo,
                objetivo=1, peso=1)

        with self.assertRaises(ValidationError) as error:
            AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.segundo_item,
                                      periodo=self.periodo, objetivo=1, peso=60).full_clean()
        self.assertIn("Los pesos suman 120 y no pueden pasar de 100.", str(error.exception))
        AsignacionMetaFuncionario(funcionario=self.funcionario, item=self.segundo_item,
                                  periodo=self.periodo, objetivo=1, peso=40).full_clean()

    def test_presupuesto_de_peso_solo_considera_el_alcance_vigente(self):
        historica = AsignacionMetaFuncionario.objects.create(
            funcionario=self.funcionario, item=self.item, periodo=self.periodo,
            objetivo=10, peso=100)
        self.trasladar(self.funcionario, cargo=self.otro_cargo)

        nueva = AsignacionMetaFuncionario(
            funcionario=self.funcionario, item=self.item_otro_cargo,
            periodo=self.periodo, objetivo=4, peso=60)
        nueva.full_clean()
        nueva.save()

        with self.assertRaises(ValidationError) as error:
            AsignacionMetaFuncionario(
                funcionario=self.funcionario, item=self.segundo_item_otro_cargo,
                periodo=self.periodo, objetivo=2, peso=50).full_clean()
        self.assertIn("Los pesos suman 110 y no pueden pasar de 100.", str(error.exception))
        # El historial del alcance anterior se conserva con sus valores originales.
        self.assertEqual(AsignacionMetaFuncionario.objects.get(pk=historica.pk).peso, 100)


class ContratosPreviosTests(BaseAsignaciones):
    """La meta por cargo sigue siendo la plantilla compartida, sin cambios de reglas."""

    def test_metaitem_conserva_sus_reglas_de_validacion(self):
        with self.assertRaises(ValidationError) as error:
            MetaItem(item=self.item, periodo=self.periodo, objetivo=1, peso=101).full_clean()
        self.assertIn("El peso debe estar entre 1 y 100.", str(error.exception))
        with self.assertRaises(ValidationError) as error:
            MetaItem(item=self.item, periodo=self.periodo, objetivo=1, peso=1).full_clean()
        self.assertIn("Este ítem ya tiene una meta en este período.", str(error.exception))
        nuevo_item = Item.objects.create(nombre="Nuevo", cargo=self.cargo,
                                         delegacion=self.delegacion)
        with self.assertRaises(ValidationError) as error:
            MetaItem(item=nuevo_item, periodo=self.periodo, objetivo=1, peso=1).full_clean()
        self.assertIn("Los pesos suman 101 y no pueden pasar de 100.", str(error.exception))

    def test_guardar_metas_por_cargo_conserva_su_comportamiento(self):
        from indicadores.ponderaciones import guardar_metas

        guardar_metas(self.delegado, self.cargo, self.periodo,
                      {self.item.pk: (70, 10), self.segundo_item.pk: (20, 5)})
        self.assertEqual(MetaItem.objects.get(item=self.item, periodo=self.periodo).peso, 70)
        self.assertEqual(MetaItem.objects.get(item=self.segundo_item,
                                              periodo=self.periodo).peso, 20)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_modelo_nuevo_no_cambia_los_conteos_de_las_plantillas(self):
        antes = list(MetaItem.objects.order_by("pk").values_list("pk", "objetivo", "peso"))
        # Se siembra con la API pública del modelo: el caso prueba la validación y el
        # almacenamiento, no los servicios de escritura.
        asignacion = AsignacionMetaFuncionario(
            funcionario=self.funcionario, item=self.item, periodo=self.periodo,
            objetivo=10, peso=100)
        asignacion.full_clean()
        asignacion.save()
        self.assertTrue(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario, periodo=self.periodo).exists())
        self.assertEqual(list(MetaItem.objects.order_by("pk").values_list(
            "pk", "objetivo", "peso")), antes)
