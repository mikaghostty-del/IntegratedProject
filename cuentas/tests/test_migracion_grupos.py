"""La instalación limpia provee los perfiles y sus capacidades."""
from django.contrib.auth.models import Group
from django.test import TestCase, TransactionTestCase
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


class MigracionGruposTests(TestCase):
    def test_perfiles_y_permisos_existen_al_instalar(self):
        for rol in ("Administrador", "Coordinador", "Delegado", "Funcionario"):
            with self.subTest(rol=rol):
                grupo = Group.objects.get(name=f"Perfil: {rol}")
                self.assertTrue(grupo.permissions.exists())


class BackfillGruposTests(TransactionTestCase):
    def test_migracion_preserva_cuentas_y_grupos_ajenos(self):
        hojas = MigrationExecutor(connection).loader.graph.leaf_nodes()
        # Retroceder solo Cuentas y las migraciones que dependan de ella.
        # Pedir también las hojas de otras apps puede mezclar avances y retrocesos.
        anteriores = [("cuentas", "0003_renombrar_superadmin_administrador")]
        try:
            ejecutor = MigrationExecutor(connection)
            ejecutor.migrate(anteriores)
            apps = ejecutor.loader.project_state(anteriores).apps
            Usuario = apps.get_model("cuentas", "Usuario")
            Grupo = apps.get_model("auth", "Group")
            ajeno = Grupo.objects.create(name="Grupo histórico")
            canonico, _ = Grupo.objects.get_or_create(name="Perfil: Coordinador")
            Tipo = apps.get_model("contenttypes", "ContentType")
            Permiso = apps.get_model("auth", "Permission")
            tipo, _ = Tipo.objects.get_or_create(app_label="cuentas", model="usuario")
            excesivo, _ = Permiso.objects.get_or_create(content_type=tipo, codename="perfil_usuarios", defaults={"name": "Permiso histórico"})
            canonico.permissions.add(excesivo)
            usuario = Usuario.objects.create(email="historia@example.com", first_name="Ana", last_name="Prueba", rol="Coordinador", password="hash-historico", version_sesion=7)
            usuario.groups.add(ajeno)
            antes = Usuario.objects.values().get(pk=usuario.pk)
            ejecutor = MigrationExecutor(connection)
            ejecutor.migrate(hojas)
            apps = ejecutor.loader.project_state(hojas).apps
            Usuario = apps.get_model("cuentas", "Usuario")
            restaurado = Usuario.objects.get(pk=usuario.pk)
            despues = Usuario.objects.values().get(pk=usuario.pk)
            self.assertEqual({campo: despues[campo] for campo in antes}, antes)
            self.assertFalse(despues["contrasena_temporal"])
            self.assertEqual(set(restaurado.groups.values_list("name", flat=True)), {"Grupo histórico", "Perfil: Coordinador"})
            from importlib import import_module
            from types import SimpleNamespace
            crear = import_module("cuentas.migrations.0004_grupos_perfil").crear
            antes_grupos = list(Grupo.objects.order_by("pk").values())
            antes_permisos = set(canonico.permissions.values_list("pk", flat=True))
            crear(apps, SimpleNamespace(connection=connection))
            crear(apps, SimpleNamespace(connection=connection))
            self.assertEqual(list(Grupo.objects.order_by("pk").values()), antes_grupos)
            self.assertEqual(set(canonico.permissions.values_list("pk", flat=True)), antes_permisos)
            self.assertEqual(set(restaurado.groups.values_list("name", flat=True)), {"Grupo histórico", "Perfil: Coordinador"})
            from cuentas.models import Usuario as UsuarioActual
            from django.urls import reverse
            self.client.force_login(UsuarioActual.objects.get(pk=usuario.pk))
            antes = list(UsuarioActual.objects.order_by("pk").values())
            respuesta = self.client.post(reverse("cuentas:usuario_crear"), {})
            self.assertEqual(respuesta.status_code, 403)
            self.assertEqual(list(UsuarioActual.objects.order_by("pk").values()), antes)
            self.assertTrue(canonico.permissions.filter(pk=excesivo.pk).exists())
        finally:
            MigrationExecutor(connection).migrate(hojas)
