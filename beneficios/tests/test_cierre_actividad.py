"""Cierre por asignación: una actividad pendiente, revisión normal y decisión del Delegado (S2-S4).

El Delegado cierra la asignación y el sistema crea **exactamente una** actividad
del Funcionario asignado, con evidencia pendiente y el resumen real de las
inscripciones cargadas bajo esa asignación (S2, S3). El cierre es atómico e
idempotente: un segundo cierre no crea otra actividad. La actividad entra a la
bandeja de revisión del Delegado y se aprueba con el flujo normal de actividades.

La actividad no tiene contacto ni teléfono del menor y no los inventa: esa
excepción solo alcanza a la constancia de un cierre ya registrado. El punto se
decide explícitamente en la revisión y, con la meta personal del asignado, aporta
**una** unidad a su avance; sin meta propia no aporta, y la plantilla del cargo no
la reemplaza (T1, L2).

El cierre tampoco altera lo ya contabilizado: los vínculos históricos
``Inscripcion.actividad_derivada`` y el aporte del punto por inscripción se leen
igual que antes.

Concurrencia: la suite usa la base de pruebas en memoria de SQLite y no levanta
procesos paralelos, así que aquí se comprueba el contrato serializado (bloqueo de
la festividad y de la asignación, instancia vieja rechazada); la prueba con dos
procesos reales queda fuera de esta suite y se informa como limitación.

Precondición de revisión (T4-A): el cierre exige un período de evaluación abierto
que contenga su fecha. Sin él se rechaza antes de crear la actividad, la
evidencia, la auditoría o el archivo, y la asignación queda abierta.

Atomicidad entre base y almacenamiento (T4-B): la constancia se escribe antes de
la fila; si la base revierte el cierre —incluida la auditoría posterior— el
servicio borra exactamente el archivo que ese intento creó, sin tocar los que ya
existían ni reemplazar el error original.
"""

import shutil
import tempfile
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from actividades.models import Actividad, CupoDiario, Evidencia, Validacion
from actividades.selectores_revision import bandeja_revision
from beneficios import cierres
from beneficios.models import AsignacionCierre, Inscripcion
from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, Item, MetaItem, Periodo
from organizacion.models import RegistroAuditoria

from .base import HOY, BaseBeneficios, crear_usuario

URL_CIERRES = reverse('beneficios:cierre_listado')
MOMENTO_ENTREGA = datetime(2026, 11, 20, 12, 0, tzinfo=dt_timezone.utc)


def url_cerrar(asignacion):
    return reverse('beneficios:cierre_cerrar', args=[asignacion.pk])


