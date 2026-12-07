from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase

from organizacion.models import ReglaAlerta


class ReglasModeloTests(TestCase):
    def test_defaults_y_rechazos(self):
        self.assertEqual(list(ReglaAlerta.objects.order_by('tipo').values_list(
            'tipo', 'dias_anticipacion', 'prioridad', 'activa')),
            [('por_vencer', 7, 'advertencia', True), ('vencida', 0, 'critica', True)])
        antes = list(ReglaAlerta.objects.order_by('pk').values())
        for campos in [dict(tipo='por_vencer', dias_anticipacion=1),
                       dict(tipo='otro', dias_anticipacion=1),
                       dict(tipo='vencida', dias_anticipacion=-1),
                       dict(tipo='vencida', dias_anticipacion=1),
                       dict(tipo='vencida', dias_anticipacion=0, prioridad='otra')]:
            datos = dict(nombre='Inválida', prioridad='critica', activa=True)
            datos.update(campos)
            with self.subTest(campos=campos), self.assertRaises(ValidationError):
                ReglaAlerta.objects.create(**datos)
            self.assertEqual(list(ReglaAlerta.objects.order_by('pk').values()), antes)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ReglaAlerta.objects.filter(tipo='vencida').update(tipo='por_vencer')
        self.assertEqual(list(ReglaAlerta.objects.order_by('pk').values()), antes)
        for cambios in [dict(tipo='otro'), dict(prioridad='otra'),
                        dict(dias_anticipacion=-1), dict(dias_anticipacion=1)]:
            with self.subTest(cambios=cambios), self.assertRaises(IntegrityError):
                with transaction.atomic():
                    ReglaAlerta.objects.filter(tipo='vencida').update(**cambios)
            self.assertEqual(list(ReglaAlerta.objects.order_by('pk').values()), antes)


class MigracionReglasTests(TransactionTestCase):
    def test_preserva_catalogo_y_metas_al_revertir_y_aplicar(self):
        self.assertTrue(connection.settings_dict['NAME'].startswith('file:memorydb_') or
                        connection.settings_dict['NAME'] == ':memory:')
        anterior = [('organizacion', '0004_perfil_organizacion_comunitaria')]
        actual = [('organizacion', '0005_reglaalerta')]
        try:
            MigrationExecutor(connection).migrate(anterior)
            from organizacion.models import Delegacion, Cargo
            from indicadores.models import Item, Periodo, MetaItem
            from datetime import date
            delegacion = Delegacion.objects.create(nombre='Migración')
            cargo = Cargo.objects.create(nombre='Cargo migración')
            item = Item.objects.create(nombre='Ítem', cargo=cargo, delegacion=delegacion)
            periodo = Periodo.objects.create(nombre='Período', fecha_inicio=date(2026, 1, 1), fecha_fin=date(2026, 12, 31))
            MetaItem.objects.create(item=item, periodo=periodo, objetivo=10, peso=50)
            antes = (list(Delegacion.objects.values()), list(Item.objects.values()),
                     list(Periodo.objects.values()), list(MetaItem.objects.values()))
            MigrationExecutor(connection).migrate(actual)
            self.assertEqual(ReglaAlerta.objects.count(), 2)
            self.assertEqual((list(Delegacion.objects.values()), list(Item.objects.values()),
                              list(Periodo.objects.values()), list(MetaItem.objects.values())), antes)
            MigrationExecutor(connection).migrate(anterior)
            self.assertEqual((list(Delegacion.objects.values()), list(Item.objects.values()),
                              list(Periodo.objects.values()), list(MetaItem.objects.values())), antes)
        finally:
            MigrationExecutor(connection).migrate(actual)
