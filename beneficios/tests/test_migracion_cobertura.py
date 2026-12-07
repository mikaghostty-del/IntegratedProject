"""Ensayo de migración: el despliegue aditivo de la cobertura conserva el historial.

Regresión reutilizable del esquema aditivo que la Evaluación 3 despliega por
etapas sobre datos ya existentes: cobertura y habilitaciones (``beneficios
0008``), vínculo de cada inscripción nueva con su cobertura (``beneficios
0009``), autor del alta y cierre por cobertura (``beneficios 0010``) y adjunto
privado de la constancia (``actividades 0011``).

Se puebla el esquema anterior —``beneficios 0007`` y ``actividades 0010``— con
registros representativos: una festividad con su cupo, una inscripción directa,
otra bajo una asignación de cierre todavía abierta y una tercera ya entregada,
con su punto confirmado, su actividad derivada y su evidencia aprobada. Sobre
esos datos se ensaya la ida y la vuelta completas y también paso a paso: las
migraciones nuevas no infieren cobertura, autor, cierre ni adjuntos a partir del
historial, no cambian ninguna fila previa y, al revertirse, cada una retira solo
lo que agregó. El ensayo corre sobre la base SQLite en memoria del runner de
pruebas: nunca abre una base real ni una demo.
"""

from contextlib import contextmanager
from datetime import date

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

ACTIVIDADES_ANTERIOR = (
    'actividades',
    '0010_actividad_origen_actividad_actividad_origen_valido',
)
ANTERIOR = [
    ACTIVIDADES_ANTERIOR,
    ('beneficios', '0007_asignacioncierre_inscripcion_asignacion_cierre_and_more'),
]
NUEVO = [
    ('actividades', '0011_evidenciacomplementaria'),
    ('beneficios', '0010_cierre_cobertura'),
]

#: Tabla nueva de cada modelo del esquema aditivo, por etapa de despliegue.
MODELOS_NUEVOS = {
    'beneficios_coberturadelegacion': ('beneficios', 'CoberturaDelegacion'),
    'beneficios_habilitacioncargo': ('beneficios', 'HabilitacionCargo'),
    'beneficios_habilitacionfuncionario': ('beneficios', 'HabilitacionFuncionario'),
    'beneficios_cierrecobertura': ('beneficios', 'CierreCobertura'),
    'beneficios_cierrecoberturafuncionario': (
        'beneficios', 'CierreCoberturaFuncionario'),
    'actividades_evidenciacomplementaria': (
        'actividades', 'EvidenciaComplementaria'),
}
TABLAS_NUEVAS = tuple(MODELOS_NUEVOS)
TABLAS_DE_COBERTURA = (
    'beneficios_coberturadelegacion',
    'beneficios_habilitacioncargo',
    'beneficios_habilitacionfuncionario',
)
TABLAS_DEL_CIERRE = (
    'beneficios_cierrecobertura',
    'beneficios_cierrecoberturafuncionario',
)
TABLA_DE_EVIDENCIA_COMPLEMENTARIA = 'actividades_evidenciacomplementaria'

#: Columnas que 0009 y 0010 agregan a la inscripción; el resto no cambia.
COLUMNAS_NUEVAS = {'cobertura_id', 'autor_rol'}
TABLAS_HISTORICAS = (
    'beneficios_inscripcion',
    'beneficios_asignacioncierre',
    'beneficios_cupodelegacion',
    'actividades_actividad',
    'actividades_evidencia',
)

#: Cada etapa del despliegue suma solo su tabla o columna, nunca rellena datos.
ETAPAS = (
    # 0008: cobertura por delegación y sus tablas asociativas de habilitación.
    ('cobertura',
     [ACTIVIDADES_ANTERIOR, ('beneficios', '0008_cobertura_habilitaciones')],
     TABLAS_DE_COBERTURA, ()),
    # 0009: la inscripción nueva puede apuntar a la cobertura; la histórica, no.
    ('inscripcion',
     [ACTIVIDADES_ANTERIOR, ('beneficios', '0009_inscripcion_cobertura')],
     (), ('cobertura_id',)),
    # 0010: autor del alta y cierre por cobertura con una actividad por autor.
    ('cierre',
     [ACTIVIDADES_ANTERIOR, ('beneficios', '0010_cierre_cobertura')],
     TABLAS_DEL_CIERRE, ('autor_rol',)),
    # Actividades 0011: adjunto opcional de la constancia, ajeno a 0008-0010.
    ('evidencia', NUEVO, (TABLA_DE_EVIDENCIA_COMPLEMENTARIA,), ()),
)


