"""Cabecera compacta y menú móvil de la mesa de delegación (<=760px).

Contratos renderizados y de hoja de estilos; la geometría final y el
comportamiento en navegador se validan con inspección visual.
"""
import re
from pathlib import Path

from django.urls import reverse

from actividades.tests.base import BaseActividades

RAIZ = Path(__file__).resolve().parents[2]
CSS = RAIZ / 'agenda/static/agenda/delegado.css'
JS = RAIZ / 'agenda/static/agenda/delegado.js'
MOVIL = '@media (max-width: 760px)'
ESCRITORIO = '@media (min-width: 761px)'
ANGOSTO = '@media (max-width: 360px)'


def bloque(css, encabezado):
    """Devuelve el bloque @media completo, con llaves balanceadas."""
    inicio = css.index(encabezado)
    apertura = css.index('{', inicio)
    profundidad = 0
    for pos in range(apertura, len(css)):
        if css[pos] == '{':
            profundidad += 1
        elif css[pos] == '}':
            profundidad -= 1
            if profundidad == 0:
                return css[inicio:pos + 1]
    raise AssertionError('Bloque sin cierre: %s' % encabezado)


class HeaderMovilTests(BaseActividades):
    def render(self):
        self.client.force_login(self.delegado)
        return self.client.get(reverse('cuentas:inicio'), follow=True)

    def test_disparador_movil_etiquetado_y_asociado_al_cajon(self):
        html = self.render().content.decode()
        boton = re.search(r'<button[^>]*id="delegado-menu-btn".*?</button>', html, re.S).group()
        self.assertIn('type="button"', boton)
        self.assertIn('aria-expanded="false"', boton)
        self.assertIn('aria-controls="delegado-sidebar"', boton)
        self.assertIn('Abrir menú de navegación', boton)
        self.assertIn('delegado-menu-btn-rotulo">Menú</span>', boton)
        self.assertIn('id="delegado-sidebar"', html)
        self.assertIn('id="delegado-menu-cerrar"', html)
        self.assertIn('Cerrar menú de navegación', html)
        self.assertIn('id="delegado-menu-capa"', html)
        self.assertIn('id="delegado-cuenta-movil"', html)
        css = CSS.read_text()
        self.assertRegex(css, r'\.delegado-menu-btn\s*\{[^}]*min-width: 44px')
        self.assertRegex(css, r'\.delegado-menu-btn\s*\{[^}]*min-height: 44px')

    def test_cabecera_compacta_de_una_linea(self):
        css = CSS.read_text()
        movil = bloque(css, MOVIL)
        self.assertRegex(movil, r'\.delegado-header\s*\{[^}]*position: sticky')
        self.assertRegex(movil, r'\.delegado-header-main\s*\{[^}]*min-height: 44px')
        self.assertRegex(movil, r'\.delegado-header-main\s*\{[^}]*flex-wrap: nowrap')
        self.assertRegex(movil, r'\.header-search-bar\s*\{[^}]*width: 44px')
        self.assertRegex(
            movil, r'\.header-search-bar \.search-placeholder[^{]*\{[^}]*display: none')
        self.assertRegex(movil, r'\.header-periodo-pill[^{]*\{[^}]*max-width:')
        escritorio = css.split(MOVIL)[0]
        self.assertRegex(escritorio, r'\.delegado-header-main\s*\{[^}]*flex-wrap: wrap')

    def test_cabecera_de_una_linea_en_pantallas_angostas(self):
        """La hoja impide que la cabecera se parta en 320px.

        Sólo fija el contrato de la hoja (contenedores sin wrap y píldora
        que cede ancho): el alto real de la cabecera se verifica en navegador.
        """
        movil = bloque(CSS.read_text(), MOVIL)
        self.assertRegex(movil, r'\.delegado-header \.me\s*\{[^}]*flex-wrap: nowrap')
        self.assertRegex(movil, r'\.delegado-header \.me\s*\{[^}]*flex: 0 0 auto')
        self.assertRegex(movil, r'\.header-right\s*\{[^}]*flex-wrap: nowrap')
        self.assertRegex(movil, r'\.header-periodo-pill[^{]*\{[^}]*min-width: 0')
        self.assertNotRegex(movil, r'\.delegado-header \.me\s*\{[^}]*flex-wrap: wrap')

    def test_angosto_conserva_disparador_y_periodo_accesibles(self):
        css = CSS.read_text()
        angosto = bloque(css, ANGOSTO)
        self.assertRegex(angosto, r'\.delegado-menu-btn\s*\{[^}]*padding: 0')
        self.assertRegex(angosto, r'\.delegado-menu-btn-rotulo\s*\{[^}]*display: none')
        # El período nunca se oculta: cede ancho y trunca su texto.
        for fragmento in (bloque(css, MOVIL), angosto):
            with self.subTest(bloque=fragmento.splitlines()[0]):
                self.assertNotRegex(
                    fragmento, r'\.header-periodo-pill[^{]*\{[^}]*display: none')
                self.assertNotRegex(
                    fragmento, r'\.header-periodo-pill \.periodo-texto[^{]*\{[^}]*display: none')
        html = self.render().content.decode()
        boton = re.search(r'<button[^>]*id="delegado-menu-btn".*?</button>', html, re.S).group()
        # El rótulo se oculta sólo por hoja; su nombre accesible permanece.
        self.assertIn('aria-label="Abrir menú de navegación"', boton)
        self.assertIn('delegado-menu-btn-rotulo">Menú</span>', boton)
        self.assertIn('class="header-periodo-pill" title="Período actual de gestión"', html)

    def test_cajon_fuera_del_flujo_desplazable_con_javascript(self):
        movil = bloque(CSS.read_text(), MOVIL)
        self.assertRegex(
            movil, r'html\.delegado-js [^{]*\.delegado-sidebar[^{]*\{[^}]*position: fixed')
        self.assertRegex(
            movil, r'html\.delegado-js [^{]*\.delegado-sidebar[^{]*\{[^}]*overflow-y: auto')
        self.assertRegex(
            movil, r'html\.delegado-js [^{]*\.delegado-sidebar[^{]*\{[^}]*visibility: hidden')
        self.assertIn('translateX(-100%)', movil)
        self.assertRegex(
            movil, r'delegado-menu-abierto \.delegado-sidebar[^{]*\{[^}]*translateX\(0\)')
        self.assertRegex(
            movil, r'delegado-menu-abierto \.delegado-sidebar[^{]*\{[^}]*visibility: visible')

    def test_sin_javascript_la_navegacion_sigue_visible_y_usable(self):
        html = self.render().content.decode()
        # La clase que sólo activa el cajón se marca antes de pintar el menú.
        self.assertLess(html.index("classList.add('delegado-js')"),
                        html.index('id="delegado-sidebar"'))
        css = CSS.read_text()
        base = css.split(MOVIL)[0]
        self.assertRegex(base, r'\.delegado-menu-btn[^{]*\{\s*display: none')
        movil = bloque(css, MOVIL)
        self.assertRegex(
            movil, r'\.delegado-shell \.delegado-sidebar\s*\{[^}]*position: static')
        self.assertRegex(movil, r'\.delegado-sidebar[^{]*\{[^}]*overflow-x: hidden')

    def test_escritorio_conserva_riel_y_preferencia_colapsada(self):
        css = CSS.read_text()
        riel = bloque(css, ESCRITORIO)
        self.assertIn('--sidebar-w: 68px', riel)
        self.assertIn('delegado-collapsed .delegado-sidebar:hover', riel)
        movil = bloque(css, MOVIL)
        self.assertNotIn('--sidebar-w: 68px', movil)
        html = self.render().content.decode()
        self.assertIn('id="sidebar-collapse-btn"', html)
        self.assertIn('Destinos principales, lateral', html)

    def test_respeta_movimiento_reducido(self):
        self.assertRegex(CSS.read_text(),
                         r'@media \(prefers-reduced-motion: reduce\)[^{]*\{[^}]*transition: none')

    def test_controles_de_cuenta_y_periodo_siguen_accesibles(self):
        html = self.render().content.decode()
        # El buscador decorativo de la cabecera se retiró: no funcionaba.
        self.assertNotIn('aria-label="Buscar en el sistema"', html)
        for fragmento in (
            'class="periodo-texto"', 'class="header-periodo-pill"',
            'data-tema-toggle', 'campana-boton', 'class="campana"',
            'href="%s"' % reverse('cuentas:mi_cuenta'),
            'action="%s"' % reverse('cuentas:salir'),
            'name="csrfmiddlewaretoken"',
        ):
            with self.subTest(fragmento=fragmento):
                self.assertIn(fragmento, html)
        self.assertIn(reverse('cuentas:inicio'), html)

    def test_assets_propios_versionados_para_invalidar_cache(self):
        html = self.render().content.decode()
        # Al cambiar la hoja o el comportamiento móvil se sube esta versión
        # junto con docs/mesa-delegado-navegacion.md.
        self.assertIn('agenda/delegado.css?v=delegado-movil-2', html)
        self.assertIn('agenda/delegado.js?v=delegado-movil-2', html)
