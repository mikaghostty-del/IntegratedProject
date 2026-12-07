import hashlib

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import (
    AsignacionDirectiva,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    RegistroAuditoria,
)

MIGRACION_ANTERIOR = [('organizacion', '0009_personas_directiva')]
MIGRACION_PERSONAS = [('organizacion', '0010_persona_asignaciondirectiva_registroauditoria')]
def clave_organizacion(nombre):
    return hashlib.sha256(nombre.encode('utf-8')).hexdigest()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MigracionPersonasTests(TransactionTestCase):
    """La migración preserva la directiva existente sin inventar RUT ni fusionar nombres (S1, L9)."""

    def test_preserva_directiva_sin_inventar_rut_ni_fusionar_nombres(self):
        self.assertEqual(connection.vendor, 'sqlite')
        executor = MigrationExecutor(connection)
        esquema_completo = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate(MIGRACION_ANTERIOR)
            apps = executor.loader.project_state(MIGRACION_ANTERIOR).apps
            Delegacion = apps.get_model('organizacion', 'Delegacion')
            Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
            PersonaDirectiva = apps.get_model('organizacion', 'PersonaDirectiva')
            norte = Delegacion.objects.create(nombre='Norte', activa=True)
            junta = Organizacion.objects.create(
                nombre='Junta Norte', clave_nombre=hashlib.sha256(b'junta norte').hexdigest(),
                delegacion_id=norte.pk, activa=True)
            club = Organizacion.objects.create(
                nombre='Club Sur', clave_nombre=hashlib.sha256(b'club sur').hexdigest(),
                delegacion_id=norte.pk, activa=True)
            PersonaDirectiva.objects.create(organizacion_id=junta.pk, cargo='presidente',
                                            nombre='Ana Pérez', telefono='+56911111111', email='')
            PersonaDirectiva.objects.create(organizacion_id=club.pk, cargo='presidente',
                                            nombre='Ana Pérez', telefono='', email='ana@ejemplo.cl')
            PersonaDirectiva.objects.create(organizacion_id=junta.pk, cargo='tesorero',
                                            nombre='Luis Soto', telefono='221234567', email='')

            MigrationExecutor(connection).migrate(MIGRACION_PERSONAS)
            apps = MigrationExecutor(connection).loader.project_state(MIGRACION_PERSONAS).apps
            Persona = apps.get_model('organizacion', 'Persona')
            Asignacion = apps.get_model('organizacion', 'AsignacionDirectiva')
            Auditoria = apps.get_model('organizacion', 'RegistroAuditoria')

            personas = list(Persona.objects.order_by('pk'))
            self.assertEqual(len(personas), 3, 'cada registro de directiva conserva su persona')
            self.assertEqual([(p.nombre, p.telefono, p.email, p.rut, p.preservada) for p in personas],
                             [('Ana Pérez', '+56911111111', '', '', True),
                              ('Ana Pérez', '', 'ana@ejemplo.cl', '', True),
                              ('Luis Soto', '221234567', '', '', True)])
            self.assertEqual(Persona.objects.filter(nombre='Ana Pérez').count(), 2,
                             'los nombres iguales no se fusionan')
            asignaciones = list(Asignacion.objects.order_by('pk'))
            self.assertEqual(
                [(a.persona_id, a.organizacion_id, a.cargo, a.tipo, a.fecha_inicio,
                  a.fecha_termino_prevista, a.fecha_termino_efectiva, a.preservada) for a in asignaciones],
                [(personas[0].pk, junta.pk, 'presidente', 'titular', None, None, None, True),
                 (personas[1].pk, club.pk, 'presidente', 'titular', None, None, None, True),
                 (personas[2].pk, junta.pk, 'tesorero', 'titular', None, None, None, True)])
            self.assertEqual(PersonaDirectiva.objects.count(), 3,
                             'la tabla que usa la interfaz actual no se modifica')
            preservaciones = Auditoria.objects.filter(accion='preservacion')
            self.assertEqual(preservaciones.count(), 3)
            self.assertEqual(set(preservaciones.values_list('modelo', flat=True)), {'persona'})
            self.assertFalse(preservaciones.exclude(actor_id=None).exists())
            for registro in preservaciones:
                self.assertEqual(registro.detalle['origen'], 'persona_directiva')
                self.assertIn(registro.detalle['origen_id'],
                              list(PersonaDirectiva.objects.values_list('pk', flat=True)))

            # El esquema actual completa la preservación y deja el RUT ausente en NULL.
            MigrationExecutor(connection).migrate(esquema_completo)
            self.assertEqual(Persona.objects.count(), 3)
            self.assertEqual(Persona.objects.filter(rut__isnull=True).count(), 3)
            self.assertEqual(Persona.objects.filter(rut='').count(), 0)
            self.assertEqual(AsignacionDirectiva.objects.filter(tipo='titular').count(), 3)
            self.assertEqual(RegistroAuditoria.objects.filter(accion='preservacion').count(), 3)
            self.assertEqual(OrganizacionComunitaria.objects.count(), 2)
            admin = Usuario.objects.create_user(
                email='admin@ejemplo.cl', password='Clave!Prueba873',
                first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
            self.client.force_login(admin)
            respuesta = self.client.get(f'/organizacion/comunitarias/{junta.pk}/')
            self.assertEqual(respuesta.status_code, 200)
            for texto in ('Ana Pérez', '+56911111111', 'Luis Soto', '221234567', 'Tesorero'):
                self.assertContains(respuesta, texto)
        finally:
            MigrationExecutor(connection).migrate(esquema_completo)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MigracionUnicidadRutTests(TransactionTestCase):
    """0011 lleva los RUT vacíos a NULL y exige unicidad sin borrar ni fusionar (S1-S3, L2).

    La migración nueva no edita ``0010``: ``PersonaDirectiva`` sigue intacta y los
    registros preservados conservan su vínculo con la organización. Un duplicado
    previo detiene la migración antes de alterar el esquema o los datos. Estas
    pruebas no dependen del motor: se ejecutan igual en SQLite y en MySQL.
    """

    def setUp(self):
        self.esquema_completo = MigrationExecutor(connection).loader.graph.leaf_nodes()

    def migrar(self, destino):
        MigrationExecutor(connection).migrate(destino)
        return MigrationExecutor(connection).loader.project_state(destino).apps

    def datos_historicos(self, apps):
        """Organización de prueba con dos personas sin RUT del mismo nombre y una con RUT."""
        Delegacion = apps.get_model('organizacion', 'Delegacion')
        Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
        Persona = apps.get_model('organizacion', 'Persona')
        Asignacion = apps.get_model('organizacion', 'AsignacionDirectiva')
        Auditoria = apps.get_model('organizacion', 'RegistroAuditoria')
        norte = Delegacion.objects.create(nombre='Norte', activa=True)
        junta = Organizacion.objects.create(
            nombre='Junta Norte', clave_nombre=clave_organizacion('junta norte'),
            delegacion_id=norte.pk, activa=True)
        club = Organizacion.objects.create(
            nombre='Club Sur', clave_nombre=clave_organizacion('club sur'),
            delegacion_id=norte.pk, activa=True)
        ana = Persona.objects.create(rut='', nombre='Ana Pérez', telefono='+56911111111',
                                     email='', preservada=True)
        ana_otra = Persona.objects.create(rut='', nombre='Ana Pérez', telefono='',
                                         email='ana@ejemplo.cl', preservada=True)
        luis = Persona.objects.create(rut='11.111.111-1', nombre='Luis Soto',
                                      telefono='221234567', email='')
        asignaciones = [
            Asignacion.objects.create(persona_id=ana.pk, organizacion_id=junta.pk,
                                      cargo='presidente', tipo='titular', preservada=True),
            Asignacion.objects.create(persona_id=ana_otra.pk, organizacion_id=club.pk,
                                      cargo='presidente', tipo='titular', preservada=True),
            Asignacion.objects.create(persona_id=luis.pk, organizacion_id=junta.pk,
                                      cargo='tesorero', tipo='titular'),
        ]
        Auditoria.objects.create(
            modelo='persona', objeto_id=ana.pk, accion='preservacion',
            detalle={'origen': 'persona_directiva', 'origen_id': ana.pk})
        return [ana, ana_otra, luis], asignaciones

    def test_convierte_los_vacios_en_nulo_y_conserva_personas_y_vinculos(self):
        apps = self.migrar(MIGRACION_PERSONAS)
        _, asignaciones = self.datos_historicos(apps)
        vínculos = [(a.pk, a.persona_id, a.organizacion_id, a.cargo, a.tipo)
                    for a in asignaciones]

        self.migrar(self.esquema_completo)

        self.assertEqual(Persona.objects.count(), 3)
        self.assertEqual(list(Persona.objects.order_by('pk').values_list('rut', flat=True)),
                         [None, None, '11111111-1'],
                         'los vacíos quedan en NULL y los RUT válidos se normalizan')
        self.assertEqual(Persona.objects.filter(rut='').count(), 0)
        self.assertEqual(Persona.objects.filter(nombre='Ana Pérez').count(), 2,
                         'los nombres iguales no se fusionan')
        self.assertEqual(
            list(AsignacionDirectiva.objects.order_by('pk')
                 .values_list('pk', 'persona_id', 'organizacion_id', 'cargo', 'tipo')),
            vínculos, 'los vínculos con la organización se conservan')
        self.assertEqual(RegistroAuditoria.objects.count(), 1,
                         'la migración solo cambia el valor del RUT')

        # Un consumidor que compare la forma canónica debe chocar con la fila
        # histórica ya normalizada: la base compara cadenas, así que si el valor
        # histórico siguiera con puntos este SQL pasaría sin error.
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        'INSERT INTO organizacion_persona '
                        '(rut, nombre, telefono, email, preservada) '
                        'VALUES (%s, %s, %s, %s, %s)',
                        ['11111111-1', 'Otra Ana', '', '', False])
        self.assertEqual(Persona.objects.count(), 3)

    def test_la_persona_historica_normalizada_se_reutiliza_en_el_alta_publica(self):
        apps = self.migrar(MIGRACION_PERSONAS)
        Delegacion = apps.get_model('organizacion', 'Delegacion')
        Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
        Persona = apps.get_model('organizacion', 'Persona')
        Asignacion = apps.get_model('organizacion', 'AsignacionDirectiva')
        norte = Delegacion.objects.create(nombre='Norte', activa=True)
        junta = Organizacion.objects.create(
            nombre='Junta Norte', clave_nombre=clave_organizacion('junta norte'),
            delegacion_id=norte.pk, activa=True)
        historica = Persona.objects.create(
            rut='12.345.678-5', nombre='Ana Pérez', telefono='+56911111111',
            email='', preservada=True)
        Asignacion.objects.create(persona_id=historica.pk, organizacion_id=junta.pk,
                                  cargo='presidente', tipo='titular', preservada=True)
        try:
            self.migrar(self.esquema_completo)

            persona = Persona.objects.get()
            self.assertEqual((persona.pk, persona.rut), (historica.pk, '12345678-5'))
            admin = Usuario.objects.create_user(
                email='admin@ejemplo.cl', password='Clave!Prueba873', first_name='Ana',
                last_name='Prueba', rol=Rol.ADMINISTRADOR)
            self.client.force_login(admin)
            respuesta = self.client.post(
                f'/organizacion/comunitarias/{junta.pk}/directiva/nueva/',
                {'rut': '12.345.678-5', 'nombre': 'Ana Pérez',
                 'telefono': '+56911111111', 'email': '', 'cargo': '', 'tipo': '',
                 'es_contacto': 'on', 'fecha_inicio': '', 'fecha_termino_prevista': '',
                 'respaldo_fecha': '', 'respaldo_referencia': ''}, follow=True)

            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, 'Se reutilizó la persona con RUT 12345678-5')
            self.assertEqual(Persona.objects.count(), 1,
                             'la consulta pública no puede crear una segunda identidad')
            self.assertEqual(AsignacionDirectiva.objects.count(), 2)
        finally:
            MigrationExecutor(connection).migrate(self.esquema_completo)

    def test_rechaza_un_rut_historico_invalido_sin_modificar_datos(self):
        apps = self.migrar(MIGRACION_PERSONAS)
        Delegacion = apps.get_model('organizacion', 'Delegacion')
        Persona = apps.get_model('organizacion', 'Persona')
        Delegacion.objects.create(nombre='Norte', activa=True)
        Persona.objects.create(rut='12.345.678-9', nombre='Ana Pérez',
                               telefono='+56911111111', email='')
        try:
            with self.assertRaises(RuntimeError) as error:
                MigrationExecutor(connection).migrate(self.esquema_completo)

            mensaje = str(error.exception)
            self.assertIn('unicidad', mensaje)
            for dato_personal in ('12.345.678-9', 'Ana Pérez'):
                self.assertNotIn(dato_personal, mensaje)
            with connection.cursor() as cursor:
                cursor.execute('SELECT rut FROM organizacion_persona ORDER BY id')
                self.assertEqual([fila[0] for fila in cursor.fetchall()], ['12.345.678-9'],
                                 'un RUT inválido no se reescribe: se rechaza')
        finally:
            with connection.cursor() as cursor:
                cursor.execute('UPDATE organizacion_persona SET rut = %s WHERE rut = %s',
                               ['11111111-1', '12.345.678-9'])
            MigrationExecutor(connection).migrate(self.esquema_completo)

        self.assertEqual(list(Persona.objects.values_list('rut', flat=True)),
                         ['11111111-1'])

    def test_rechaza_duplicados_previos_antes_de_alterar_los_datos(self):
        apps = self.migrar(MIGRACION_PERSONAS)
        Delegacion = apps.get_model('organizacion', 'Delegacion')
        Persona = apps.get_model('organizacion', 'Persona')
        Delegacion.objects.create(nombre='Norte', activa=True)
        # Dos escrituras equivalentes del mismo RUT que la restricción condicional
        # de 0010 no detecta porque compara cadenas distintas.
        Persona.objects.create(rut='12.345.678-5', nombre='Ana Pérez',
                               telefono='+56911111111', email='')
        Persona.objects.create(rut='12345678-5', nombre='Otra Ana', telefono='', email='')
        try:
            with self.assertRaises(RuntimeError) as error:
                MigrationExecutor(connection).migrate(self.esquema_completo)

            mensaje = str(error.exception)
            self.assertIn('unicidad', mensaje)
            for dato_personal in ('12.345.678-5', '12345678-5', 'Ana Pérez', 'Otra Ana'):
                self.assertNotIn(dato_personal, mensaje,
                                 'el aviso no expone RUT ni nombres')
            with connection.cursor() as cursor:
                cursor.execute('SELECT rut FROM organizacion_persona ORDER BY id')
                self.assertEqual([fila[0] for fila in cursor.fetchall()],
                                 ['12.345.678-5', '12345678-5'],
                                 'no se modifican datos antes de rechazar')
        finally:
            # La corrección es una decisión humana: se cambia el dato duplicado
            # sin borrar personas ni inventar fusiones.
            with connection.cursor() as cursor:
                cursor.execute('UPDATE organizacion_persona SET rut = %s WHERE rut = %s',
                               ['22.222.222-2', '12345678-5'])
            MigrationExecutor(connection).migrate(self.esquema_completo)

        self.assertEqual(Persona.objects.count(), 2)
        self.assertEqual(sorted(Persona.objects.values_list('rut', flat=True)),
                         ['12345678-5', '22222222-2'],
                         'solo se normaliza el formato; la identidad y los vínculos se conservan')

    def test_la_reversion_restaura_el_rut_vacio_sin_borrar_personas_ni_vinculos(self):
        norte = Delegacion.objects.create(nombre='Norte')
        junta = OrganizacionComunitaria.objects.create(nombre='Junta Norte', delegacion=norte)
        historica = Persona(nombre='Ana Histórica', telefono='221234567', preservada=True)
        historica.save()
        registrada = Persona(nombre='Luis Soto', rut='11.111.111-1', telefono='221234567')
        registrada.save()
        for persona, cargo in ((historica, 'presidente'), (registrada, 'tesorero')):
            AsignacionDirectiva(persona=persona, organizacion=junta, cargo=cargo,
                                tipo='titular', preservada=True).save()
        self.assertIsNone(historica.rut)

        try:
            apps = self.migrar(MIGRACION_PERSONAS)
            Persona0010 = apps.get_model('organizacion', 'Persona')
            Asignacion0010 = apps.get_model('organizacion', 'AsignacionDirectiva')
            self.assertEqual(
                list(Persona0010.objects.order_by('pk').values_list('rut', flat=True)),
                ['', '11111111-1'], 'la reversión devuelve NULL a la cadena vacía')
            self.assertEqual(Asignacion0010.objects.count(), 2,
                             'la reversión no borra vínculos')
            self.assertEqual(list(Asignacion0010.objects.values_list('preservada', flat=True)),
                             [True, True])
        finally:
            MigrationExecutor(connection).migrate(self.esquema_completo)

        self.assertEqual(
            list(Persona.objects.order_by('pk').values_list('rut', flat=True)),
            [None, '11111111-1'])
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)