class EnsayoDeMigracion(TransactionTestCase):
    """Ayudas reutilizables para ensayar una migración sobre datos poblados.

    Una subclase solo declara ``destino_anterior``, ``destino_nuevo`` y los
    modelos históricos que le interesan; :meth:`esquema` se encarga de dejar el
    grafo de migraciones como estaba aunque la prueba falle.
    """

    destino_anterior = ANTERIOR
    destino_nuevo = NUEVO
    modelos_historicos = (
        ('beneficios', 'Festividad'),
        ('beneficios', 'CupoDelegacion'),
        ('beneficios', 'Inscripcion'),
        ('beneficios', 'AsignacionCierre'),
        ('actividades', 'Actividad'),
        ('actividades', 'Evidencia'),
        ('organizacion', 'Delegacion'),
        ('organizacion', 'Cargo'),
        ('organizacion', 'Persona'),
        ('organizacion', 'OrganizacionComunitaria'),
        ('cuentas', 'Usuario'),
    )

    def setUp(self):
        super().setUp()
        self.asegurar_runner_aislado()
        self.hojas = self.ejecutor().loader.graph.leaf_nodes()

    def asegurar_runner_aislado(self):
        """El ensayo nunca debe tocar una base real: exige SQLite en memoria."""
        nombre = str(connection.settings_dict['NAME'])
        if (connection.vendor != 'sqlite' or not (
                nombre == ':memory:' or nombre.startswith('file:memorydb_'))):
            self.skipTest('El ensayo de reversión requiere SQLite en memoria.')

    def ejecutor(self):
        """Un ejecutor nuevo por paso, para leer el grafo aplicado en ese momento."""
        return MigrationExecutor(connection)

    def migrar(self, destino):
        """Migra al destino y devuelve el estado histórico de esa posición."""
        self.ejecutor().migrate(destino)
        return self.ejecutor().loader.project_state(destino).apps

    def con_resto_del_grafo(self, destino):
        """Suma las hojas de las demás apps: su estado es el que tiene el runner."""
        apps_en_destino = {etiqueta for etiqueta, _ in destino}
        return list(destino) + [
            hoja for hoja in self.hojas if hoja[0] not in apps_en_destino]

    @contextmanager
    def esquema(self, destino):
        """Migra al destino y, pase lo que pase, restaura el grafo inicial."""
        try:
            yield self.migrar(self.con_resto_del_grafo(destino))
        finally:
            self.migrar(self.hojas)

    def instantanea(self, apps):
        """Filas de los modelos históricos, leídas con los modelos de ese estado.

        La consulta se queda con las columnas que el modelo de ``apps`` conoce:
        al repetir la misma instantánea después de una migración aditiva se
        comparan los datos que ya existían, sin que las columnas nuevas cambien
        la forma de la tupla.
        """
        filas = {}
        for etiqueta, nombre in self.modelos_historicos:
            modelo = apps.get_model(etiqueta, nombre)
            campos = [campo.attname for campo in modelo._meta.concrete_fields]
            filas[f'{etiqueta}.{nombre}'] = [
                tuple(getattr(instancia, campo) for campo in campos)
                for instancia in modelo._base_manager.order_by('pk')
            ]
        return filas

    def tablas(self):
        with connection.cursor() as cursor:
            return set(connection.introspection.table_names(cursor))

    def columnas(self, tabla):
        with connection.cursor() as cursor:
            return {columna.name for columna in
                    connection.introspection.get_table_description(cursor, tabla)}

    def migracion_aplicada(self, destino):
        aplicadas = self.ejecutor().loader.applied_migrations
        return all(tuple(nodo) in aplicadas for nodo in destino)


