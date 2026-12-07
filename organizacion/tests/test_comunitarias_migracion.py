import hashlib

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MigracionPerfilTests(TransactionTestCase):
    def test_conserva_catalogo_anterior_en_base_aislada(self):
        self.assertEqual(connection.vendor, 'sqlite')
        self.assertTrue(connection.settings_dict['NAME'].startswith('file:memorydb_') or
                        connection.settings_dict['NAME'] == ':memory:')
        executor = MigrationExecutor(connection)
        esquema_completo = executor.loader.graph.leaf_nodes()
        anterior = [('organizacion', '0003_organizacioncomunitaria')]
        actual = [('organizacion', '0004_perfil_organizacion_comunitaria')]
        try:
            executor.migrate(anterior)
            apps = executor.loader.project_state(anterior).apps
            Delegacion = apps.get_model('organizacion', 'Delegacion')
            Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
            norte = Delegacion.objects.create(nombre='Norte', activa=True)
            sur = Delegacion.objects.create(nombre='Sur', activa=True)
            clave = hashlib.sha256('junta norte'.encode()).hexdigest()
            Organizacion.objects.create(nombre='Junta Norte', clave_nombre=clave, delegacion_id=norte.pk, activa=True)
            Organizacion.objects.create(nombre='Club Sur', clave_nombre=hashlib.sha256(b'club sur').hexdigest(), delegacion_id=sur.pk, activa=False)
            MigrationExecutor(connection).migrate(actual)
            perfiles = MigrationExecutor(connection).loader.project_state(actual).apps.get_model(
                'organizacion', 'OrganizacionComunitaria')
            for perfil in perfiles.objects.all():
                self.assertEqual((perfil.tipo, perfil.domicilio_legal, perfil.socios_activos,
                                  perfil.fecha_constitucion, perfil.numero_registro_pj,
                                  perfil.fecha_inscripcion, perfil.registro_directorio),
                                 ('', '', None, None, '', None, ''))
            # Las vistas actuales requieren el esquema actual, incluida la campana.
            MigrationExecutor(connection).migrate(esquema_completo)
            admin = Usuario.objects.create_user(email='admin@ejemplo.cl', password='Clave!Prueba873',
                first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
            self.client.force_login(admin)
            respuesta = self.client.get('/organizacion/comunitarias/')
            self.assertEqual(respuesta.status_code, 200)
            filas = {o.nombre: o for o in respuesta.context['organizaciones']}
            self.assertEqual(len(filas), 2)
            self.assertEqual((filas['Junta Norte'].clave_nombre, filas['Junta Norte'].delegacion_id, filas['Junta Norte'].activa), (clave, norte.pk, True))
            self.assertEqual((filas['Club Sur'].delegacion_id, filas['Club Sur'].activa), (sur.pk, False))
            for o in filas.values():
                self.assertEqual((o.categoria_id, o.domicilio_legal, o.socios_activos, o.fecha_constitucion,
                                  o.numero_registro_pj, o.fecha_inscripcion, o.registro_directorio),
                                 (None, '', None, None, '', None, ''))
            duplicado = self.client.post('/organizacion/comunitarias/nueva/', {'nombre': ' JUNTA NORTE ', 'delegacion': sur.pk})
            self.assertContains(duplicado, 'Ya existe una organización con ese nombre.')
            self.assertEqual(len(self.client.get('/organizacion/comunitarias/').context['organizaciones']), 2)
        finally:
            MigrationExecutor(connection).migrate(esquema_completo)
