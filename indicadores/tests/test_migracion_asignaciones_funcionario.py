"""Migración 0003: copia aditiva de la plantilla del período abierto, con validación previa
de la plantilla de origen y sin tocar las filas históricas (S6, S7).

La migración 0002 solo crea el esquema: si la primera copia no se pudo completar, el
estado con la tabla vacía es legítimo y se puede reintentar después de corregir la
plantilla de origen.
"""
from datetime import date
from importlib import import_module
from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

MIGRACION = "indicadores.migrations.0003_copiar_metas_periodo_abierto"


class MigracionAsignacionesFuncionarioTests(TransactionTestCase):
    """Simula el estado previo (indicadores 0002) con datos reales de todas las apps."""

    def estados(self):
        hojas = MigrationExecutor(connection).loader.graph.leaf_nodes()
        # Indicadores en 0002 (solo esquema) y el resto de las aplicaciones en su hoja
        # actual, para que el Usuario histórico tenga rol, delegación y cargo.
        anteriores = [("indicadores", "0002_asignacion_meta_funcionario")] + [
            nodo for nodo in hojas if nodo[0] != "indicadores"]
        return hojas, anteriores

    def sembrar(self, apps, grupos_invalidos=False):
        Delegacion = apps.get_model("organizacion", "Delegacion")
        Cargo = apps.get_model("organizacion", "Cargo")
        Periodo = apps.get_model("indicadores", "Periodo")
        Item = apps.get_model("indicadores", "Item")
        MetaItem = apps.get_model("indicadores", "MetaItem")
        Usuario = apps.get_model("cuentas", "Usuario")

        def usuario(correo, delegacion, cargo, activo=True):
            return Usuario.objects.create(
                email=correo, password="historica", first_name="Prueba", last_name="Demo",
                rol="Funcionario", delegacion=delegacion, cargo=cargo, is_active=activo)

        datos = SimpleNamespace(
            delegacion=Delegacion.objects.create(nombre="Delegación A"),
            otra_delegacion=Delegacion.objects.create(nombre="Delegación B"),
            cargo=Cargo.objects.create(nombre="Cargo X"),
            otro_cargo=Cargo.objects.create(nombre="Cargo Y"),
            abierto=Periodo.objects.create(
                nombre="Período abierto", fecha_inicio=date(2026, 10, 1),
                fecha_fin=date(2026, 12, 31), abierto=True),
            cerrado=Periodo.objects.create(
                nombre="Período cerrado", fecha_inicio=date(2026, 7, 1),
                fecha_fin=date(2026, 9, 30)),
        )
        datos.item = Item.objects.create(nombre="Visitas", cargo=datos.cargo,
                                         delegacion=datos.delegacion)
        datos.item_2 = Item.objects.create(nombre="Llamadas", cargo=datos.cargo,
                                           delegacion=datos.delegacion)
        datos.item_inactivo = Item.objects.create(nombre="Campaña antigua", cargo=datos.cargo,
                                                  delegacion=datos.delegacion, activo=False)
        datos.item_ajeno = Item.objects.create(nombre="Visitas B", cargo=datos.cargo,
                                               delegacion=datos.otra_delegacion)
        datos.item_otro_cargo = Item.objects.create(nombre="Informes", cargo=datos.otro_cargo,
                                                    delegacion=datos.delegacion)
        MetaItem.objects.create(item=datos.item, periodo=datos.abierto, objetivo=10, peso=60)
        MetaItem.objects.create(item=datos.item_2, periodo=datos.abierto, objetivo=5, peso=30)
        MetaItem.objects.create(item=datos.item_inactivo, periodo=datos.abierto,
                                objetivo=3, peso=10)
        MetaItem.objects.create(item=datos.item_ajeno, periodo=datos.abierto,
                                objetivo=7, peso=100)
        MetaItem.objects.create(item=datos.item_otro_cargo, periodo=datos.abierto,
                                objetivo=2, peso=100)
        MetaItem.objects.create(item=datos.item, periodo=datos.cerrado, objetivo=99, peso=100)
        if grupos_invalidos:
            # Solo el ORM histórico permite un grupo sobre 100: MetaItem.clean lo rechaza.
            datos.item_extra = Item.objects.create(nombre="Extra", cargo=datos.cargo,
                                                   delegacion=datos.delegacion)
            MetaItem.objects.create(item=datos.item_extra, periodo=datos.abierto,
                                    objetivo=5, peso=60)

        datos.funcionario = usuario("f1@ejemplo.cl", datos.delegacion, datos.cargo)
        datos.funcionario_2 = usuario("f2@ejemplo.cl", datos.delegacion, datos.cargo)
        datos.funcionario_ajeno = usuario("f3@ejemplo.cl", datos.otra_delegacion, datos.cargo)
        datos.funcionario_otro_cargo = usuario("f4@ejemplo.cl", datos.delegacion, datos.otro_cargo)
        datos.funcionario_inactivo = usuario("f5@ejemplo.cl", datos.delegacion, datos.cargo,
                                             activo=False)
        return datos

    def filas_por_funcionario(self, Asignacion, funcionario_id, periodo_id):
        return {a.item_id: (a.objetivo, a.peso) for a in Asignacion.objects.filter(
            funcionario_id=funcionario_id, periodo_id=periodo_id)}

    def test_copia_solo_el_periodo_abierto_a_cada_funcionario_compatible(self):
        hojas, anteriores = self.estados()
        try:
            MigrationExecutor(connection).migrate(anteriores)
            apps = MigrationExecutor(connection).loader.project_state(anteriores).apps
            datos = self.sembrar(apps)
            MetaItem = apps.get_model("indicadores", "MetaItem")
            metas_antes = list(MetaItem.objects.order_by("pk").values_list(
                "pk", "item_id", "periodo_id", "objetivo", "peso"))

            MigrationExecutor(connection).migrate(hojas)

            from django.apps import apps as apps_actuales
            Asignacion = apps_actuales.get_model("indicadores", "AsignacionMetaFuncionario")
            MetaItem = apps_actuales.get_model("indicadores", "MetaItem")
            Periodo = apps_actuales.get_model("indicadores", "Periodo")

            heredada = {datos.item.pk: (10, 60), datos.item_2.pk: (5, 30),
                        datos.item_inactivo.pk: (3, 10)}
            for persona in (datos.funcionario, datos.funcionario_2):
                with self.subTest(funcionario=persona.pk):
                    self.assertEqual(self.filas_por_funcionario(
                        Asignacion, persona.pk, datos.abierto.pk), heredada)
            # Cada funcionario recibe solo las metas de su cargo y delegación actuales.
            self.assertEqual(self.filas_por_funcionario(
                Asignacion, datos.funcionario_ajeno.pk, datos.abierto.pk),
                {datos.item_ajeno.pk: (7, 100)})
            self.assertEqual(self.filas_por_funcionario(
                Asignacion, datos.funcionario_otro_cargo.pk, datos.abierto.pk),
                {datos.item_otro_cargo.pk: (2, 100)})
            self.assertFalse(Asignacion.objects.filter(
                funcionario_id=datos.funcionario_inactivo.pk).exists())
            self.assertEqual(Asignacion.objects.count(), 8)

            # Sin copia retroactiva ni cambios en las filas históricas de la plantilla.
            self.assertFalse(Asignacion.objects.filter(periodo_id=datos.cerrado.pk).exists())
            self.assertEqual(list(MetaItem.objects.order_by("pk").values_list(
                "pk", "item_id", "periodo_id", "objetivo", "peso")), metas_antes)
            self.assertEqual(Periodo.objects.count(), 2)
            # La copia no inventa un autor humano ni deja la auditoría vacía.
            self.assertTrue(all(a.actualizado_por_id is None
                                for a in Asignacion.objects.all()))
            self.assertTrue(all(a.actualizado_en is not None
                                for a in Asignacion.objects.all()))
        finally:
            MigrationExecutor(connection).migrate(hojas)

    def test_repetir_la_copia_no_duplica_ni_sobrescribe_lo_ajustado(self):
        hojas, anteriores = self.estados()
        try:
            MigrationExecutor(connection).migrate(anteriores)
            apps = MigrationExecutor(connection).loader.project_state(anteriores).apps
            datos = self.sembrar(apps)

            MigrationExecutor(connection).migrate(hojas)

            from django.apps import apps as apps_actuales
            Asignacion = apps_actuales.get_model("indicadores", "AsignacionMetaFuncionario")
            ajustada = Asignacion.objects.get(funcionario_id=datos.funcionario.pk,
                                              item_id=datos.item.pk,
                                              periodo_id=datos.abierto.pk)
            ajustada.peso, ajustada.objetivo = 25, 4
            ajustada.save(update_fields=["peso", "objetivo"])

            copiar = import_module(MIGRACION).copiar
            copiar(MigrationExecutor(connection).loader.project_state(hojas).apps,
                   SimpleNamespace(connection=connection))

            self.assertEqual(Asignacion.objects.count(), 8)
            self.assertEqual(Asignacion.objects.get(pk=ajustada.pk).peso, 25)
            self.assertEqual(Asignacion.objects.get(
                funcionario_id=datos.funcionario_2.pk, item_id=datos.item.pk,
                periodo_id=datos.abierto.pk).peso, 60)
        finally:
            MigrationExecutor(connection).migrate(hojas)

    def test_plantilla_legacy_invalida_no_escribe_filas_ni_altera_lo_anterior(self):
        hojas, anteriores = self.estados()
        invalida = None
        try:
            MigrationExecutor(connection).migrate(anteriores)
            apps = MigrationExecutor(connection).loader.project_state(anteriores).apps
            datos = self.sembrar(apps, grupos_invalidos=True)
            MetaItem = apps.get_model("indicadores", "MetaItem")
            Asignacion = apps.get_model("indicadores", "AsignacionMetaFuncionario")
            metas_antes = list(MetaItem.objects.order_by("pk").values_list(
                "pk", "item_id", "periodo_id", "objetivo", "peso"))

            with self.assertRaises(ValidationError) as error:
                MigrationExecutor(connection).migrate(hojas)
            self.assertIn("No se puede copiar la plantilla", str(error.exception))
            self.assertIn("suman 160", str(error.exception))

            # El esquema 0002 ya aplicado sigue siendo un estado recuperable y vacío,
            # y la plantilla histórica no cambió ni se normalizó.
            self.assertEqual(Asignacion.objects.count(), 0)
            self.assertEqual(list(MetaItem.objects.order_by("pk").values_list(
                "pk", "item_id", "periodo_id", "objetivo", "peso")), metas_antes)
            invalida = MetaItem.objects.get(item_id=datos.item_extra.pk)
        finally:
            # Solo se retira el dato inválido sembrado por la prueba: la regla no se relaja.
            if invalida is not None:
                invalida.delete()
            MigrationExecutor(connection).migrate(hojas)

    def test_usa_las_fechas_reales_del_periodo_abierto(self):
        """S6: la copia usa las fechas existentes, no un trimestre calendario inventado."""
        hojas, anteriores = self.estados()
        try:
            MigrationExecutor(connection).migrate(anteriores)
            apps = MigrationExecutor(connection).loader.project_state(anteriores).apps
            datos = self.sembrar(apps)
            Periodo = apps.get_model("indicadores", "Periodo")
            # Período abierto con un rango que no coincide con ningún trimestre.
            Periodo.objects.filter(pk=datos.abierto.pk).update(
                fecha_inicio=date(2026, 11, 5), fecha_fin=date(2027, 1, 20))

            MigrationExecutor(connection).migrate(hojas)

            from django.apps import apps as apps_actuales
            Asignacion = apps_actuales.get_model("indicadores", "AsignacionMetaFuncionario")
            fechas = set(Asignacion.objects.values_list(
                "periodo__fecha_inicio", "periodo__fecha_fin"))
            self.assertEqual(fechas, {(date(2026, 11, 5), date(2027, 1, 20))})
            self.assertFalse(Asignacion.objects.filter(periodo__abierto=False).exists())
        finally:
            MigrationExecutor(connection).migrate(hojas)

    def test_cargo_inactivo_no_recibe_asignaciones_nuevas(self):
        """Mismo criterio que la copia explícita: el catálogo inactivo conserva su historial."""
        hojas, anteriores = self.estados()
        try:
            MigrationExecutor(connection).migrate(anteriores)
            apps = MigrationExecutor(connection).loader.project_state(anteriores).apps
            datos = self.sembrar(apps)
            Cargo = apps.get_model("organizacion", "Cargo")
            Cargo.objects.filter(pk=datos.otro_cargo.pk).update(activo=False)

            MigrationExecutor(connection).migrate(hojas)

            from django.apps import apps as apps_actuales
            Asignacion = apps_actuales.get_model("indicadores", "AsignacionMetaFuncionario")
            self.assertFalse(Asignacion.objects.filter(
                funcionario_id=datos.funcionario_otro_cargo.pk).exists())
            self.assertTrue(Asignacion.objects.filter(
                funcionario_id=datos.funcionario.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(hojas)
