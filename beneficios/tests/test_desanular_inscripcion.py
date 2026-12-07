"""Volver al estado anterior de una inscripción anulada (S2, S5, L2).

El Delegado de la delegación puede quitar la anulación desde el detalle: la
inscripción vuelve a **Inscrita** o **Validada** según el último cambio de estado
auditado y, sin un historial confiable, a Inscrita. El regreso no libera cupo, no
reabre la ventana, no toca la actividad ni el punto del cierre y no permite
deshacer una situación ya cerrada: se rechaza cuando la asignación de cierre ya
se registró y cuando la retención eliminó los datos identificatorios del menor.

Todo se comprueba por la interfaz pública —la ruta POST con CSRF, la ficha
compartida por la página y el panel, y el servicio— y no por el almacenamiento
interno. La carrera con el cierre se prueba como contrato: el regreso toma los
mismos bloqueos en el mismo orden y una contienda de la base se informa sin
escribir. La prueba con dos procesos reales no corre en esta suite.
"""

import shutil
import tempfile
from datetime import date
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import OperationalError
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from actividades.models import Actividad
from beneficios import cierres, cupos, entregas, retencion
from beneficios.models import AsignacionCierre, Festividad, Inscripcion
from indicadores.models import Item, Periodo
from organizacion.models import RegistroAuditoria

from .base import BaseBeneficios

#: Un día después del cierre de la ventana de la festividad de las pruebas.
DESPUES_DEL_CIERRE = date(2026, 12, 16)
CABECERA_PANEL = {'HTTP_X_BENEFICIOS_PANEL': '1'}
TEXTO_ACCION = 'Volver al estado anterior'


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_anular(inscripcion):
    return reverse('beneficios:inscripcion_anular', args=[inscripcion.pk])


def url_validar(inscripcion):
    return reverse('beneficios:inscripcion_validar', args=[inscripcion.pk])


def url_desanular(inscripcion):
    return reverse('beneficios:inscripcion_desanular', args=[inscripcion.pk])


def auditorias(inscripcion):
    return RegistroAuditoria.objects.filter(
        modelo='inscripcion', objeto_id=inscripcion.pk).order_by('pk')


def cambios_auditados(inscripcion):
    return [(registro.detalle.get('estado_anterior'),
             registro.detalle.get('estado_nuevo'))
            for registro in auditorias(inscripcion)]


class TextosDelDetalleTests(BaseBeneficios):
    def test_listado_y_detalle_omiten_los_textos_redundantes(self):
        inscripcion = self.crear_inscripcion()
        entregas.anular(inscripcion, actor=self.delegado)
        self.client.force_login(self.delegado)
        listado = self.client.get(reverse('beneficios:inscripcion_listado'))
        self.assertNotContains(listado, 'RUT enmascarado en el listado:')
        for cabecera in ({}, CABECERA_PANEL):
            with self.subTest(cabecera=cabecera):
                detalle = self.client.get(url_detalle(inscripcion), **cabecera)
                self.assertContains(detalle, 'Inscripción anulada.')
                self.assertContains(detalle, TEXTO_ACCION)
                for texto in (
                    'Quitar la anulación es la opción recomendada',
                    'Validar y registrar la entrega están disponibles',
                    'El cambio a Anulada queda en la auditoría',
                    'los hitos siguientes no se cumplieron',
                    'Cada cambio de estado queda registrado',
                ):
                    with self.subTest(texto=texto):
                        self.assertNotContains(detalle, texto)


