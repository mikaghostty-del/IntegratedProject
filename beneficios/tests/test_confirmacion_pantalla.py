"""El detalle ya no confirma el punto por inscripción; muestra el historial (T1).

El cierre por asignación reemplaza la confirmación por menor (S1-S4). En el
detalle de una inscripción entregada the Delegado ya no encuentra el selector de
ítem ni el botón de confirmar: el punto del beneficio se decide al cerrar la
asignación de inscripciones. Lo ya confirmado con el flujo anterior se sigue
leyendo —ítem, quién confirmó, cuándo y la actividad— pero solo como constancia,
sin formulario. Las acciones de estado y la asignación conservan su
comportamiento.
"""

import shutil
import tempfile
from datetime import date, datetime, timezone as dt_timezone

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from actividades.models import Actividad, Evidencia
from beneficios.models import Inscripcion
from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, Item, Periodo

from .base import BaseBeneficios, crear_usuario

#: RUT válidos y distintos para las inscripciones de una misma prueba.
RUTS = ('12345678-5', '11111111-1', '22222222-2', '33333333-3')
MOMENTO_ENTREGA = datetime(2026, 11, 20, 12, 0, tzinfo=dt_timezone.utc)


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def ruta_confirmacion_retirada(inscripcion):
    return f'/beneficios/inscripciones/{inscripcion.pk}/confirmar-puntaje/'


class BasePantallaConfirmacion(BaseBeneficios):
    """Inscripciones entregadas y el historial de la confirmación anterior."""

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
            nombre='Entrega de beneficios', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre demo', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)
        # La meta propia del funcionario es la que habilita el aporte personal.
        cls.meta = AsignacionMetaFuncionario.objects.create(
            funcionario=cls.funcionario, item=cls.item, periodo=cls.periodo,
            objetivo=10, peso=100)

    def _persona(self, nombre=None):
        self._secuencia = getattr(self, '_secuencia', 0)
        rut = RUTS[self._secuencia % len(RUTS)]
        self._secuencia += 1
        return self.crear_persona(
            rut=rut, nombre=nombre or f'Menor Pantalla {self._secuencia}')

    def crear_entregada(self, **cambios):
        cambios.setdefault('persona', self._persona())
        cambios.setdefault('funcionario_asignado', self.funcionario)
        cambios.setdefault('estado', Inscripcion.Estado.ENTREGADA)
        cambios.setdefault('entregado_en', MOMENTO_ENTREGA)
        cambios.setdefault('entregado_por', self.delegado)
        return self.crear_inscripcion(**cambios)

    def crear_historica(self, **cambios):
        """Entrega con el punto confirmado por el flujo anterior."""
        from django.core.files.base import ContentFile

        from beneficios import cierres

        inscripcion = self.crear_entregada(**cambios)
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


