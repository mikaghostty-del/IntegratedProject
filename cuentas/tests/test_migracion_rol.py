"""Ida y vuelta del renombre con modelos históricos y datos solo de prueba."""

from copy import deepcopy

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone


class MigracionRolTests(TransactionTestCase):
    anterior = ("cuentas", "0002_usuario_version_sesion")
    vigente = ("cuentas", "0003_renombrar_superadmin_administrador")

    def migrar(self, destino, hojas):
        ejecutor = MigrationExecutor(connection)
        objetivos = [hoja for hoja in hojas if hoja[0] != "cuentas"] + [destino]
        ejecutor.migrate(objetivos)
        return ejecutor.loader.project_state(objetivos).apps

    def preparar_datos(self, apps):
        Usuario = apps.get_model("cuentas", "Usuario")
        delegacion = apps.get_model("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = apps.get_model("organizacion", "Cargo").objects.create(nombre="Analista")
        grupo = apps.get_model("auth", "Group").objects.create(name="Grupo de prueba")
        tipo, _ = apps.get_model("contenttypes", "ContentType").objects.get_or_create(
            app_label="cuentas", model="usuario",
        )
        permiso, _ = apps.get_model("auth", "Permission").objects.get_or_create(
            content_type_id=tipo.pk, codename="change_usuario",
            defaults={"name": "Modificar usuario"},
        )
        identidades = [
            ("Superadmin", True, False, False),
            ("Superadmin", False, True, True),
            ("Superadmin", True, True, False),
            ("Coordinador", True, True, True),
            ("Delegado", False, False, False),
            ("Funcionario", True, False, False),
        ]
        for indice, (rol, activo, personal, superusuario) in enumerate(identidades):
            # create usa el modelo histórico, sin save ni validación del modelo vivo.
            usuario = Usuario.objects.create(
                email=f"historia{indice}@example.com", first_name="Ana", last_name="Pérez",
                password=f"hash-historico-{indice}", rol=rol, is_active=activo,
                is_staff=personal, is_superuser=superusuario, version_sesion=indice + 7,
                delegacion_id=delegacion.pk if indice != 0 else None,
                cargo_id=cargo.pk if indice != 0 else None,
                last_login=timezone.now(), date_joined=timezone.now(),
            )
            usuario.groups.add(grupo)
            usuario.user_permissions.add(permiso)
            apps.get_model("admin", "LogEntry").objects.create(
                user_id=usuario.pk, content_type_id=tipo.pk, object_id=str(usuario.pk),
                object_repr=usuario.email, action_flag=2, change_message="Referencia histórica",
            )

    def instantanea(self, apps):
        Usuario = apps.get_model("cuentas", "Usuario")
        modelos = {
            "usuarios": Usuario,
            "grupos_usuario": Usuario.groups.through,
            "permisos_usuario": Usuario.user_permissions.through,
            "auditoria": apps.get_model("admin", "LogEntry"),
            "delegaciones": apps.get_model("organizacion", "Delegacion"),
            "cargos": apps.get_model("organizacion", "Cargo"),
            "grupos": apps.get_model("auth", "Group"),
            "permisos": apps.get_model("auth", "Permission"),
            "tipos": apps.get_model("contenttypes", "ContentType"),
        }
        return {
            nombre: list(modelo.objects.order_by("pk").values())
            for nombre, modelo in modelos.items()
        }

    def comprobar_esquema(self, apps, nombre, longitud):
        Usuario = apps.get_model("cuentas", "Usuario")
        campo = Usuario._meta.get_field("rol")
        self.assertEqual(campo.max_length, longitud)
        self.assertEqual(list(campo.choices), [
            (nombre, nombre), ("Coordinador", "Coordinador"),
            ("Delegado", "Delegado"), ("Funcionario", "Funcionario"),
        ])
        restriccion = next(
            regla for regla in Usuario._meta.constraints if regla.name == "usuario_rol_valido"
        )
        self.assertEqual(restriccion.condition.children, [
            ("rol__in", [nombre, "Coordinador", "Delegado", "Funcionario"]),
        ])
        with connection.cursor() as cursor:
            restricciones = connection.introspection.get_constraints(cursor, Usuario._meta.db_table)
        self.assertTrue(restricciones["usuario_rol_valido"]["check"])
        invalido = "Superadmin" if nombre == "Administrador" else "Administrador"
        with self.assertRaises(IntegrityError), transaction.atomic():
            Usuario.objects.filter(email="historia0@example.com").update(rol=invalido)

    def otras_restricciones(self, apps):
        return [
            regla.deconstruct() for regla in apps.get_model("cuentas", "Usuario")._meta.constraints
            if regla.name != "usuario_rol_valido"
        ]

    def test_ida_y_vuelta_solo_modifica_rol_y_conserva_referencias(self):
        hojas = MigrationExecutor(connection).loader.graph.leaf_nodes()
        try:
            anteriores = self.migrar(self.anterior, hojas)
            self.preparar_datos(anteriores)
            original = self.instantanea(anteriores)
            self.assertEqual(len(original["usuarios"]), 6)
            self.comprobar_esquema(anteriores, "Superadmin", 11)
            otras = self.otras_restricciones(anteriores)

            actuales = self.migrar(self.vigente, hojas)
            esperado = deepcopy(original)
            for usuario in esperado["usuarios"]:
                if usuario["rol"] == "Superadmin":
                    usuario["rol"] = "Administrador"
            self.assertEqual(self.instantanea(actuales), esperado)
            self.comprobar_esquema(actuales, "Administrador", 13)
            self.assertEqual(self.otras_restricciones(actuales), otras)

            restaurados = self.migrar(self.anterior, hojas)
            self.assertEqual(self.instantanea(restaurados), original)
            self.comprobar_esquema(restaurados, "Superadmin", 11)
            self.assertEqual(self.otras_restricciones(restaurados), otras)
        finally:
            # Restaurar todas las hojas incluso si falla una aserción de la migración.
            MigrationExecutor(connection).migrate(hojas)