class CoberturaConservaHistorialTests(EnsayoDeMigracion):
    def test_ida_y_vuelta_conserva_el_historial_y_retira_solo_lo_agregado(self):
        with self.esquema(self.destino_anterior) as apps:
            previos = self.poblar(apps)
            antes = self.instantanea(apps)
            columnas_antes = {
                tabla: self.columnas(tabla) for tabla in TABLAS_HISTORICAS}
            self.assertTrue(all(antes.values()),
                            'El escenario poblado no puede quedar vacío.')
            self.assertEqual(len(antes['beneficios.Inscripcion']), 3)
            self.assertEqual(len(antes['beneficios.AsignacionCierre']), 1)
            self.assertEqual(len(antes['actividades.Actividad']), 1)
            self.assertEqual(len(antes['actividades.Evidencia']), 1)

            # 0008, 0009, 0010 y actividades 0011 solo agregan tablas y columnas:
            # la cobertura, el autor, el cierre y el adjunto quedan vacíos porque
            # la migración no los infiere de la festividad, las cuentas ni las
            # confirmaciones históricas.
            apps_nuevo = self.migrar(self.con_resto_del_grafo(self.destino_nuevo))
            self.assertTrue(set(TABLAS_NUEVAS) <= self.tablas())
            self.assertTrue(self.migracion_aplicada(self.destino_nuevo))
            for tabla, (etiqueta, nombre) in MODELOS_NUEVOS.items():
                self.assertIn(tabla, self.tablas())
                self.assertEqual(
                    apps_nuevo.get_model(etiqueta, nombre).objects.count(), 0)
            self.assertEqual(antes, self.instantanea(apps))
            self.assertEqual(
                columnas_antes['beneficios_inscripcion'] | COLUMNAS_NUEVAS,
                self.columnas('beneficios_inscripcion'))
            for tabla in TABLAS_HISTORICAS[1:]:
                self.assertEqual(columnas_antes[tabla], self.columnas(tabla))
            Inscripcion = apps_nuevo.get_model('beneficios', 'Inscripcion')
            self.assertEqual(
                set(Inscripcion.objects.values_list('cobertura_id', flat=True)),
                {None})
            self.assertEqual(
                set(Inscripcion.objects.values_list('autor_rol', flat=True)), {''})

            # Al volver atrás desaparecen solo las tablas y columnas agregadas y
            # el historial sigue igual, incluida la asignación antigua aún abierta.
            apps_vuelta = self.migrar(self.con_resto_del_grafo(self.destino_anterior))
            self.assertFalse(set(TABLAS_NUEVAS) & self.tablas())
            self.assertFalse(self.migracion_aplicada(self.destino_nuevo))
            for tabla in TABLAS_HISTORICAS:
                self.assertEqual(columnas_antes[tabla], self.columnas(tabla))
            self.assertEqual(antes, self.instantanea(apps_vuelta))

            # Los mismos registros, con sus mismas referencias, no copias nuevas.
            Inscripcion = apps_vuelta.get_model('beneficios', 'Inscripcion')
            self.assertEqual(
                set(Inscripcion.objects.values_list('pk', flat=True)),
                set(previos['inscripciones']))
            asignada = Inscripcion.objects.get(pk=previos['asignada'])
            self.assertEqual(asignada.asignacion_cierre_id, previos['asignacion'])
            self.assertIsNone(asignada.actividad_derivada_id)
            self.assertIsNone(
                Inscripcion.objects.get(pk=previos['directa']).asignacion_cierre_id)
            confirmada = Inscripcion.objects.get(pk=previos['confirmada'])
            self.assertEqual(confirmada.estado, 'entregada')
            self.assertEqual(confirmada.entregado_por_id, previos['funcionario'])
            self.assertEqual(confirmada.actividad_derivada_id, previos['actividad'])
            self.assertEqual(confirmada.punto_confirmado_por_id, previos['delegado'])
            self.assertIsNotNone(confirmada.punto_confirmado_en)
            CupoDelegacion = apps_vuelta.get_model('beneficios', 'CupoDelegacion')
            cupo = CupoDelegacion.objects.get(pk=previos['cupo'])
            self.assertEqual((cupo.festividad_id, cupo.delegacion_id, cupo.limite),
                             (previos['festividad'], previos['delegacion'], 5))
            # La migración tampoco cierra la asignación histórica ni inventa la
            # actividad de su cierre: el cierre manual sigue siendo del Delegado.
            AsignacionCierre = apps_vuelta.get_model(
                'beneficios', 'AsignacionCierre')
            asignacion = AsignacionCierre.objects.get(pk=previos['asignacion'])
            self.assertEqual(
                (asignacion.cerrada_en, asignacion.cerrada_por_id,
                 asignacion.actividad_id),
                (None, None, None))
            # El punto confirmado y su evidencia histórica siguen siendo la
            # constancia de la actividad derivada, aprobada por el Delegado.
            Actividad = apps_vuelta.get_model('actividades', 'Actividad')
            actividad = Actividad.objects.get(pk=previos['actividad'])
            self.assertEqual((actividad.origen, actividad.codigo),
                             ('beneficio', 'HIST-ACT-0001'))
            Evidencia = apps_vuelta.get_model('actividades', 'Evidencia')
            evidencia = Evidencia.objects.get(pk=previos['evidencia'])
            self.assertEqual(
                (evidencia.actividad_id, evidencia.estado,
                 evidencia.validador_id, evidencia.archivo.name),
                (previos['actividad'], 'aprobada', previos['delegado'],
                 'evidencias/historica.jpg'))

    def test_el_despliegue_por_etapas_conserva_el_historial(self):
        """Cada migración del despliegue se puede aplicar y revertir por separado."""
        with self.esquema(self.destino_anterior) as apps:
            self.poblar(apps)
            antes = self.instantanea(apps)
            destinos = [self.destino_anterior] + [etapa[1] for etapa in ETAPAS]

            for nombre, destino, tablas, columnas in ETAPAS:
                with self.subTest(etapa=nombre, sentido='avance'):
                    self.migrar(self.con_resto_del_grafo(destino))
                    self.assertTrue(self.migracion_aplicada(destino))
                    self.assertTrue(set(tablas) <= self.tablas())
                    for columna in columnas:
                        self.assertIn(
                            columna, self.columnas('beneficios_inscripcion'))
                    self.assertEqual(antes, self.instantanea(apps))

            # La reversión sigue el orden inverso y cada paso retira solo lo suyo.
            for indice in range(len(ETAPAS) - 1, -1, -1):
                nombre, _, tablas, columnas = ETAPAS[indice]
                with self.subTest(etapa=nombre, sentido='reversión'):
                    self.migrar(self.con_resto_del_grafo(destinos[indice]))
                    self.assertFalse(self.migracion_aplicada(ETAPAS[indice][1]))
                    self.assertFalse(set(tablas) & self.tablas())
                    for columna in columnas:
                        self.assertNotIn(
                            columna, self.columnas('beneficios_inscripcion'))
                    self.assertEqual(antes, self.instantanea(apps))

    def poblar(self, apps):
        """Registros representativos que ya existían antes de la migración."""
        Delegacion = apps.get_model('organizacion', 'Delegacion')
        Cargo = apps.get_model('organizacion', 'Cargo')
        Persona = apps.get_model('organizacion', 'Persona')
        Organizacion = apps.get_model('organizacion', 'OrganizacionComunitaria')
        Usuario = apps.get_model('cuentas', 'Usuario')
        Actividad = apps.get_model('actividades', 'Actividad')
        Evidencia = apps.get_model('actividades', 'Evidencia')
        Festividad = apps.get_model('beneficios', 'Festividad')
        CupoDelegacion = apps.get_model('beneficios', 'CupoDelegacion')
        RangoEdad = apps.get_model('beneficios', 'RangoEdad')
        TramoRSH = apps.get_model('beneficios', 'TramoRSH')
        Inscripcion = apps.get_model('beneficios', 'Inscripcion')
        AsignacionCierre = apps.get_model('beneficios', 'AsignacionCierre')
        Item = apps.get_model('indicadores', 'Item')

        delegacion = Delegacion.objects.create(nombre='Delegación Histórica')
        Delegacion.objects.create(nombre='Delegación Retirada', activa=False)
        cargo = Cargo.objects.create(nombre='Cargo Histórico')
        delegado = Usuario.objects.create(
            email='delegado.historico@example.com', password='historica',
            first_name='Delia', last_name='Histórica', rol='Delegado',
            delegacion=delegacion)
        funcionario = Usuario.objects.create(
            email='funcionario.historico@example.com', password='historica',
            first_name='Fermín', last_name='Histórico', rol='Funcionario',
            delegacion=delegacion, cargo=cargo)
        agrupacion = Organizacion.objects.create(
            nombre='JJ.VV. Histórica', clave_nombre='clave-historica',
            delegacion=delegacion)
        festividad = Festividad.objects.create(
            nombre='Navidad', anio=2025, fecha_evento=date(2025, 12, 24),
            apertura_inscripcion=date(2025, 11, 1),
            cierre_inscripcion=date(2025, 12, 15), cupo=10)
        cupo = CupoDelegacion.objects.create(
            festividad=festividad, delegacion=delegacion, limite=5)
        rango = RangoEdad.objects.create(nombre='6-8', valor=6)
        tramo = TramoRSH.objects.create(nombre='40%', valor=40)
        item = Item.objects.create(
            nombre='Ítem histórico', cargo=cargo, delegacion=delegacion)
        asignacion = AsignacionCierre.objects.create(
            festividad=festividad, delegacion=delegacion, cargo=cargo,
            funcionario=funcionario, item=item, creada_por=delegado)
        persona_directa = Persona.objects.create(
            rut='11111111-1', nombre='Menor Directo')
        persona_asignada = Persona.objects.create(
            rut='22222222-2', nombre='Menor Asignado')
        persona_confirmada = Persona.objects.create(
            rut='33333333-3', nombre='Menor Confirmado')
        # Historial del punto ya confirmado antes del cierre por cobertura: la
        # actividad derivada, su evidencia aprobada y quién la confirmó.
        actividad = Actividad.objects.create(
            funcionario=funcionario, item=item, fecha=date(2025, 12, 20),
            descripcion='Constancia del punto confirmado en el cierre histórico.',
            origen='beneficio', codigo='HIST-ACT-0001')
        evidencia = Evidencia.objects.create(
            actividad=actividad, archivo='evidencias/historica.jpg',
            estado='aprobada', observacion='Revisada por la Delegación.',
            validador=delegado, validada_en=timezone.now())

        def inscribir(persona, codigo, **extra):
            return Inscripcion.objects.create(
                festividad=festividad, delegacion=delegacion, persona=persona,
                rango_edad=rango, genero='masculino', folio_rsh='RSH-HIST',
                tramo_rsh=tramo, agrupacion=agrupacion, telefono='912345678',
                correo='quien.registra@example.com', codigo=codigo,
                creado_por=delegado, funcionario_asignado=funcionario,
                asignado_por=delegado, **extra)

        directa = inscribir(persona_directa, 'HIST-0001')
        asignada = inscribir(
            persona_asignada, 'HIST-0002', asignacion_cierre=asignacion)
        confirmada = inscribir(
            persona_confirmada, 'HIST-0003', asignacion_cierre=asignacion,
            estado='entregada', entregado_en=timezone.now(),
            entregado_por=funcionario, actividad_derivada=actividad,
            punto_confirmado_por=delegado, punto_confirmado_en=timezone.now())

        return {
            'delegacion': delegacion.pk,
            'festividad': festividad.pk,
            'cupo': cupo.pk,
            'asignacion': asignacion.pk,
            'directa': directa.pk,
            'asignada': asignada.pk,
            'confirmada': confirmada.pk,
            'actividad': actividad.pk,
            'evidencia': evidencia.pk,
            'delegado': delegado.pk,
            'funcionario': funcionario.pk,
            'inscripciones': (directa.pk, asignada.pk, confirmada.pk),
        }
