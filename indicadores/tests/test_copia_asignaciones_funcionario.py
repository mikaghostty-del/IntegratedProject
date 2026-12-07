"""Copia inicial explícita desde la plantilla del período abierto (S7).

Copia cantidades y ponderaciones sin repartirlas, solo a funcionarios compatibles con el
ítem, una vez por persona y período, sin períodos cerrados y sin autor humano inventado.
Un traslado previo no bloquea la copia del alcance nuevo ni borra el historial anterior.
"""
from indicadores.asignaciones import (asignaciones_de, copiar_asignaciones_iniciales,
                                      guardar_asignaciones)
from indicadores.models import AsignacionMetaFuncionario, MetaItem
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from django.core.exceptions import PermissionDenied, ValidationError


class CopiaInicialTests(BaseAsignaciones):
    def test_copia_la_plantilla_del_periodo_abierto_sin_dividirla(self):
        creadas = copiar_asignaciones_iniciales(self.delegado)

        self.assertEqual(len(creadas), 6)  # 2 funcionarios compatibles × 3 metas del cargo
        for persona in (self.funcionario, self.funcionario_2):
            with self.subTest(funcionario=persona.pk):
                filas = {a.item_id: (a.objetivo, a.peso)
                         for a in asignaciones_de(persona, self.periodo)}
                self.assertEqual(filas, {self.item.pk: (10, 60),
                                         self.segundo_item.pk: (5, 30),
                                         self.item_inactivo.pk: (3, 10)})
        for persona in (self.funcionario_ajeno, self.funcionario_otro_cargo,
                        self.funcionario_inactivo):
            with self.subTest(funcionario=persona.pk):
                self.assertFalse(asignaciones_de(persona, self.periodo).exists())
        self.assertFalse(AsignacionMetaFuncionario.objects.filter(
            periodo=self.periodo_cerrado).exists())
        self.assertTrue(all(a.actualizado_por_id is None for a in creadas))

    def test_copia_no_altera_plantillas_actividades_evidencias_ni_cupos(self):
        self.crear_evidencia()
        antes = self.instantanea()
        copiar_asignaciones_iniciales(self.delegado)
        self.assertEqual(self.instantanea(), antes)

    def test_copia_es_idempotente_y_no_sincroniza_ediciones_posteriores(self):
        copiar_asignaciones_iniciales(self.delegado)
        copiar_asignaciones_iniciales(self.delegado)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 6)

        self.plantilla.peso = 55
        self.plantilla.save()
        copiar_asignaciones_iniciales(self.delegado)
        self.assertEqual(asignaciones_de(self.funcionario, self.periodo)
                         .get(item=self.item).peso, 60)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 6)

        from actividades.tests.base import crear_usuario
        from cuentas.validadores import Rol

        nueva = crear_usuario("funcionario3@example.com", Rol.FUNCIONARIO,
                              self.delegacion, self.cargo)
        copiar_asignaciones_iniciales(self.delegado)
        self.assertEqual(asignaciones_de(nueva, self.periodo).count(), 3)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 9)

    def test_copia_solo_admite_periodo_abierto_y_alcance_de_escritura(self):
        with self.assertRaises(ValidationError) as error:
            copiar_asignaciones_iniciales(self.delegado, periodo=self.periodo_cerrado)
        self.assertEqual(error.exception.messages,
                         ["El período está cerrado: no se pueden cambiar asignaciones."])
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

        for actor in (self.funcionario, self.coordinador):
            with self.subTest(rol=actor.rol):
                with self.assertRaises(PermissionDenied):
                    copiar_asignaciones_iniciales(actor)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_copia_no_se_bloquea_por_filas_del_alcance_anterior(self):
        historica = guardar_asignaciones(
            self.delegado, self.funcionario, self.periodo,
            {self.item.pk: (100, 10)})[0]
        MetaItem.objects.create(item=self.item_otro_cargo, periodo=self.periodo,
                                objetivo=4, peso=50)
        self.trasladar(self.funcionario, cargo=self.otro_cargo)

        copiar_asignaciones_iniciales(self.delegado)

        filas = {a.item_id: (a.objetivo, a.peso)
                 for a in asignaciones_de(self.funcionario, self.periodo)}
        self.assertEqual(filas, {self.item_otro_cargo.pk: (4, 50)})
        # La fila histórica del alcance anterior sigue guardada con sus valores.
        historica.refresh_from_db()
        self.assertEqual((historica.item_id, historica.objetivo, historica.peso),
                         (self.item.pk, 10, 100))