class BaseDesanulacion(BaseBeneficios):
    """Beneficios con ítem y período: el cierre de la asignación puede registrarse."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # El cierre escribe la constancia de su evidencia: fuera del worktree.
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

    def crear_cierre(self, **cambios):
        datos = dict(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        datos.update(cambios)
        return AsignacionCierre.objects.create(**datos)

    def crear_anulada(self, **cambios):
        """Inscripción anulada por la acción real del Delegado, con su auditoría."""
        inscripcion = self.crear_inscripcion(**cambios)
        self.client.force_login(self.delegado)
        self.client.post(url_anular(inscripcion))
        return Inscripcion.objects.get(pk=inscripcion.pk)


class RegresoAlEstadoAnteriorTests(BaseDesanulacion):
    """S5, L2: el estado anterior sale de la auditoría del cambio de estado."""

    def test_el_delegado_restaura_la_inscripcion_validada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_anular(inscripcion))

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'vuelve a «Validada»')
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.VALIDADA)
        self.assertIsNone(guardada.entregado_en)
        self.assertIsNone(guardada.entregado_por)
        self.assertIsNone(guardada.actividad_derivada_id)
        self.assertIsNone(guardada.punto_confirmado_por_id)
        self.assertEqual(
            cambios_auditados(inscripcion),
            [('inscrita', 'validada'), ('validada', 'anulada'),
             ('anulada', 'validada')])
        ultima = auditorias(inscripcion).last()
        self.assertEqual(ultima.actor, self.delegado)
        self.assertEqual(ultima.accion, RegistroAuditoria.Accion.MODIFICACION)
        self.assertEqual(ultima.detalle['origen'], 'beneficios.transicion')
        self.assertEqual(ultima.detalle['campos'], ['estado'])
        # El detalle muestra el regreso en la auditoría y el estado restaurado.
        self.assertContains(respuesta, 'Anulada → Validada')
        self.assertContains(respuesta, 'Validada')

    def test_el_delegado_restaura_la_inscripcion_inscrita(self):
        inscripcion = self.crear_anulada()

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'vuelve a «Inscrita»')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)
        self.assertEqual(
            cambios_auditados(inscripcion),
            [('inscrita', 'anulada'), ('anulada', 'inscrita')])

    def test_sin_auditoria_de_anulacion_vuelve_a_inscrita(self):
        inscripcion = self.crear_inscripcion()
        # Una anulación sin constancia auditable no permite deducir otro estado.
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            estado=Inscripcion.Estado.ANULADA)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'vuelve a «Inscrita»')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)
        self.assertEqual(cambios_auditados(inscripcion), [('anulada', 'inscrita')])

    def test_una_confirmacion_de_puntaje_no_es_una_transicion_confiable(self):
        inscripcion = self.crear_inscripcion()
        RegistroAuditoria.objects.create(
            modelo='inscripcion', objeto_id=inscripcion.pk,
            accion=RegistroAuditoria.Accion.MODIFICACION, actor=self.delegado,
            detalle={'origen': 'beneficios.confirmacion_puntaje',
                     'campos': ['estado'], 'estado_anterior': 'validada',
                     'estado_nuevo': 'anulada'})
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            estado=Inscripcion.Estado.ANULADA)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'vuelve a «Inscrita»')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)

    def test_la_ultima_transicion_auditada_debe_ser_la_anulacion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        # La anulación no dejó constancia: el último cambio auditado es Validada.
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            estado=Inscripcion.Estado.ANULADA)

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'vuelve a «Inscrita»')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)

    def test_el_regreso_funciona_despues_del_cierre_de_la_ventana(self):
        inscripcion = self.crear_anulada()

        with patch('django.utils.timezone.localdate',
                   return_value=DESPUES_DEL_CIERRE):
            respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'vuelve a «Inscrita»')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)

    def test_el_regreso_no_libera_cupo(self):
        Festividad.objects.filter(pk=self.festividad.pk).update(cupo=1)
        inscripcion = self.crear_anulada()

        self.client.post(url_desanular(inscripcion))

        self.assertEqual(Inscripcion.objects.count(), 1)
        with self.assertRaisesMessage(ValidationError, 'alcanzó su cupo'):
            self.crear_inscripcion(
                persona=self.crear_persona('11111111-1', 'Otro Menor'))
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)


class RechazosDelRegresoTests(BaseDesanulacion):
    """L2: sin anulación, con el cierre registrado o con datos ya eliminados no hay regreso."""

    def test_no_se_desanula_una_inscripcion_que_no_esta_anulada(self):
        inscrita = self.crear_inscripcion()
        validada = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Validado'))
        entregada = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Entregado'),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=timezone.now(), entregado_por=self.delegado)
        self.client.force_login(self.delegado)
        self.client.post(url_validar(validada))
        # El estado esperado se toma de la base: los objetos ya leídos quedan viejos.
        casos = ((inscrita, Inscripcion.Estado.INSCRITA),
                 (validada, Inscripcion.Estado.VALIDADA),
                 (entregada, Inscripcion.Estado.ENTREGADA))
        for inscripcion, estado in casos:
            with self.subTest(estado=estado):
                antes = auditorias(inscripcion).count()
                respuesta = self.client.post(
                    url_desanular(inscripcion), follow=True)
                self.assertContains(respuesta, 'no está anulada')
                guardada = Inscripcion.objects.get(pk=inscripcion.pk)
                self.assertEqual(guardada.estado, estado)
                self.assertEqual(auditorias(inscripcion).count(), antes)
        self.assertEqual(
            Inscripcion.objects.get(pk=validada.pk).estado,
            Inscripcion.Estado.VALIDADA)

    def test_el_regreso_no_se_duplica_ni_duplica_la_auditoria(self):
        inscripcion = self.crear_anulada()
        self.client.post(url_desanular(inscripcion))
        antes = auditorias(inscripcion).count()

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'no está anulada')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)
        self.assertEqual(auditorias(inscripcion).count(), antes)

    def test_la_asignacion_de_cierre_registrada_bloquea_el_regreso(self):
        asignacion = self.crear_cierre()
        inscripcion = self.crear_inscripcion(
            persona=self.crear_persona(), creado_por=self.funcionario,
            asignacion_cierre=asignacion)
        self.client.force_login(self.delegado)
        self.client.post(url_anular(inscripcion))
        actividad = cierres.cerrar(asignacion, actor=self.delegado)
        descripcion = actividad.descripcion
        antes = auditorias(inscripcion).count()

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'asignación de cierre ya fue registrada')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(auditorias(inscripcion).count(), antes)
        # El cierre queda intacto: una sola actividad, con su resumen original.
        self.assertEqual(Actividad.objects.count(), 1)
        self.assertEqual(Actividad.objects.get().descripcion, descripcion)
        self.assertEqual(
            AsignacionCierre.objects.get(pk=asignacion.pk).actividad_id,
            actividad.pk)

    def test_los_datos_eliminados_por_retencion_bloquean_el_regreso(self):
        inscripcion = self.crear_anulada()
        retencion.purgar(hoy=date(2027, 12, 16))
        self.assertTrue(
            Inscripcion.objects.get(pk=inscripcion.pk).persona.preservada)
        antes = auditorias(inscripcion).count()

        respuesta = self.client.post(url_desanular(inscripcion), follow=True)

        self.assertContains(respuesta, 'eliminaron por el plazo de retención')
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ANULADA)
        self.assertEqual(guardada.folio_rsh, '')
        self.assertEqual(guardada.telefono, '')
        self.assertEqual(guardada.correo, '')
        self.assertEqual(auditorias(inscripcion).count(), antes)

    def test_el_servicio_rechaza_por_fuera_de_la_vista(self):
        inscripcion = self.crear_anulada()

        with self.assertRaisesMessage(PermissionDenied, 'no está a su alcance'):
            entregas.desanular(inscripcion, actor=self.delegado_b)
        with self.assertRaises(PermissionDenied):
            entregas.desanular(inscripcion, actor=self.funcionario)

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(len(cambios_auditados(inscripcion)), 1)


class PermisosDelRegresoTests(BaseDesanulacion):
    """Riesgo 2: solo el Delegado de la delegación, por POST con CSRF."""

    def test_el_delegado_de_otra_delegacion_no_puede(self):
        inscripcion = self.crear_anulada()
        self.client.force_login(self.delegado_b)

        respuesta = self.client.post(url_desanular(inscripcion))

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(len(cambios_auditados(inscripcion)), 1)

    def test_el_funcionario_asignado_no_puede(self):
        inscripcion = self.crear_anulada(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado)
        self.client.force_login(self.funcionario)

        respuesta = self.client.post(url_desanular(inscripcion))

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)

    def test_coordinador_y_administrador_no_pueden(self):
        inscripcion = self.crear_anulada()
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(usuario=usuario.get_username()):
                self.client.force_login(usuario)
                respuesta = self.client.post(url_desanular(inscripcion))
                self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(len(cambios_auditados(inscripcion)), 1)

    def test_anonimo_va_al_login(self):
        inscripcion = self.crear_anulada()

        respuesta = Client().post(url_desanular(inscripcion))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/login/', respuesta['Location'])
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)

    def test_la_accion_solo_se_acepta_por_post(self):
        inscripcion = self.crear_anulada()

        self.assertEqual(self.client.get(url_desanular(inscripcion)).status_code, 405)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)

    def test_un_post_sin_token_csrf_no_escribe(self):
        inscripcion = self.crear_anulada()
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)

        respuesta = cliente.post(url_desanular(inscripcion))

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(len(cambios_auditados(inscripcion)), 1)


class AccionEnLaFichaCompartidaTests(BaseDesanulacion):
    """S2, S5: la acción se ve en el detalle y en el panel, con su CSRF."""

    def test_el_delegado_ve_la_accion_en_el_detalle(self):
        inscripcion = self.crear_anulada()

        contenido = self.client.get(url_detalle(inscripcion)).content.decode()

        self.assertIn(url_desanular(inscripcion), contenido)
        self.assertIn(TEXTO_ACCION, contenido)
        self.assertIn('csrfmiddlewaretoken', contenido)
        self.assertIn('Inscrita → Anulada', contenido)

    def test_la_accion_no_se_ofrece_en_los_otros_estados(self):
        inscrita = self.crear_inscripcion()
        validada = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Validado'))
        entregada = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Entregado'),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=timezone.now(), entregado_por=self.delegado)
        self.client.force_login(self.delegado)
        self.client.post(url_validar(validada))
        for inscripcion in (inscrita, validada, entregada):
            with self.subTest(codigo=inscripcion.codigo):
                contenido = self.client.get(
                    url_detalle(inscripcion)).content.decode()
                self.assertNotIn(url_desanular(inscripcion), contenido)
                self.assertNotIn(TEXTO_ACCION, contenido)

    def test_el_coordinador_no_ve_la_accion(self):
        inscripcion = self.crear_anulada()
        self.client.force_login(self.coordinador)

        contenido = self.client.get(url_detalle(inscripcion)).content.decode()

        self.assertNotIn(url_desanular(inscripcion), contenido)
        self.assertNotIn(TEXTO_ACCION, contenido)

    def test_la_parcial_del_panel_ofrece_la_misma_accion(self):
        inscripcion = self.crear_anulada()

        contenido = self.client.get(
            url_detalle(inscripcion), **CABECERA_PANEL).content.decode()

        self.assertIn(url_desanular(inscripcion), contenido)
        self.assertIn(TEXTO_ACCION, contenido)
        self.assertIn('csrfmiddlewaretoken', contenido)
        self.assertNotIn('<main class="page">', contenido)

    def test_el_post_desde_la_parcial_restaura_y_redirige_al_detalle(self):
        inscripcion = self.crear_anulada()

        respuesta = self.client.post(url_desanular(inscripcion), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(inscripcion))
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)
        parcial = self.client.get(
            url_detalle(inscripcion), **CABECERA_PANEL).content.decode()
        self.assertIn('Anulada → Inscrita', parcial)
        self.assertNotIn(url_desanular(inscripcion), parcial)


class SerializacionConElCierreTests(BaseDesanulacion):
    """Riesgo 4: el regreso toma los bloqueos del alta y del cierre, en su orden."""

    def test_toma_primero_la_festividad_y_despues_la_asignacion(self):
        asignacion = self.crear_cierre()
        inscripcion = self.crear_inscripcion(
            persona=self.crear_persona(), creado_por=self.funcionario,
            asignacion_cierre=asignacion)
        self.client.force_login(self.delegado)
        self.client.post(url_anular(inscripcion))
        orden = []
        original_festividad = cupos.bloquear_festividad
        # El bloqueo de la asignación es el mismo que usa el cierre.
        from beneficios.cierres import _bloquear as original_asignacion

        def festividad(festividad_id):
            orden.append('festividad')
            return original_festividad(festividad_id)

        def asignacion_bloqueada(pk):
            orden.append('asignacion')
            return original_asignacion(pk)

        with patch('beneficios.cupos.bloquear_festividad', side_effect=festividad), \
                patch('beneficios.cierres._bloquear',
                      side_effect=asignacion_bloqueada):
            restaurada = entregas.desanular(
                Inscripcion.objects.get(pk=inscripcion.pk), actor=self.delegado)

        self.assertEqual(orden, ['festividad', 'asignacion'])
        self.assertEqual(restaurada.estado, Inscripcion.Estado.INSCRITA)

    def test_la_contienda_de_la_base_se_informa_sin_escribir(self):
        inscripcion = self.crear_anulada()
        antes = auditorias(inscripcion).count()

        with patch('beneficios.cupos.bloquear_festividad',
                   side_effect=OperationalError('database is locked')):
            with self.assertRaisesMessage(ValidationError, 'siendo utilizada'):
                entregas.desanular(inscripcion, actor=self.delegado)

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.ANULADA)
        self.assertEqual(auditorias(inscripcion).count(), antes)