class BaseCierreActividad(BaseBeneficios):
    """Una festividad con su ítem, su meta y las inscripciones del cierre."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        carpeta = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=carpeta))

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre demo', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)
        cls.meta = MetaItem.objects.create(
            item=cls.item, periodo=cls.periodo, peso=100, objetivo=10)
        # La meta personal del asignado es la que habilita el aporte: la plantilla
        # del cargo describe la pauta compartida y no puntúa por sí sola.
        cls.meta_personal = AsignacionMetaFuncionario.objects.create(
            funcionario=cls.funcionario, item=cls.item, periodo=cls.periodo,
            objetivo=10, peso=100)
        cls.companero = crear_usuario(
            'companero.cierre@example.com', Rol.FUNCIONARIO, cls.delegacion,
            cls.cargo)

    def crear_cierre(self, **cambios):
        datos = dict(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        datos.update(cambios)
        return AsignacionCierre.objects.create(**datos)

    def carpeta_aislada(self):
        """MEDIA_ROOT propio de la prueba, para ver exactamente qué archivos quedan."""
        carpeta = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=str(carpeta)))
        return carpeta

    def registrar(self, asignacion, rut, nombre, **cambios):
        """Inscripción cargada por el asignado bajo su propia asignación."""
        return Inscripcion.objects.create(**self.datos_inscripcion(
            persona=self.crear_persona(rut, nombre),
            asignacion_cierre=asignacion, creado_por=asignacion.funcionario,
            **cambios))

    def cerrar(self, asignacion, actor=None):
        return cierres.cerrar(asignacion, actor=actor or self.delegado)

    def crear_historico(self):
        """Punto por inscripción ya confirmado con el flujo anterior (historial)."""
        inscripcion = self.crear_inscripcion(
            persona=self.crear_persona('33333333-3', 'Menor Histórico'),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=MOMENTO_ENTREGA, entregado_por=self.delegado,
            funcionario_asignado=self.funcionario)
        actividad = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item,
            fecha=date(2026, 11, 20),
            descripcion=f'Beneficio entregado: inscripción {inscripcion.codigo}',
            contacto=f'Inscripción {inscripcion.codigo}', telefono='000000000',
            origen=Actividad.Origen.BENEFICIO, tipo_confirmado='ejecucion',
            beneficiario_confirmado='otro', puntuar=True)
        Evidencia.objects.create(
            actividad=actividad,
            archivo=ContentFile(cierres.constancia_png(), name='historica.png'),
            estado=Evidencia.Estado.APROBADA, validador=self.delegado,
            validada_en=timezone.now())
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            actividad_derivada=actividad, punto_confirmado_por=self.delegado,
            punto_confirmado_en=timezone.now())
        return Inscripcion.objects.get(pk=inscripcion.pk), actividad


class CierreCreaUnaActividadTests(BaseCierreActividad):
    """S2 y S3: el cierre del Delegado deja una actividad pendiente y su constancia."""

    def test_el_cierre_crea_una_actividad_pendiente_del_asignado(self):
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        self.registrar(asignacion, '11111111-1', 'Menor Dos')
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_cerrar(asignacion), follow=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'pendiente de revisión')
        self.assertEqual(Actividad.objects.count(), 1)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(actividad.item, self.item)
        self.assertEqual(actividad.fecha, HOY)
        self.assertEqual(actividad.origen, Actividad.Origen.BENEFICIO)
        self.assertFalse(actividad.ingresa_agenda)
        self.assertIsNone(actividad.puntuar)
        # Sin contacto ni teléfono inventados: la exención la da el cierre, no el origen.
        self.assertEqual(actividad.contacto, '')
        self.assertEqual(actividad.telefono, '')
        evidencia = Evidencia.objects.get()
        self.assertEqual(evidencia.actividad, actividad)
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertIsNone(evidencia.validador_id)
        self.assertIn('Inscripciones registradas: 2', evidencia.observacion)
        guardada = AsignacionCierre.objects.get(pk=asignacion.pk)
        self.assertEqual(guardada.actividad, actividad)
        self.assertEqual(guardada.cerrada_por, self.delegado)
        self.assertIsNotNone(guardada.cerrada_en)
        self.assertFalse(guardada.esta_abierta())
        registro = RegistroAuditoria.objects.get(
            modelo='asignacioncierre', objeto_id=asignacion.pk)
        self.assertEqual(registro.actor, self.delegado)
        self.assertEqual(registro.detalle['actividad'], actividad.codigo)
        self.assertEqual(registro.detalle['inscripciones'], 2)

    def test_la_actividad_y_la_constancia_no_llevan_datos_del_menor(self):
        asignacion = self.crear_cierre()
        inscribed = self.registrar(asignacion, '12345678-5', 'Menor Uno')
        actividad = self.cerrar(asignacion)
        evidencia = Evidencia.objects.get()

        for texto in (inscribed.persona.nombre, inscribed.persona.rut,
                      inscribed.folio_rsh, inscribed.telefono, inscribed.correo):
            with self.subTest(texto=texto):
                self.assertNotIn(texto, actividad.descripcion)
                self.assertNotIn(texto, evidencia.observacion)
        self.assertIn(str(self.festividad), actividad.descripcion)

    def test_solo_cuenta_las_inscripciones_de_la_asignacion(self):
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        # Alta directa del Delegado: no pertenece a la asignación y no se cuenta.
        self.crear_inscripcion(persona=self.crear_persona('11111111-1', 'Menor Directo'))

        self.cerrar(asignacion)

        self.assertIn('Inscripciones registradas: 1',
                      Evidencia.objects.get().observacion)

    def test_el_cierre_sin_inscripciones_registra_cero(self):
        asignacion = self.crear_cierre()

        self.cerrar(asignacion)

        self.assertIn('Inscripciones registradas: 0',
                      Evidencia.objects.get().observacion)
        self.assertEqual(Actividad.objects.count(), 1)


class RevisionNormalTests(BaseCierreActividad):
    """S3 y L3: el cierre usa la revisión de actividades y no un circuito paralelo."""

    def cerrar_con_evidencia(self):
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        return asignacion, self.cerrar(asignacion)

    def test_la_actividad_del_cierre_entra_a_la_bandeja_del_delegado(self):
        _, actividad = self.cerrar_con_evidencia()

        fila = bandeja_revision(self.delegado).get(pk=actividad.pk)

        self.assertEqual(fila.estado_revision, 'evidencia')

    def test_el_delegado_aprueba_la_evidencia_por_el_flujo_normal(self):
        _, actividad = self.cerrar_con_evidencia()
        evidencia = Evidencia.objects.get()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('actividades:validar', args=[evidencia.pk]),
            {'accion': 'aprobar'})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            Evidencia.objects.get(pk=evidencia.pk).estado,
            Evidencia.Estado.APROBADA)
        self.assertEqual(Validacion.objects.get().verificador, self.delegado)
        self.assertEqual(
            bandeja_revision(self.delegado).get(pk=actividad.pk).estado_revision,
            'puntaje')

    def test_la_revision_acredita_una_unidad_con_la_meta_personal_y_la_decision(self):
        _, actividad = self.cerrar_con_evidencia()
        Evidencia.objects.get().aprobar(self.delegado)
        actividad.refresh_from_db()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('actividades:revisar_puntaje', args=[actividad.pk]),
            {'revision': actividad.revision_puntaje, 'tipo': 'ejecucion',
             'beneficiario': 'otro', 'puntuar': 'si'})

        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertTrue(actividad.puntuar)
        self.assertTrue(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 1)

    def test_la_pantalla_de_revision_ofrece_la_decision_del_cierre(self):
        _, actividad = self.cerrar_con_evidencia()
        Evidencia.objects.get().aprobar(self.delegado)
        self.client.force_login(self.delegado)

        respuesta = self.client.get(
            reverse('actividades:revisar_puntaje', args=[actividad.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Guardar decisión')
        self.assertContains(respuesta, 'Puntúa')
        self.assertContains(respuesta, 'No puntúa')
        # La mesa de revisión ofrece la misma decisión y no la deshabilita por la
        # falta de contacto: la exención la da el vínculo con el cierre.
        cola = self.client.get(
            reverse('actividades:cola_validacion'), {'actividad': actividad.pk})
        self.assertContains(cola, 'Decisión de puntaje')
        self.assertContains(cola, 'Guardar decisión')

    def test_la_decision_de_no_puntuar_se_registra_sin_crear_puntaje(self):
        _, actividad = self.cerrar_con_evidencia()
        Evidencia.objects.get().aprobar(self.delegado)
        actividad.refresh_from_db()

        actividad.revisar_puntaje(
            self.delegado, revision=actividad.revision_puntaje,
            tipo='ejecucion', beneficiario='otro', puntuar=False)

        actividad.refresh_from_db()
        self.assertFalse(actividad.puntuar)
        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 0)


class IdempotenciaYPermisosTests(BaseCierreActividad):
    """S2: un cierre por asignación, solo el Delegado de la delegación."""

    def test_el_cierre_duplicado_no_crea_otra_actividad(self):
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        primera = self.cerrar(asignacion)
        guardada = AsignacionCierre.objects.get(pk=asignacion.pk)

        with self.assertRaisesMessage(
                ValidationError, cierres.CIERRE_YA_REGISTRADO):
            self.cerrar(guardada)

        self.assertEqual(Actividad.objects.count(), 1)
        self.assertEqual(Evidencia.objects.count(), 1)
        self.assertEqual(
            AsignacionCierre.objects.get(pk=asignacion.pk).actividad_id,
            primera.pk)
        self.assertEqual(
            AsignacionCierre.objects.get(pk=asignacion.pk).cerrada_en,
            guardada.cerrada_en)

    def test_el_post_repetido_informa_y_no_duplica(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.delegado)
        self.client.post(url_cerrar(asignacion))

        respuesta = self.client.post(url_cerrar(asignacion), follow=True)

        self.assertContains(respuesta, 'ya fue registrado')
        self.assertEqual(Actividad.objects.count(), 1)

    def test_una_instancia_vieja_no_registra_un_segundo_cierre(self):
        asignacion = self.crear_cierre()
        vieja = AsignacionCierre.objects.get(pk=asignacion.pk)
        self.cerrar(asignacion)

        with self.assertRaisesMessage(
                ValidationError, cierres.CIERRE_YA_REGISTRADO):
            self.cerrar(vieja)

        self.assertEqual(Actividad.objects.count(), 1)

    def test_solo_el_delegado_de_la_delegacion_cierra(self):
        asignacion = self.crear_cierre()

        for actor in (self.funcionario, self.coordinador, self.administrador,
                      self.delegado_b):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.post(url_cerrar(asignacion))
                self.assertEqual(respuesta.status_code, 403)

        self.assertFalse(Actividad.objects.exists())
        self.assertIsNone(
            AsignacionCierre.objects.get(pk=asignacion.pk).actividad_id)

    def test_una_asignacion_inexistente_es_404(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('beneficios:cierre_cerrar', args=[999999]))

        self.assertEqual(respuesta.status_code, 404)


class PuntajeYHistorialPreservadoTests(BaseCierreActividad):
    """PRESERVE: el cierre no toca el puntaje histórico ni el cupo diario."""

    def test_el_cierre_no_altera_el_puntaje_ya_confirmado(self):
        inscripcion, historica = self.crear_historico()
        antes = Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count()
        self.assertEqual(antes, 1)

        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        self.cerrar(asignacion)

        self.assertEqual(Actividad.objects.count(), 2)
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), antes)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.actividad_derivada_id, historica.pk)
        self.assertEqual(guardada.punto_confirmado_por_id, self.delegado.pk)
        self.assertTrue(Actividad.objects.get(pk=historica.pk).puntuar)

    def test_el_cierre_no_crea_ni_consume_cupo_diario(self):
        CupoDiario.objects.create(
            funcionario=self.funcionario, dia=HOY, usados=7)
        asignacion = self.crear_cierre()

        self.cerrar(asignacion)

        self.assertEqual(
            list(CupoDiario.objects.values_list(
                'funcionario_id', 'dia', 'usados')),
            [(self.funcionario.pk, HOY, 7)])

class PeriodoDeEvaluacionTests(BaseCierreActividad):
    """T4-A: sin período de evaluación abierto el cierre se rechaza antes de escribir."""

    def test_el_cierre_sin_periodo_abierto_se_rechaza_sin_efectos(self):
        carpeta = self.carpeta_aislada()
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        auditorias = RegistroAuditoria.objects.count()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_cerrar(asignacion), follow=True)

        self.assertContains(
            respuesta, 'La fecha debe caer dentro de un período abierto.')
        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(Evidencia.objects.exists())
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
        guardada = AsignacionCierre.objects.get(pk=asignacion.pk)
        self.assertTrue(guardada.esta_abierta())
        self.assertIsNone(guardada.actividad_id)
        self.assertIsNone(guardada.cerrada_en)
        self.assertEqual(list(carpeta.rglob('*')), [])

        # Con el período abierto la misma asignación se cierra y su evidencia se
        # aprueba por el flujo normal: la guarda garantiza que la revisión exista.
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=True)
        cierre = self.client.post(url_cerrar(asignacion))
        evidencia = Evidencia.objects.get()
        aprobacion = self.client.post(
            reverse('actividades:validar', args=[evidencia.pk]),
            {'accion': 'aprobar'})

        self.assertEqual(cierre.status_code, 302)
        self.assertEqual(aprobacion.status_code, 302)
        self.assertEqual(
            Evidencia.objects.get(pk=evidencia.pk).estado,
            Evidencia.Estado.APROBADA)


class CompensacionDelArchivoTests(BaseCierreActividad):
    """T4-B: si la base revierte el cierre, se borra solo el archivo de este intento."""

    def test_si_falla_la_auditoria_no_queda_actividad_ni_archivo(self):
        carpeta = self.carpeta_aislada()
        evidencias = carpeta / 'evidencias'
        evidencias.mkdir(parents=True)
        previa = evidencias / 'previa.png'
        previa.write_bytes(b'constancia anterior')
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        auditorias = RegistroAuditoria.objects.count()

        with patch('beneficios.cierres.registrar_auditoria',
                   side_effect=RuntimeError('auditoría caída')):
            with self.assertRaisesMessage(RuntimeError, 'auditoría caída'):
                self.cerrar(asignacion)

        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(Evidencia.objects.exists())
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
        guardada = AsignacionCierre.objects.get(pk=asignacion.pk)
        self.assertTrue(guardada.esta_abierta())
        self.assertIsNone(guardada.actividad_id)
        # El archivo previo no se toca y el de este intento no queda huérfano.
        self.assertTrue(previa.exists())
        self.assertEqual(
            {ruta.name for ruta in evidencias.iterdir()}, {'previa.png'})

        # El reintento escribe de nuevo: la compensación no deja el almacenamiento
        # en un estado que impida volver a cerrar.
        actividad = self.cerrar(AsignacionCierre.objects.get(pk=asignacion.pk))

        evidencia = Evidencia.objects.get()
        self.assertEqual(evidencia.actividad_id, actividad.pk)
        self.assertEqual(
            {ruta.name for ruta in evidencias.iterdir()},
            {'previa.png', Path(evidencia.archivo.name).name})


class PantallaDeCierresTests(BaseCierreActividad):
    """S3: la pantalla de cierre muestra el estado real, sin datos del menor."""

    def test_la_pantalla_muestra_el_estado_y_la_actividad(self):
        asignacion = self.crear_cierre()
        self.registrar(asignacion, '12345678-5', 'Menor Uno')
        actividad = self.cerrar(asignacion)
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_CIERRES).content.decode()

        self.assertIn(self.funcionario.get_full_name(), contenido)
        self.assertIn('Cerrada', contenido)
        self.assertIn(actividad.codigo, contenido)
        self.assertIn('1 registradas', contenido)
        self.assertNotIn('Menor Uno', contenido)

    def test_el_funcionario_ve_solo_su_asignacion(self):
        propia = self.crear_cierre()
        self.crear_cierre(funcionario=self.companero)
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_CIERRES)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            [asignacion.pk for asignacion in respuesta.context['asignaciones']],
            [propia.pk])
