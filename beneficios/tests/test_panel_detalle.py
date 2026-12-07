"""Panel de detalle en el listado (S1-S3): parcial autorizada, cierre y formularios.

El listado abre el detalle de una inscripción en un panel lateral, sin cambiar de
página ni perder filtros. La regla nueva tiene dos mitades comprobables aquí:

* **Servidor.** El detalle sigue siendo la misma vista autorizada, con los mismos
  decoradores, el mismo alcance y los mismos POST, y su contenido vive en un solo
  template compartido. Con la cabecera ``X-Beneficios-Panel: 1`` la vista responde
  solo ese contenido (sin navegación ni pie) y con ``Cache-Control: private,
  no-store``, incluyendo los avisos flash una sola vez. Sin la cabecera responde
  la página completa de siempre. Ningún rol, alcance, 404, método o CSRF cambia.
* **Listado cerrado.** El HTML inicial no trae la ficha de ninguna fila: no hay
  selección automática de la primera fila, no se prefiltra el RUT completo ni el
  folio RSH en atributos ``data-`` y cada enlace de fila conserva su URL de
  detalle para usarse sin JavaScript.

El comportamiento abrir/cerrar/seleccionar, la cancelación de GET obsoletos y el
estado ocupado de los POST viven en ``panel.js`` y no tienen runner en este
repositorio: los comprueba el navegador del revisor, no esta suite.
"""

import datetime
import re

from django.test import Client
from django.urls import reverse
from django.utils import timezone

from beneficios.models import Inscripcion
from cuentas.validadores import Rol
from organizacion.models import RegistroAuditoria

from .base import BaseBeneficios, crear_usuario

URL_LISTADO = reverse('beneficios:inscripcion_listado')
CABECERA_PANEL = {'HTTP_X_BENEFICIOS_PANEL': '1'}
RUT_A = '12345678-5'
RUT_A_FORMATEADO = '12.345.678-5'
RUT_A_ENMASCARADO = '12.***.***-5'
FOLIO_A = 'RSH-12345'
NAVEGACION = 'delegado-sidebar'
PAGINA = '<main class="page">'
PIE = 'Ilustre Municipalidad de La Serena'
MARCA_DETALLE = 'data-beneficios-detalle'
MOMENTO_ENTREGA = datetime.datetime(2026, 11, 20, 12, 0, tzinfo=datetime.timezone.utc)


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_asignar(inscripcion):
    return reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk])


def url_validar(inscripcion):
    return reverse('beneficios:inscripcion_validar', args=[inscripcion.pk])


def url_entregar(inscripcion):
    return reverse('beneficios:inscripcion_entregar', args=[inscripcion.pk])


def ruta_confirmacion_retirada(inscripcion):
    """Ruta de la confirmación por inscripción, retirada con el cierre (T1)."""
    return f'/beneficios/inscripciones/{inscripcion.pk}/confirmar-puntaje/'


def etiqueta_aside(html):
    """Etiqueta de apertura del panel lateral del listado."""
    encontrado = re.search(r'<aside[^>]*data-beneficios-panel[^>]*>', html)
    return encontrado.group(0) if encontrado else ''


def normalizar(html):
    return re.sub(r'\s+', ' ', html)


class BasePanel(BaseBeneficios):
    """Tres inscripciones: dos de la delegación A (una entregada) y una de la B."""

    def setUp(self):
        super().setUp()
        self.inscrita = self.crear_inscripcion(
            persona=self.crear_persona(RUT_A, 'Menor del Panel'))
        self.entregada = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Entregado'),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=MOMENTO_ENTREGA, entregado_por=self.delegado,
            funcionario_asignado=self.funcionario)
        self.ajena = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Ajeno'),
            delegacion=self.otra_delegacion, agrupacion=self.agrupacion_b,
            folio_rsh='RSH-99999')

    def crear_funcionario_ajeno(self):
        return crear_usuario(
            'funcionario.panel@example.com', Rol.FUNCIONARIO,
            self.otra_delegacion, self.cargo)


