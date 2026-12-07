"""Pantalla de beneficios (S1-S3): cabecera, cifras, pestañas y tabla.

La pantalla sigue la referencia visual actualizada sin cambiar reglas de negocio:
las cifras salen de la misma consulta ya acotada al rol y a los filtros, la
festividad destacada es un dato real del catálogo y la ficha de una fila no se
precarga: el listado abre su panel lateral cerrado y la persona lo abre con el
enlace de la fila que elige. El RUT completo y el folio quedan solo en esa ficha
autorizada. El estilo nuevo vive bajo el contenedor del listado: alta, detalle y
reporte conservan su maqueta y sus datos.
"""

import re
from datetime import datetime, time
from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from beneficios.models import Festividad, Inscripcion

from .base import HOY, BaseBeneficios

URL_LISTADO = reverse('beneficios:inscripcion_listado')
RAIZ = Path(__file__).resolve().parents[2]
CSS_BENEFICIOS = RAIZ / 'beneficios/static/beneficios/beneficios.css'
#: La composición nueva empieza aquí; antes vive la regla heredada de tablas.
MARCA_COMPOSICION = '/* Composición de la pantalla de inscripciones'
RUT_PRIMERA = '33333333-3'
RUT_PRIMERA_ENMASCARADO = '33.***.***-3'
FOLIO_RSH = 'RSH-12345'
FESTIVIDAD_URL = reverse('beneficios:reporte')


def url_listado(**parametros):
    consulta = '&'.join(f'{clave}={valor}' for clave, valor in parametros.items())
    return f'{URL_LISTADO}?{consulta}' if consulta else URL_LISTADO


def conteos(html):
    """Los cuatro conteos de la cabecera, leídos por su marcador de datos."""
    patron = r'data-contador="(\w+)".*?beneficios-contador-numero">(\d+)<'
    return {nombre: int(valor) for nombre, valor in re.findall(patron, html, re.S)}


def bloque_hasta(html, marcador, cierre):
    """Fragmento desde ``marcador`` hasta el primer ``cierre``."""
    inicio = html.index(marcador)
    return html[inicio:html.index(cierre, inicio)]


def bloque_hero(html):
    return bloque_hasta(html, 'beneficios-hero', '</section>')


def bloque_panel_detalle(html):
    """Fragmento renderizado del panel lateral de detalle."""
    inicio = html.index('data-beneficios-panel')
    return html[inicio:html.index('</aside>', inicio)]


def bloque_pestanas(html):
    return bloque_hasta(html, 'beneficios-tabs', '</nav>')


def encabezados_tabla(html):
    thead = bloque_hasta(html, '<thead>', '</thead>')
    return re.findall(r'<th[^>]*>(.*?)</th>', thead, re.S)


class BaseUi(BaseBeneficios):
    """Seis inscripciones con los cuatro estados, repartidas en dos delegaciones."""

    def setUp(self):
        super().setUp()
        self.inscrita_a = self.crear_inscripcion(
            persona=self.crear_persona('12345678-5', 'Menor Inscrita'))
        self.validada_a = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Validada'),
            estado=Inscripcion.Estado.VALIDADA)
        self.entregada_a = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Entregada'),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=timezone.now(), entregado_por=self.delegado)
        self.anulada_a = self.crear_inscripcion(
            persona=self.crear_persona('44444444-4', 'Menor Anulada'),
            estado=Inscripcion.Estado.ANULADA)
        self.validada_b = self.crear_inscripcion(
            persona=self.crear_persona('55555555-5', 'Menor De Otra Delegación'),
            delegacion=self.otra_delegacion, agrupacion=self.agrupacion_b,
            estado=Inscripcion.Estado.VALIDADA)
        # Se crea al final: con el orden del modelo es la primera fila visible.
        self.asignada_funcionario = self.crear_inscripcion(
            persona=self.crear_persona(RUT_PRIMERA, 'Menor Asignado'),
            funcionario_asignado=self.funcionario)

    def marcar_alta_de_hoy(self, inscripcion):
        """Fija el alta en la fecha del servidor que la suite ya congela."""
        momento = timezone.make_aware(datetime.combine(HOY, time(12, 0)))
        Inscripcion.objects.filter(pk=inscripcion.pk).update(creado_en=momento)


