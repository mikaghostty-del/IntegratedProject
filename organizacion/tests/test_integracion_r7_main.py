"""Compatibilidad entre R7 y la rama de personas, vigencias y RUT (S11).

R7 agregó ``organizacion.0010_felicitacion_reclamo_funcionario_metas`` y la rama
principal agregó ``organizacion.0010_persona_asignaciondirectiva_registroauditoria``
y ``organizacion.0011_persona_rut_unico_mysql``. Ambas líneas salen de
``0009_personas_directiva``, así que el historial queda con dos hojas. Estas
pruebas comprueban que la unión de ambos historiales deja una sola hoja y que
las dos rutas de actualización previas conservan sus datos: las personas,
asignaciones y RUT ya migrados, y los registros R7 asignados, con respaldo. La
configuración trimestral de metas se retira en ``0013`` sin tocar esos registros.
Ninguna prueba lee el historial de Git ni toca una base activa.
"""

import hashlib
from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import NoReverseMatch, reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import (
    AsignacionDirectiva,
    Cargo,
    CategoriaOrganizacion,
    Delegacion,
    FelicitacionReclamo,
    OrganizacionComunitaria,
    Persona,
    PersonaDirectiva,
)

HOJA_ANTERIOR_R7 = ('organizacion', '0010_felicitacion_reclamo_funcionario_metas')
HOJA_ANTERIOR_MAIN = ('organizacion', '0011_persona_rut_unico_mysql')
HOJA_MERGE = ('organizacion', '0012_merge_persona_felicitaciones')
HOJA_RETIRO = ('organizacion', '0013_retiro_metas_trimestrales')
BASE_COMUN = [('organizacion', '0009_personas_directiva')]
CLAVE = 'Clave!Prueba873'


def clave_organizacion(nombre):
    return hashlib.sha256(nombre.encode('utf-8')).hexdigest()


def hojas_de_cuentas():
    """Permisos y grupos se migran con el estado completo de ``cuentas``."""
    return [nodo for nodo in MigrationExecutor(connection).loader.graph.leaf_nodes() if nodo[0] == 'cuentas']


def migrar(destino):
    MigrationExecutor(connection).migrate(destino)
    return MigrationExecutor(connection).loader.project_state(destino).apps


class GrafoDeMigracionesTests(TransactionTestCase):
    """S11: una sola hoja reúne el historial de personas y el de felicitaciones."""

    def test_hoja_unica_une_personas_y_felicitaciones(self):
        graph = MigrationExecutor(connection).loader.graph
        self.assertIn(HOJA_MERGE, graph.nodes,
                      'la integración requiere la migración de unión de ambos historiales')
        self.assertEqual([nodo for nodo in graph.leaf_nodes() if nodo[0] == 'organizacion'], [HOJA_RETIRO])
        nodo = graph.nodes[HOJA_MERGE]
        self.assertEqual(nodo.operations, [],
                         'la migración de unión no debe cambiar el esquema ni los datos')
        self.assertEqual(set(nodo.dependencies), {HOJA_ANTERIOR_R7, HOJA_ANTERIOR_MAIN})
        plan = graph.forwards_plan(HOJA_RETIRO)
        for anterior in (HOJA_ANTERIOR_R7, HOJA_ANTERIOR_MAIN,
                         ('organizacion', '0009_personas_directiva'), HOJA_MERGE):
            self.assertIn(anterior, plan)
            self.assertLess(plan.index(anterior), plan.index(HOJA_RETIRO))


