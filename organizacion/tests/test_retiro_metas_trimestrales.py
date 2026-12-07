"""S3: retiro de las pantallas y de los valores de metas trimestrales.

La configuración trimestral de metas de felicitaciones y reclamos se retira del
sistema: sus dos rutas dejan de existir (404, sin redirecciones heredadas), el
modelo desaparece del estado actual y la migración ``organizacion.0013`` elimina
solo esa tabla. Los registros de felicitaciones y reclamos, sus respaldos, los
permisos de lectura y escritura, la regla de puntaje (+10/−30) y las alertas de
reclamos se conservan intactos.
"""
from datetime import date
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image

from django.apps import apps as apps_actuales
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import NoReverseMatch, reverse

from actividades.tests.base import crear_usuario
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion, FelicitacionReclamo

LISTA = 'organizacion:felicitacion_reclamo_list'
RUTAS_RETIRADAS = ('organizacion:meta_felicitacion_reclamo_list',
                   'organizacion:meta_felicitacion_reclamo_create')
RUTAS_RETIRADAS_HTTP = ('/organizacion/felicitaciones-reclamos/metas/',
                        '/organizacion/felicitaciones-reclamos/metas/nueva/')
HOJA_MERGE = ('organizacion', '0012_merge_persona_felicitaciones')
HOJA_RETIRO = ('organizacion', '0013_retiro_metas_trimestrales')
CLAVE = 'Clave!Prueba873'


def migrar(destino):
    MigrationExecutor(connection).migrate(destino)
    return MigrationExecutor(connection).loader.project_state(destino).apps


def hojas_de_cuentas():
    return [nodo for nodo in MigrationExecutor(connection).loader.graph.leaf_nodes()
            if nodo[0] == 'cuentas']


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PantallasDeMetasRetiradasTests(TestCase):
    """Las dos pantallas trimestrales ya no existen y el listado conserva sus registros."""

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.delegado = crear_usuario('delegado@x.cl', Rol.DELEGADO, self.norte)
        self.funcionario = crear_usuario('funcionario@x.cl', Rol.FUNCIONARIO, self.norte, self.cargo)
        self.administrador = crear_usuario('admin@x.cl', Rol.ADMINISTRADOR)
        self.registro = FelicitacionReclamo.objects.create(
            tipo='felicitacion', fecha=date(2026, 10, 1), asunto='Registro conservado',
            descripcion='Detalle', procedencia='Vecino', funcionario=self.funcionario,
            delegacion=self.norte, creado_por=self.delegado)

    def foto(self):
        return (list(FelicitacionReclamo.objects.order_by('pk').values()),
                Group.objects.get(name='Perfil: Delegado').permissions.count())

    def test_rutas_de_metas_trimestrales_ya_no_existen(self):
        for nombre in RUTAS_RETIRADAS:
            with self.subTest(nombre=nombre):
                with self.assertRaises(NoReverseMatch):
                    reverse(nombre)
        antes = self.foto()
        for actor in (self.delegado, self.funcionario, self.administrador):
            self.client.force_login(actor)
            for ruta in RUTAS_RETIRADAS_HTTP:
                with self.subTest(actor=actor.email, ruta=ruta):
                    self.assertEqual(self.client.get(ruta).status_code, 404)
                    respuesta = self.client.post(ruta, {'funcionario': self.funcionario.pk,
                                                        'anio': '2026', 'trimestre': '4',
                                                        'meta_felicitaciones': '3',
                                                        'maximo_reclamos': '0'})
                    self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.foto(), antes, 'las rutas retiradas no escriben nada')

    def test_el_listado_conserva_sus_registros_y_ya_no_ofrece_las_metas(self):
        self.client.force_login(self.delegado)
        listado = self.client.get(reverse(LISTA))
        self.assertEqual(listado.status_code, 200)
        self.assertContains(listado, 'Registro conservado')
        self.assertNotContains(listado, 'felicitaciones-reclamos/metas/')
        self.assertNotContains(listado, 'Metas de referencia')
        detalle = self.client.get(reverse('organizacion:felicitacion_reclamo_detail',
                                          args=[self.registro.pk]))
        self.assertEqual(detalle.status_code, 200)
        self.assertContains(detalle, 'Registro conservado')

    def test_el_modelo_de_metas_trimestrales_fue_retirado(self):
        with self.assertRaises(LookupError):
            apps_actuales.get_model('organizacion', 'MetaFelicitacionReclamo')

    def test_las_capacidades_de_felicitaciones_y_reclamos_se_conservan(self):
        """El retiro no toca el ajuste +10/−30 ni las alertas: sus permisos siguen vigentes."""
        for rol in ('Administrador', 'Coordinador', 'Funcionario'):
            grupo = Group.objects.get(name='Perfil: ' + rol)
            self.assertTrue(grupo.permissions.filter(codename='perfil_felicitaciones_lectura').exists())
            self.assertFalse(grupo.permissions.filter(codename='perfil_felicitaciones_creacion').exists())
        delegado = Group.objects.get(name='Perfil: Delegado')
        self.assertEqual(
            set(delegado.permissions.filter(codename__startswith='perfil_felicitaciones_')
                .values_list('codename', flat=True)),
            {'perfil_felicitaciones_lectura', 'perfil_felicitaciones_creacion'})


