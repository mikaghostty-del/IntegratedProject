"""La UI de Beneficios no modifica el sidebar ni la barra superior original."""

from pathlib import Path

from django.test import SimpleTestCase
from django.urls import reverse

from actividades.tests.base import BaseActividades

RAIZ = Path(__file__).resolve().parents[2]
URL_LISTADO = reverse('beneficios:inscripcion_listado')


class CabeceraOriginalTests(BaseActividades):
    def test_delegado_conserva_la_barra_y_el_menu_originales(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(URL_LISTADO)
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode()
        # El buscador decorativo (no funcionaba) se retiró de la barra superior.
        self.assertNotIn('Buscar actividad, funcionario, meta...', html)
        self.assertNotIn('Ctrl + K', html)
        self.assertNotIn('header-search-bar', html)
        self.assertIn('class="header-periodo-pill"', html)
        self.assertNotIn('header-search-form', html)
        self.assertNotIn('me-identidad', html)
        for identificador in ('delegado-sidebar', 'delegado-menu-btn',
                              'delegado-menu-cerrar', 'delegado-menu-capa',
                              'delegado-cuenta-movil'):
            with self.subTest(identificador=identificador):
                self.assertIn(f'id="{identificador}"', html)
        self.assertIn('beneficios-pantalla', html)

    def test_los_cuatro_roles_conservan_sus_controles_de_cuenta(self):
        for actor in (self.administrador, self.coordinador,
                      self.delegado, self.funcionario):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.get(URL_LISTADO)
                self.assertEqual(respuesta.status_code, 200)
                html = respuesta.content.decode()
                inicio = html.index('<div class="me">')
                cuenta = html[inicio:html.index('</form>', inicio)]
                self.assertEqual(html.count('data-tema-toggle'), 1)
                self.assertEqual(html.count('campana-boton'), 1)
                self.assertIn(f'<span>{actor.get_full_name()}</span>', cuenta)
                self.assertIn(f'<span class="rolepill">{actor.rol}</span>', cuenta)
                self.assertIn(f'href="{reverse("cuentas:mi_cuenta")}"', cuenta)
                self.assertIn(f'action="{reverse("cuentas:salir")}"', cuenta)
                self.assertIn('method="post"', cuenta)
                self.assertIn('name="csrfmiddlewaretoken"', cuenta)
                self.assertNotIn('me-identidad', cuenta)


class EstilosCabeceraOriginalTests(SimpleTestCase):
    def test_no_se_carga_ni_conserva_la_hoja_del_rediseno_descartado(self):
        base = (RAIZ / 'templates/base.html').read_text(encoding='utf-8')
        self.assertNotIn('agenda/cabecera.css', base)
        self.assertFalse((RAIZ / 'agenda/static/agenda/cabecera.css').exists())

    def test_beneficios_no_redefine_sidebar_ni_navbar(self):
        css = (RAIZ / 'beneficios/static/beneficios/beneficios.css').read_text(
            encoding='utf-8')
        for selector in ('.delegado-sidebar', '.delegado-header', '.header-search-bar',
                         '.me-identidad', '.nav .me'):
            with self.subTest(selector=selector):
                self.assertNotIn(selector, css)