class RutaMainHaciaR7Tests(TransactionTestCase):
    """S11: una base que ya migró personas, asignaciones y RUT recibe R7 sin pérdida."""

    def test_conserva_personas_asignaciones_y_rut(self):
        esquema_completo = MigrationExecutor(connection).loader.graph.leaf_nodes()
        destino_main = [HOJA_ANTERIOR_MAIN] + hojas_de_cuentas()
        try:
            # Base ya migrada solo hasta 0009: la rama de personas se aplica sola.
            migrar(BASE_COMUN + hojas_de_cuentas())
            apps = migrar(destino_main)
            Delegacion_ = apps.get_model('organizacion', 'Delegacion')
            Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
            Cargo_ = apps.get_model('organizacion', 'Cargo')
            Persona_ = apps.get_model('organizacion', 'Persona')
            Asignacion_ = apps.get_model('organizacion', 'AsignacionDirectiva')
            Registro_ = apps.get_model('organizacion', 'FelicitacionReclamo')
            norte = Delegacion_.objects.create(nombre='Norte')
            junta = Organizacion.objects.create(
                nombre='Junta Norte', clave_nombre=clave_organizacion('junta norte'),
                delegacion_id=norte.pk, activa=True)
            cargo = Cargo_.objects.create(nombre='Gestor')
            delegado = Usuario.objects.create_user(
                email='delegado@ejemplo.cl', password=CLAVE,
                first_name='Ana', last_name='Prueba', rol=Rol.DELEGADO, delegacion_id=norte.pk)
            con_rut = Persona_.objects.create(rut='12345678-5', nombre='Ana Pérez', telefono='+56911111111')
            sin_rut = Persona_.objects.create(rut=None, nombre='Luis Soto', telefono='221234567')
            asignacion = Asignacion_.objects.create(
                persona_id=con_rut.pk, organizacion_id=junta.pk, cargo='presidente', tipo='titular',
                fecha_inicio=date(2024, 1, 1))
            historico = Registro_.objects.create(
                tipo='felicitacion', fecha=date(2026, 1, 5), asunto='Histórico',
                descripcion='Detalle conservado', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk)
            personas_previas = list(Persona_.objects.order_by('pk').values_list('pk', 'rut', 'nombre'))
            asignaciones_previas = list(Asignacion_.objects.order_by('pk').values_list(
                'pk', 'persona_id', 'organizacion_id', 'cargo', 'tipo', 'persona__rut'))

            migrar(esquema_completo)

            self.assertEqual(list(Persona.objects.order_by('pk').values_list('pk', 'rut', 'nombre')),
                             personas_previas, 'la integración no borra ni reescribe personas ni RUT')
            self.assertEqual(list(AsignacionDirectiva.objects.order_by('pk').values_list(
                'pk', 'persona_id', 'organizacion_id', 'cargo', 'tipo', 'persona__rut')),
                asignaciones_previas, 'las asignaciones conservan su persona y su organización')
            self.assertEqual((AsignacionDirectiva.objects.get().pk, Cargo.objects.get(pk=cargo.pk).nombre),
                             (asignacion.pk, 'Gestor'))
            actual = FelicitacionReclamo.objects.get(pk=historico.pk)
            self.assertIsNone(actual.funcionario_id, 'el registro histórico no recibe funcionario inventado')
            self.assertEqual(actual.respaldo.name, '', 'el registro histórico no recibe respaldo inventado')
            self.assertEqual((actual.tipo, actual.asunto, actual.fecha, actual.procedencia, actual.delegacion_id),
                             ('felicitacion', 'Histórico', date(2026, 1, 5), 'Vecino', norte.pk))
            from django.apps import apps as apps_actuales
            with self.assertRaises(LookupError):
                apps_actuales.get_model('organizacion', 'MetaFelicitacionReclamo')
            self.assertEqual(Persona.objects.filter(rut__isnull=True).count(), 1)
            self.assertEqual(Persona.objects.get(pk=sin_rut.pk).rut, None)
        finally:
            migrar(esquema_completo)