class FormularioRetiradoTests(BasePantallaConfirmacion):
    """Negativo: el detalle entregado ya no ofrece confirmar el punto."""

    def test_el_detalle_entregado_no_ofrece_el_formulario_ni_el_boton(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn('name="item"', contenido)
        self.assertNotIn('Confirmar puntaje', contenido)
        self.assertNotIn('confirmar-puntaje', contenido)
        self.assertNotIn('Puntaje del beneficio', contenido)

    def test_la_ruta_retirada_no_escribe_nada(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(ruta_confirmacion_retirada(inscripcion))

        self.assertEqual(respuesta.status_code, 404)
        self.assertFalse(Actividad.objects.exists())
        self.assertIsNone(
            Inscripcion.objects.get(pk=inscripcion.pk).actividad_derivada_id)

    def test_sin_entrega_no_aparece_la_tarjeta_de_puntaje(self):
        inscripcion = self.crear_inscripcion(persona=self._persona())
        self.client.force_login(self.delegado)

        contenido = self.client.get(url_detalle(inscripcion)).content.decode()

        self.assertNotIn('Puntaje del beneficio', contenido)
        self.assertNotIn('se decide al cerrar la asignación', contenido)

    def test_el_funcionario_asignado_no_ve_el_formulario(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.funcionario)

        contenido = self.client.get(url_detalle(inscripcion)).content.decode()

        self.assertNotIn('name="item"', contenido)
        self.assertNotIn('Confirmar puntaje', contenido)

    def test_coordinador_y_administrador_ven_el_detalle_sin_formulario(self):
        inscripcion = self.crear_entregada()
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(usuario=usuario):
                self.client.force_login(usuario)

                respuesta = self.client.get(url_detalle(inscripcion))

                contenido = respuesta.content.decode()
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(inscripcion.codigo, contenido)
                self.assertNotIn('name="item"', contenido)
                self.assertNotIn('Confirmar puntaje', contenido)


class HistorialEnElDetalleTests(BasePantallaConfirmacion):
    """Positivo: el punto histórico sigue acreditado en metas, ya sin tarjeta propia."""

    def test_el_detalle_muestra_item_quien_y_cuando_sin_formulario(self):
        inscripcion, actividad = self.crear_historica()
        self.client.force_login(self.delegado)

        contenido = self.client.get(url_detalle(inscripcion)).content.decode()

        self.assertIn(self.delegado.get_full_name(), contenido)
        self.assertIn(
            timezone.localtime(inscripcion.punto_confirmado_en)
            .strftime('%d/%m/%Y %H:%M'), contenido)
        self.assertNotIn('name="item"', contenido)
        self.assertNotIn('Confirmar puntaje', contenido)

    def test_la_tarjeta_del_historial_ya_no_se_muestra(self):
        inscripcion, actividad = self.crear_historica()
        self.client.force_login(self.delegado)

        contenido = self.client.get(url_detalle(
            Inscripcion.objects.get())).content.decode()

        self.assertNotIn('Puntaje del beneficio', contenido)
        self.assertNotIn('no se confirma otra vez', contenido)
        self.assertNotIn('se decide al cerrar la asignación', contenido)


class AvanceVisibleDelProcesoTests(BasePantallaConfirmacion):
    """S2: el avance visible termina en la entrega; el punto no es un paso."""

    def test_el_avance_visible_termina_en_entregada(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertEqual([paso['nombre'] for paso in respuesta.context['pasos']],
                         ['Inscrita', 'Validada', 'Entregada'])
        self.assertIn('Entregada', contenido)
        self.assertNotIn('Puntaje OK', contenido)

    def test_una_inscripcion_validada_muestra_la_entrega_como_el_paso_en_curso(self):
        inscripcion = self.crear_inscripcion(persona=self._persona())
        self.client.force_login(self.delegado)
        self.client.post(reverse('beneficios:inscripcion_validar', args=[inscripcion.pk]))

        respuesta = self.client.get(url_detalle(inscripcion))

        pasos = respuesta.context['pasos']
        self.assertEqual([paso['nombre'] for paso in pasos],
                         ['Inscrita', 'Validada', 'Entregada'])
        self.assertTrue(pasos[-1]['actual'])
        self.assertNotIn('Puntaje OK', respuesta.content.decode())

    def test_el_punto_historico_sigue_fuera_del_avance_visible(self):
        inscripcion, actividad = self.crear_historica()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertEqual([paso['nombre'] for paso in respuesta.context['pasos']],
                         ['Inscrita', 'Validada', 'Entregada'])
        self.assertNotIn('Puntaje OK', respuesta.content.decode())


class PreservacionTests(BasePantallaConfirmacion):
    """PRESERVE: lo que la retirada no cambia del detalle y de la asignación."""

    def test_la_asignacion_invalida_sigue_volviendo_al_detalle_con_su_error(self):
        inscripcion = self.crear_inscripcion(persona=self._persona())
        ajeno = crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion,
            self.cargo)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk]),
            {'funcionario': ajeno.pk})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Funcionario activo de su delegación')
        self.assertIn('form_asignacion', respuesta.context)
        self.assertIsNone(
            Inscripcion.objects.get(pk=inscripcion.pk).funcionario_asignado)

    def test_una_inscripcion_entregada_sigue_sin_acciones_de_estado(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        for url in (reverse('beneficios:inscripcion_validar', args=[inscripcion.pk]),
                    reverse('beneficios:inscripcion_entregar', args=[inscripcion.pk]),
                    reverse('beneficios:inscripcion_anular', args=[inscripcion.pk])):
            self.assertNotIn(url, contenido)
        self.assertIn('Entregada', contenido)

    def test_la_asignacion_al_funcionario_sigue_funcionando(self):
        inscripcion = self.crear_inscripcion(persona=self._persona())
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk]),
            {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).funcionario_asignado,
            self.funcionario)