class MigracionRetiroMetasTests(TransactionTestCase):
    """S3: la migración elimina la configuración trimestral y conserva los registros."""

    def test_conserva_registros_y_respaldos_y_retira_solo_la_configuracion(self):
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            self.comprobar_retiro()

    def comprobar_retiro(self):
        imagen = BytesIO()
        Image.new('RGB', (2, 2), '#336699').save(imagen, format='PNG')
        contenido = imagen.getvalue()
        archivo = default_storage.save('felicitaciones/respaldo.png', ContentFile(contenido))
        hojas = MigrationExecutor(connection).loader.graph.leaf_nodes()
        destino_anterior = [HOJA_MERGE] + hojas_de_cuentas()
        try:
            apps = migrar(destino_anterior)
            Delegacion_ = apps.get_model('organizacion', 'Delegacion')
            Registro_ = apps.get_model('organizacion', 'FelicitacionReclamo')
            Meta_ = apps.get_model('organizacion', 'MetaFelicitacionReclamo')
            norte = Delegacion_.objects.create(nombre='Norte')
            cargo = apps.get_model('organizacion', 'Cargo').objects.create(nombre='Gestor')
            delegado = Usuario.objects.create_user(
                email='delegado@ejemplo.cl', password=CLAVE, first_name='Ana', last_name='Prueba',
                rol=Rol.DELEGADO, delegacion_id=norte.pk)
            funcionario = Usuario.objects.create_user(
                email='funcionario@ejemplo.cl', password=CLAVE, first_name='Rosa', last_name='Prueba',
                rol=Rol.FUNCIONARIO, delegacion_id=norte.pk, cargo_id=cargo.pk)
            felicitacion = Registro_.objects.create(
                tipo='felicitacion', fecha=date(2026, 10, 1), asunto='Conservada',
                descripcion='Detalle', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk, funcionario_id=funcionario.pk,
                respaldo=archivo)
            Registro_.objects.create(
                tipo='reclamo', fecha=date(2026, 10, 2), asunto='Reclamo conservado',
                descripcion='Detalle', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk, funcionario_id=funcionario.pk)
            Registro_.objects.create(
                tipo='felicitacion', fecha=date(2025, 5, 5), asunto='Histórico sin funcionario',
                descripcion='Detalle', procedencia='Vecino', delegacion_id=norte.pk,
                creado_por_id=delegado.pk)
            # Configuración heredada que la migración debe retirar (solo ella).
            Meta_.objects.create(funcionario_id=funcionario.pk, anio=2026, trimestre=4,
                                 meta_felicitaciones=3, maximo_reclamos=0,
                                 actualizado_por_id=delegado.pk)
            registros_previos = list(Registro_.objects.order_by('pk').values())

            migrar(hojas)

            self.assertEqual(list(FelicitacionReclamo.objects.order_by('pk').values()), registros_previos)
            with FelicitacionReclamo.objects.get(pk=felicitacion.pk).respaldo.open('rb') as respaldo:
                self.assertEqual(respaldo.read(), contenido)
            self.assertIn('organizacion_felicitacionreclamo', connection.introspection.table_names())
            self.assertNotIn('organizacion_metafelicitacionreclamo',
                             connection.introspection.table_names(),
                             'la migración elimina la tabla de metas trimestrales')
            with self.assertRaises(LookupError):
                apps_actuales.get_model('organizacion', 'MetaFelicitacionReclamo')
        finally:
            migrar(hojas)

    def test_el_punto_de_control_del_merge_sigue_siendo_aplicable(self):
        """Una base detenida en el merge aplica el retiro sin perder personas ni registros."""
        hojas = MigrationExecutor(connection).loader.graph.leaf_nodes()
        try:
            self.assertIn(HOJA_RETIRO, hojas)
            plan = MigrationExecutor(connection).loader.graph.forwards_plan(HOJA_RETIRO)
            self.assertLess(plan.index(HOJA_MERGE), plan.index(HOJA_RETIRO))
            apps = migrar([HOJA_MERGE] + hojas_de_cuentas())
            self.assertEqual(apps.get_model('organizacion', 'FelicitacionReclamo').objects.count(), 0)
            migrar(hojas)
            self.assertEqual(FelicitacionReclamo.objects.count(), 0)
        finally:
            migrar(hojas)