class RutaR7HaciaMainTests(TransactionTestCase):
    """S11: una base que ya migró R7 recibe personas, asignaciones y RUT sin pérdida."""

    def test_conserva_registros_asignados_y_respaldo_y_retira_las_metas(self):
        esquema_completo = MigrationExecutor(connection).loader.graph.leaf_nodes()
        destino_r7 = [HOJA_ANTERIOR_R7] + hojas_de_cuentas()
        try:
            # Base ya migrada solo hasta 0009: el historial R7 se aplica primero.
            migrar(BASE_COMUN + hojas_de_cuentas())
            apps = migrar(destino_r7)
            Delegacion_ = apps.get_model('organizacion', 'Delegacion')
            Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
            Cargo_ = apps.get_model('organizacion', 'Cargo')
            PersonaDirectiva_ = apps.get_model('organizacion', 'PersonaDirectiva')
            Registro_ = apps.get_model('organizacion', 'FelicitacionReclamo')
            Meta_ = apps.get_model('organizacion', 'MetaFelicitacionReclamo')
            norte = Delegacion_.objects.create(nombre='Norte')
            junta = Organizacion.objects.create(
                nombre='Junta Norte', clave_nombre=clave_organizacion('junta norte'),
                delegacion_id=norte.pk, activa=True)
            cargo = Cargo_.objects.create(nombre='Gestor')
            delegado = Usuario.objects.create_user(
                email='delegado@ejemplo.cl', password=CLAVE,
                first_name='Ana', last_name='Prueba', rol=Rol.DELEGADO, delegacion_id=norte.pk)
            funcionario = Usuario.objects.create_user(
                email='funcionario@ejemplo.cl', password=CLAVE, first_name='Rosa', last_name='Prueba',
                rol=Rol.FUNCIONARIO, delegacion_id=norte.pk, cargo_id=cargo.pk)
            # Directiva anterior sin migrar todavía: la unión debe preservarla como persona.
            directiva = PersonaDirectiva_.objects.create(
                organizacion_id=junta.pk, cargo='presidente', nombre='Ana Pérez',
                telefono='+56911111111', email='')
            asignado = Registro_.objects.create(
                tipo='felicitacion', fecha=date(2026, 10, 1), asunto='Asignada',
                descripcion='Detalle', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk, funcionario_id=funcionario.pk,
                respaldo='felicitaciones/respaldo.png')
            reclamo = Registro_.objects.create(
                tipo='reclamo', fecha=date(2026, 10, 2), asunto='Reclamo', descripcion='Detalle',
                procedencia='Vecino', delegacion_id=norte.pk, creado_por_id=delegado.pk,
                funcionario_id=funcionario.pk)
            historico = Registro_.objects.create(
                tipo='felicitacion', fecha=date(2026, 1, 5), asunto='Histórico',
                descripcion='Sin asignar', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk, respaldo='')
            Meta_.objects.create(
                funcionario_id=funcionario.pk, anio=2026, trimestre=4,
                meta_felicitaciones=3, maximo_reclamos=0, actualizado_por_id=delegado.pk)
            registros_previos = list(Registro_.objects.order_by('pk').values_list(
                'pk', 'tipo', 'fecha', 'asunto', 'funcionario_id', 'respaldo', 'delegacion_id'))
            self.assertEqual(Meta_.objects.count(), 1)

            migrar(esquema_completo)

            self.assertEqual(list(FelicitacionReclamo.objects.order_by('pk').values_list(
                'pk', 'tipo', 'fecha', 'asunto', 'funcionario_id', 'respaldo', 'delegacion_id')),
                registros_previos, 'los registros R7 conservan asignación, respaldo y estado')
            self.assertIsNone(FelicitacionReclamo.objects.get(pk=historico.pk).funcionario_id)
            self.assertEqual(FelicitacionReclamo.objects.get(pk=asignado.pk).respaldo.name,
                             'felicitaciones/respaldo.png')
            self.assertEqual(FelicitacionReclamo.objects.get(pk=reclamo.pk).funcionario_id, funcionario.pk)
            # La configuración trimestral es lo único que el retiro elimina.
            from django.apps import apps as apps_actuales
            self.assertNotIn('organizacion_metafelicitacionreclamo',
                             connection.introspection.table_names(),
                             'la tabla de metas trimestrales se elimina con sus valores')
            with self.assertRaises(LookupError):
                apps_actuales.get_model('organizacion', 'MetaFelicitacionReclamo')
            # La rama de personas sí se aplica después: preserva la directiva anterior.
            self.assertEqual(Persona.objects.count(), 1)
            persona = Persona.objects.get()
            self.assertEqual((persona.nombre, persona.telefono, persona.rut, persona.preservada),
                             ('Ana Pérez', '+56911111111', None, True))
            self.assertEqual([(a.persona_id, a.organizacion_id, a.cargo, a.tipo, a.preservada)
                              for a in AsignacionDirectiva.objects.order_by('pk')],
                             [(persona.pk, junta.pk, 'presidente', 'titular', True)])
            self.assertEqual(PersonaDirectiva.objects.get(pk=directiva.pk).nombre, 'Ana Pérez')
        finally:
            migrar(esquema_completo)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class RutasCombinadasTests(TestCase):
    """S10, S11: la fusión conserva las rutas de directiva de main y las privadas de R7."""

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password=CLAVE, first_name='Ana', last_name='Prueba',
            rol=Rol.ADMINISTRADOR)
        self.delegado = Usuario.objects.create_user(
            email='delegado@ejemplo.cl', password=CLAVE, first_name='Dora', last_name='Prueba',
            rol=Rol.DELEGADO, delegacion=self.norte)
        self.otro = Usuario.objects.create_user(
            email='otro@ejemplo.cl', password=CLAVE, first_name='Oscar', last_name='Prueba',
            rol=Rol.DELEGADO, delegacion=self.sur)
        self.funcionario = Usuario.objects.create_user(
            email='funcionario@ejemplo.cl', password=CLAVE, first_name='Rosa', last_name='Prueba',
            rol=Rol.FUNCIONARIO, delegacion=self.norte, cargo=self.cargo)
        self.junta = OrganizacionComunitaria.objects.create(
            nombre='Junta Norte', clave_nombre=clave_organizacion('junta norte'),
            delegacion=self.norte, categoria=self.categoria)
        self.persona = Persona(rut='12345678-5', nombre='Ana Pérez', telefono='+56911111111')
        self.persona.save()
        self.asignacion = AsignacionDirectiva(
            persona=self.persona, organizacion=self.junta, cargo='presidente', tipo='titular',
            fecha_inicio=date(2024, 1, 1))
        self.asignacion.save()
        self.ajena = FelicitacionReclamo.objects.create(
            tipo='felicitacion', fecha=date(2026, 10, 1), asunto='Ajena', descripcion='Detalle',
            procedencia='Vecino', delegacion=self.sur, creado_por=self.otro)

    def test_conserva_rutas_de_directiva_y_privadas_de_r7(self):
        self.client.force_login(self.admin)
        ficha_persona = reverse('organizacion:comunitaria_persona_update',
                                args=[self.junta.pk, self.persona.pk])
        self.assertEqual(self.client.get(ficha_persona).status_code, 200)
        cierre = reverse('organizacion:comunitaria_directiva_cerrar',
                         args=[self.junta.pk, self.asignacion.pk])
        respuesta = self.client.post(cierre, {'fecha_efectiva': '2026-06-30'})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(AsignacionDirectiva.objects.get(pk=self.asignacion.pk).fecha_termino_efectiva,
                         date(2026, 6, 30))
        with self.assertRaises(NoReverseMatch):
            reverse('organizacion:comunitaria_directiva_delete', args=[self.junta.pk, self.persona.pk])

        self.assertEqual(self.client.get(reverse('organizacion:felicitacion_reclamo_list')).status_code, 200)
        for nombre in ('organizacion:meta_felicitacion_reclamo_list',
                       'organizacion:meta_felicitacion_reclamo_create'):
            with self.assertRaises(NoReverseMatch):
                reverse(nombre)
        privada = reverse('organizacion:felicitacion_reclamo_respaldo', args=[self.ajena.pk])
        self.assertEqual(self.client.get(privada).status_code, 404,
                         'el respaldo privado no se entrega fuera del alcance autorizado')
        self.assertEqual(self.client.get(reverse('organizacion:felicitacion_reclamo_detail',
                                                args=[self.ajena.pk])).status_code, 200,
                         'el Administrador conserva la consulta global de R7')