class ListadoCerradoTests(BasePanel):
    """S1: el listado arranca a ancho completo, sin ficha precargada."""

    def test_el_listado_abre_con_el_panel_cerrado_y_sin_seleccion(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        aside = etiqueta_aside(contenido)
        self.assertTrue(aside, 'El listado debe ofrecer el panel lateral cerrado.')
        self.assertIn('hidden', aside)
        self.assertNotIn('beneficios-fila-activa', contenido)
        self.assertNotIn(MARCA_DETALLE, contenido)
        self.assertNotIn('data-panel-abierto', contenido)

    def test_el_listado_no_precarga_el_detalle_de_ninguna_fila(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        for dato in (RUT_A_FORMATEADO, FOLIO_A, 'Persona beneficiaria',
                     'Festividad y entrega', 'Sin asignar'):
            self.assertNotIn(dato, contenido)
        # Tampoco en atributos data- del HTML inicial.
        atributos = ' '.join(re.findall(r'data-[a-z-]+="[^"]*"', contenido))
        for dato in (RUT_A, RUT_A_FORMATEADO, FOLIO_A, '11111111-1'):
            self.assertNotIn(dato, atributos)

    def test_cada_fila_conserva_su_enlace_de_detalle_como_respaldo_sin_js(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        for inscripcion in (self.inscrita, self.entregada):
            with self.subTest(inscripcion=inscripcion.pk):
                self.assertIn(f'href="{url_detalle(inscripcion)}"', contenido)
        # El enlace es el detalle ya existente: no hay ruta nueva para el panel.
        self.assertNotIn('/panel/', contenido)

    def test_el_listado_carga_el_script_del_panel_solo_en_esa_pantalla(self):
        self.client.force_login(self.delegado)

        listado = self.client.get(URL_LISTADO).content.decode()
        detalle = self.client.get(url_detalle(self.inscrita)).content.decode()

        self.assertIn('beneficios/panel.js', listado)
        self.assertNotIn('beneficios/panel.js', detalle)

    def test_el_listado_muestra_el_rut_enmascarado_y_no_el_folio(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertIn(RUT_A_ENMASCARADO, contenido)
        self.assertNotIn(FOLIO_A, contenido)


class DetalleCompartidoTests(BasePanel):
    """S1: una sola fuente de contenido para la página y para la parcial."""

    def test_la_pagina_de_detalle_sigue_completa_y_no_usa_cache(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(self.inscrita))

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(MARCA_DETALLE, contenido)
        self.assertIn(PAGINA, contenido)
        self.assertIn(NAVEGACION, contenido)
        self.assertIn(PIE, contenido)
        self.assertIn('Volver al listado', contenido)
        self.assertIn('private, no-store', respuesta['Cache-Control'])

    def test_la_parcial_es_solo_el_contenido_autorizado(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(self.inscrita), **CABECERA_PANEL)

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(MARCA_DETALLE, contenido)
        self.assertNotIn(PAGINA, contenido)
        self.assertNotIn(NAVEGACION, contenido)
        self.assertNotIn('<nav', contenido)
        self.assertNotIn(PIE, contenido)
        self.assertNotIn('<html', contenido)
        self.assertNotIn('<body', contenido)
        self.assertIn('private, no-store', respuesta['Cache-Control'])

    def test_la_parcial_usa_el_mismo_contenido_que_la_pagina(self):
        self.client.force_login(self.delegado)

        parcial = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()
        completa = self.client.get(url_detalle(self.inscrita)).content.decode()

        compartido = normalizar(parcial[parcial.index(MARCA_DETALLE) - 40:])
        self.assertIn(compartido, normalizar(completa))

    def test_la_parcial_conserva_los_datos_y_las_acciones_del_detalle(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()

        for texto in (self.inscrita.codigo, 'Menor del Panel', RUT_A_FORMATEADO,
                      FOLIO_A, 'Sin asignar', 'Auditoría', 'Volver al listado'):
            self.assertIn(texto, contenido)
        self.assertIn(url_asignar(self.inscrita), contenido)
        self.assertIn(url_validar(self.inscrita), contenido)
        self.assertIn('csrfmiddlewaretoken', contenido)

    def test_el_proceso_se_lee_aunque_la_cuenta_responsable_ya_no_exista(self):
        # La auditoría sobrevive a la baja de la cuenta: el hito se muestra sin
        # responsable inventado y la ficha sigue respondiendo.
        self.client.force_login(self.delegado)
        self.client.post(url_validar(self.inscrita))
        RegistroAuditoria.objects.filter(objeto_id=self.inscrita.pk).update(actor=None)

        respuesta = self.client.get(url_detalle(self.inscrita), **CABECERA_PANEL)

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('Validada', contenido)
        self.assertIn('beneficios-paso-hecho', contenido)

    def test_la_parcial_incluye_el_aviso_de_la_accion_una_sola_vez(self):
        self.client.force_login(self.delegado)
        self.client.post(url_validar(self.inscrita))
        mensaje = f'Inscripción {self.inscrita.codigo} validada.'

        primera = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()
        segunda = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()

        self.assertEqual(primera.count(mensaje), 1)
        # El aviso se consumió al renderizar la parcial: no se repite después.
        self.assertEqual(segunda.count(mensaje), 0)

    def test_la_pagina_completa_tampoco_duplica_el_aviso(self):
        self.client.force_login(self.delegado)
        self.client.post(url_validar(self.inscrita))
        mensaje = f'Inscripción {self.inscrita.codigo} validada.'

        completo = self.client.get(url_detalle(self.inscrita)).content.decode()

        self.assertEqual(completo.count(mensaje), 1)

    def test_el_post_con_cabecera_sigue_redirigiendo_al_detalle(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_validar(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(self.inscrita))
        self.assertEqual(Inscripcion.objects.get(pk=self.inscrita.pk).estado,
                         Inscripcion.Estado.VALIDADA)

    def test_el_post_con_cabecera_y_redireccion_seguida_devuelve_solo_la_parcial(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_validar(self.inscrita), follow=True, **CABECERA_PANEL)

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(MARCA_DETALLE, contenido)
        self.assertNotIn(PAGINA, contenido)
        self.assertEqual(
            contenido.count(f'Inscripción {self.inscrita.codigo} validada.'), 1)


class AlcanceYErroresDeLaParcialTests(BasePanel):
    """S1: la parcial repite el mismo alcance, 404 y métodos que la página."""

    def test_el_delegado_de_otra_delegacion_recibe_403_sin_contenido(self):
        self.client.force_login(self.delegado_b)

        respuesta = self.client.get(url_detalle(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 403)
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())

    def test_el_funcionario_no_asignado_recibe_403_sin_contenido(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(url_detalle(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 403)
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())

    def test_la_inscripcion_inexistente_sigue_siendo_404(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(
            reverse('beneficios:inscripcion_detalle', args=[999999]),
            **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 404)
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())

    def test_el_anonimo_sigue_yendo_al_login(self):
        respuesta = self.client.get(url_detalle(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/login/', respuesta['Location'])
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())

    def test_el_metodo_no_admitido_sigue_siendo_405(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_detalle(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 405)
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())

    def test_la_parcial_respeta_la_visibilidad_escalonada_del_rut(self):
        self.client.force_login(self.coordinador)

        contenido = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()

        self.assertIn(RUT_A_ENMASCARADO, contenido)
        self.assertNotIn(RUT_A_FORMATEADO, contenido)

    def test_el_delegado_de_la_delegacion_ve_el_rut_completo_en_la_parcial(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(
            url_detalle(self.inscrita), **CABECERA_PANEL).content.decode()

        self.assertIn(RUT_A_FORMATEADO, contenido)


class FormulariosEnLaParcialTests(BasePanel):
    """S1: los errores y los formularios reales se quedan dentro del panel."""

    def test_la_asignacion_invalida_vuelve_a_la_parcial_con_su_error(self):
        ajeno = self.crear_funcionario_ajeno()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(self.inscrita), {'funcionario': ajeno.pk}, **CABECERA_PANEL)

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(MARCA_DETALLE, contenido)
        self.assertNotIn(PAGINA, contenido)
        self.assertIn('Funcionario activo de su delegación', contenido)
        self.assertIn(url_asignar(self.inscrita), contenido)
        self.assertIn('csrfmiddlewaretoken', contenido)
        self.assertIsNone(
            Inscripcion.objects.get(pk=self.inscrita.pk).funcionario_asignado)

    def test_la_confirmacion_por_inscripcion_ya_no_existe_en_el_panel(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(
            url_detalle(self.entregada), **CABECERA_PANEL).content.decode()
        respuesta = self.client.post(
            ruta_confirmacion_retirada(self.entregada), {'item': ''},
            **CABECERA_PANEL)

        self.assertNotIn('Confirmar puntaje', contenido)
        self.assertEqual(respuesta.status_code, 404)
        self.assertIsNone(
            Inscripcion.objects.get(pk=self.entregada.pk).actividad_derivada_id)

    def test_un_post_sin_token_csrf_sigue_siendo_403_y_no_escribe(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)

        respuesta = cliente.post(
            url_asignar(self.inscrita),
            {'funcionario': self.funcionario.pk},
            **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 403)
        self.assertNotIn(MARCA_DETALLE, respuesta.content.decode())
        self.assertIsNone(
            Inscripcion.objects.get(pk=self.inscrita.pk).funcionario_asignado)

    def test_la_asignacion_valida_desde_la_parcial_asigna_y_redirige(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(self.inscrita),
            {'funcionario': self.funcionario.pk}, **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(self.inscrita))
        self.assertEqual(
            Inscripcion.objects.get(pk=self.inscrita.pk).funcionario_asignado,
            self.funcionario)

    def test_la_pagina_completa_conserva_el_error_de_asignacion(self):
        ajeno = self.crear_funcionario_ajeno()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(self.inscrita), {'funcionario': ajeno.pk})

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(PAGINA, contenido)
        self.assertIn('Funcionario activo de su delegación', contenido)

    def test_la_entrega_desde_la_parcial_conserva_el_contrato_de_redireccion(self):
        Inscripcion.objects.filter(pk=self.inscrita.pk).update(
            estado=Inscripcion.Estado.VALIDADA)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_entregar(self.inscrita), **CABECERA_PANEL)

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(self.inscrita))
        self.assertTrue(
            Inscripcion.objects.get(pk=self.inscrita.pk).tiene_entrega())
        self.assertTrue(timezone.is_aware(
            Inscripcion.objects.get(pk=self.inscrita.pk).entregado_en))