class ConteosHeroTests(BaseUi):
    def test_los_cuatro_conteos_reflejan_los_estados_reales_del_alcance(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(conteos(respuesta.content.decode()),
                         {'total': 6, 'validadas': 2, 'entregadas': 1, 'anuladas': 1})

    def test_los_conteos_respetan_el_alcance_del_delegado(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(conteos(respuesta.content.decode()),
                         {'total': 5, 'validadas': 1, 'entregadas': 1, 'anuladas': 1})

    def test_los_conteos_respetan_el_alcance_del_funcionario(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(conteos(respuesta.content.decode()),
                         {'total': 1, 'validadas': 0, 'entregadas': 0, 'anuladas': 0})

    def test_los_conteos_respetan_los_filtros_aplicados(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_listado(delegacion=self.otra_delegacion.pk))

        contenido = respuesta.content.decode()
        self.assertEqual(conteos(contenido),
                         {'total': 1, 'validadas': 1, 'entregadas': 0, 'anuladas': 0})
        self.assertIn('con los filtros aplicados', contenido)

    def test_el_hero_declara_el_alcance_de_los_conteos_por_rol(self):
        casos = (
            (self.administrador, 'todas las delegaciones'),
            (self.coordinador, 'todas las delegaciones'),
            (self.delegado, f'la delegación {self.delegacion.nombre}'),
            (self.funcionario, 'solo las inscripciones asignadas a tu cuenta'),
        )
        for actor, alcance in casos:
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)

                contenido = self.client.get(URL_LISTADO).content.decode()

                self.assertIn(f'Conteos sobre {alcance}.', contenido)

    def test_el_avance_es_un_porcentaje_calculado_del_mismo_alcance(self):
        # 3 de 6 inscripciones están entregadas o validadas.
        self.client.force_login(self.administrador)
        self.assertIn('50,0% del total',
                      self.client.get(URL_LISTADO).content.decode())

        # El Delegado solo ve 5 y 2 de ellas están entregadas o validadas.
        self.client.force_login(self.delegado)
        self.assertIn('40,0% del total',
                      self.client.get(URL_LISTADO).content.decode())

    def test_sin_inscripciones_no_se_inventa_un_porcentaje(self):
        Inscripcion.objects.all().delete()
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertNotIn('% del total', contenido)

    def test_no_hay_cifras_ni_acciones_ficticias(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_LISTADO).content.decode()

        # Solo la pantalla nueva: la navegación original conserva su propio
        # texto de búsqueda y no forma parte del rediseño de Beneficios.
        pantalla = contenido[contenido.index('<main class="page">'):
                              contenido.index('</main>')]
        self.assertNotIn('Actualizado hace', pantalla)
        self.assertNotIn('Exportar', pantalla)
        self.assertNotIn('Ctrl + K', pantalla)


class KpiFestividadTests(BaseUi):
    def test_la_tarjeta_muestra_la_unica_festividad_activa_con_su_ventana(self):
        Festividad.objects.filter(pk=self.otra_festividad.pk).update(activa=False)
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertIn('Festividad activa', contenido)
        self.assertIn('1 Nov – 15 Dic 2026', contenido)
        self.assertNotIn('Varias festividades activas', contenido)

    def test_con_varias_festividades_activas_se_visualiza_una_sola(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)
        contenido = respuesta.content.decode()

        # Se visualiza una festividad a la vez; las cifras son solo de esa.
        self.assertIn('Festividad activa', contenido)
        self.assertEqual(respuesta.context['festividad_resumen'], self.festividad)
        self.assertNotIn('Varias festividades activas', contenido)
        self.assertNotIn('Las cifras suman todas las festividades del alcance.', contenido)

    def test_sin_festividades_en_ventana_lo_declara_en_vez_de_inventar_una(self):
        Festividad.objects.update(activa=False)
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        # Se sigue visualizando una festividad, declarada fuera de ventana.
        self.assertIn('Festividad visualizada', contenido)
        self.assertIn('Inscripción cerrada', contenido)
        self.assertNotIn('Varias festividades activas', contenido)

    def test_el_filtro_de_festividad_define_la_tarjeta_sin_ocultar_el_alcance(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(
            url_listado(festividad=self.otra_festividad.pk)).content.decode()

        self.assertIn('Festividad activa', contenido)
        self.assertIn('Aniversario 2026', contenido)
        self.assertIn('Conteos sobre todas las delegaciones, con los filtros aplicados.',
                      contenido)
        self.assertNotIn('Las cifras suman todas las festividades del alcance.', contenido)


class KpiAltasDeHoyTests(BaseUi):
    def test_el_conteo_de_hoy_sale_de_las_altas_del_dia(self):
        self.marcar_alta_de_hoy(self.asignada_funcionario)

        for actor in (self.administrador, self.delegado, self.funcionario):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)

                contenido = self.client.get(URL_LISTADO).content.decode()

                self.assertIn('+1 hoy', contenido)

    def test_el_conteo_de_hoy_respeta_los_filtros(self):
        self.marcar_alta_de_hoy(self.asignada_funcionario)
        self.client.force_login(self.administrador)

        contenido = self.client.get(
            url_listado(delegacion=self.otra_delegacion.pk)).content.decode()

        self.assertIn('+0 hoy', contenido)


class PanelDetalleCerradoTests(BaseUi):
    """S1: el panel lateral de detalle arranca cerrado y sin ficha precargada."""

    def test_el_panel_esta_cerrado_y_no_muestra_la_ficha_de_ninguna_fila(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        bloque = bloque_panel_detalle(respuesta.content.decode())
        self.assertIn('hidden', bloque)
        self.assertIn('Detalle de la inscripción', bloque)
        self.assertNotIn('Persona beneficiaria', bloque)
        self.assertNotIn(self.asignada_funcionario.codigo, bloque)
        self.assertNotIn('Menor Asignado', bloque)

    def test_el_panel_cerrado_no_expone_el_rut_completo_ni_el_folio_rsh(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertNotIn(RUT_PRIMERA, contenido)
        self.assertNotIn(FOLIO_RSH, contenido)

    def test_la_seleccion_es_explicita_con_el_enlace_de_cada_fila(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        # Cada fila ofrece su propia ficha: no hay una selección automática.
        for inscripcion in (self.inscrita_a, self.validada_b,
                            self.asignada_funcionario):
            with self.subTest(inscripcion=inscripcion.pk):
                self.assertIn(
                    f'href="{reverse("beneficios:inscripcion_detalle", args=[inscripcion.pk])}"',
                    contenido)
        self.assertEqual(contenido.count('beneficios-fila-activa'), 0)

    def test_sin_coincidencias_el_listado_explica_que_no_hay_datos(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_listado(
            delegacion=self.otra_delegacion.pk, estado=Inscripcion.Estado.ENTREGADA))

        contenido = respuesta.content.decode()
        self.assertIn('Ningún registro coincide con los filtros aplicados', contenido)
        self.assertNotIn('beneficios-fila-activa', contenido)
        self.assertIn('hidden', bloque_panel_detalle(contenido))


class ListadoVacioTests(BaseBeneficios):
    def test_sin_inscripciones_la_pantalla_explica_los_vacios_y_cuenta_cero(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertEqual(conteos(contenido),
                         {'total': 0, 'validadas': 0, 'entregadas': 0, 'anuladas': 0})
        self.assertIn('Todavía no hay inscripciones registradas', contenido)
        bloque = bloque_panel_detalle(contenido)
        self.assertIn('hidden', bloque)
        self.assertNotIn('Persona beneficiaria', bloque)


class FiltrosYTablaTests(BaseUi):
    def test_el_formulario_conserva_los_campos_y_el_limpiar_condicional(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(
            url_listado(festividad=self.festividad.pk,
                        estado=Inscripcion.Estado.VALIDADA)).content.decode()

        for identificador in ('id_q', 'id_festividad', 'id_delegacion',
                              'id_estado', 'id_rango_edad'):
            self.assertIn(f'id="{identificador}"', contenido)
        self.assertIn(f'value="{self.festividad.pk}" selected', contenido)
        self.assertIn('value="validada" selected', contenido)
        self.assertIn('Limpiar', contenido)

    def test_sin_filtros_no_se_ofrece_limpiar(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertNotIn('Limpiar', contenido)

    def test_la_tabla_mantiene_el_detalle_de_cada_inscripcion(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        for inscripcion in (self.inscrita_a, self.validada_b,
                            self.asignada_funcionario):
            self.assertIn(reverse('beneficios:inscripcion_detalle',
                                  args=[inscripcion.pk]), contenido)

    def test_la_tabla_tiene_las_siete_columnas_de_la_referencia(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        etiquetas = [re.sub(r'<[^>]+>', '', celda).strip()
                     for celda in encabezados_tabla(contenido)]
        self.assertEqual(len(etiquetas), 7)
        self.assertEqual(etiquetas,
                         ['Código', 'Menor', 'RUT', 'Festividad', 'Rango',
                          'Estado', 'Acciones'])
        self.assertNotIn('Asignada a', contenido)

    def test_las_filas_llevan_menor_y_organizacion_y_festividad_con_delegacion(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertIn(self.agrupacion.nombre, contenido)
        self.assertIn(self.delegacion.nombre, contenido)
        self.assertIn('beneficios-celda-secundaria', contenido)

    def test_el_estado_es_una_pildora_con_texto_y_color_semantico(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        for clase, etiqueta in (('st ok', 'Entregada'), ('st wa', 'Validada'),
                                ('st no', 'Anulada')):
            with self.subTest(estado=etiqueta):
                self.assertRegex(contenido, rf'class="{clase}"[^>]*>{etiqueta}<')

    def test_ninguna_fila_se_resalta_antes_de_que_la_persona_elija(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertEqual(contenido.count('beneficios-fila-activa'), 0)
        self.assertIn('panel lateral', contenido)


class NavegacionYPantallaTests(BaseUi):
    def test_el_encabezado_usa_el_titulo_y_el_contexto_de_la_referencia(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_LISTADO).content.decode()

        hero = bloque_hero(contenido)
        self.assertIn('Inscripciones y Entrega por Festividad', hero)
        self.assertIn('Beneficios', hero)
        self.assertIn(self.delegacion.nombre, hero)
        self.assertIn('+ Nueva inscripción', hero)
        self.assertIn('Ver reporte', hero)
        self.assertNotIn('Exportar', hero)

    def test_las_pestanas_ofrecen_listado_y_alta_y_dejan_el_reporte_al_encabezado(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_LISTADO).content.decode()

        pestanas = bloque_pestanas(contenido)
        self.assertEqual(len(re.findall(r'<a[ >]', pestanas)), 2)
        self.assertIn(reverse('beneficios:inscripcion_listado'), pestanas)
        self.assertIn(reverse('beneficios:inscripcion_crear'), pestanas)
        self.assertIn('aria-current="page"', pestanas)
        self.assertNotIn(FESTIVIDAD_URL, pestanas)
        self.assertEqual(contenido.count(FESTIVIDAD_URL), 1)

    def test_el_funcionario_no_ve_pestana_de_alta_ni_de_reporte(self):
        self.client.force_login(self.funcionario)

        contenido = self.client.get(URL_LISTADO).content.decode()

        pestanas = bloque_pestanas(contenido)
        self.assertEqual(len(re.findall(r'<a[ >]', pestanas)), 1)
        self.assertNotIn(reverse('beneficios:inscripcion_crear'), contenido)
        self.assertNotIn(FESTIVIDAD_URL, contenido)

    def test_la_tarjeta_de_filtros_no_repite_un_titulo_gigante(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertNotIn('Buscar y filtrar', contenido)
        self.assertIn('El RUT se compara normalizado', contenido)

    def test_el_encabezado_ya_no_repite_el_parrafo_largo_de_privacidad(self):
        self.client.force_login(self.administrador)

        contenido = self.client.get(URL_LISTADO).content.decode()

        hero = bloque_hero(contenido)
        self.assertNotIn('son datos de menores', hero)
        self.assertNotIn('beneficios-nota-privacidad', contenido)


class PaletaCssTests(SimpleTestCase):
    """S2: la composición nueva toma los colores del tema, no una paleta propia."""

    def test_la_composicion_nueva_no_declara_colores_sueltos(self):
        css = CSS_BENEFICIOS.read_text(encoding='utf-8')
        nuevo = css[css.index(MARCA_COMPOSICION):]

        for patron in (r'#[0-9a-fA-F]{3,8}\b', r'\brgba?\(', r'\bhsla?\('):
            with self.subTest(patron=patron):
                self.assertNotRegex(nuevo, patron)
        self.assertIn('var(--', nuevo)

    def test_la_composicion_nueva_no_redefine_el_fondo_del_documento(self):
        css = CSS_BENEFICIOS.read_text(encoding='utf-8')
        nuevo = css[css.index(MARCA_COMPOSICION):]

        self.assertNotRegex(nuevo, r'--bg\s*:')
        self.assertNotRegex(nuevo, r'\bbody\s*\{[^}]*background')

class DetalleEnListadoTests(BaseUi):
    def test_el_scroll_tiene_region_enfocable_y_el_icono_conserva_el_enlace(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse('beneficios:inscripcion_listado'))
        detalle = reverse('beneficios:inscripcion_detalle', args=[self.validada_a.pk])
        self.assertContains(respuesta, 'class="tw beneficios-tabla-scroll" tabindex="0"')
        self.assertContains(respuesta, '<th scope="col">Acciones</th>', html=True)
        self.assertContains(respuesta, f'href="{detalle}" data-beneficios-enlace aria-label="Ver detalle"')
        self.assertContains(respuesta, '<svg class="beneficios-icono-lupa"')
        self.assertNotContains(respuesta, '>Ver detalle</a>')


class PantallasRelacionadasTests(BaseUi):
    def test_alta_detalle_y_reporte_conservan_su_maqueta_y_sus_datos(self):
        self.client.force_login(self.delegado)

        for url, marcador in (
            (reverse('beneficios:inscripcion_crear'), 'Registrar inscripción'),
            (reverse('beneficios:inscripcion_detalle', args=[self.validada_a.pk]),
             self.validada_a.folio_rsh),
            (reverse('beneficios:reporte'), 'Cifras del proceso por festividad'),
        ):
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                contenido = respuesta.content.decode()
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(marcador, contenido)
                # El estilo nuevo no se filtra fuera del listado.
                self.assertNotIn('beneficios-pantalla', contenido)
                self.assertNotIn('data-beneficios-panel', contenido)

    def test_reporte_muestra_indicadores_y_desgloses_sin_cambiar_el_alcance(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse('beneficios:reporte'))
        self.assertContains(respuesta, 'beneficios-reporte')
        self.assertContains(respuesta, 'class="br-indicador"', count=5)
        self.assertContains(respuesta, 'class="beneficios-hero"')
        self.assertContains(respuesta, 'class="beneficios-contexto"')
        self.assertContains(respuesta, 'class="beneficios-tabs"')
        self.assertContains(respuesta, '<a class="beneficios-tab" href="/beneficios/reportes/" aria-current="page">Reportes</a>', html=True)
        for titulo in ('Totales generales', 'Por delegación territorial',
                       'Por agrupación comunitaria', 'Por rango de edad', 'Por género'):
            self.assertContains(respuesta, titulo)
        self.assertNotContains(respuesta, 'name="delegacion"')
