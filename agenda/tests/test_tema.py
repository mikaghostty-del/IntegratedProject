"""Selector de tema Claro/Oscuro: el oscuro define sus propias variables y el navbar muestra el selector."""
from pathlib import Path
import re

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.contrib.staticfiles import finders
from django.contrib.staticfiles.views import serve
from django.templatetags.static import static
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol

CSS = Path(settings.BASE_DIR) / 'agenda' / 'static' / 'agenda' / 'tema.css'
VARIABLES = ('--bg', '--surface', '--ink', '--muted', '--line', '--accent', '--accent-fg',
             '--nav', '--nav-2', '--soft', '--ok', '--warn', '--bad')


class TemaIconTests(SimpleTestCase):
    def test_public_pages_render_accessible_theme_icons(self):
        from html.parser import HTMLParser

        class SelectorParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.buttons = []
                self.current = None

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == 'button' and 'data-tema-toggle' in attrs:
                    self.current = {'attrs': attrs, 'icons': [], 'text': ''}
                    self.buttons.append(self.current)
                elif tag == 'svg' and self.current is not None:
                    self.current['icons'].append(attrs)

            def handle_data(self, data):
                if self.current is not None:
                    self.current['text'] += data.strip()

            def handle_endtag(self, tag):
                if tag == 'button':
                    self.current = None

        for url in ('/', reverse('cuentas:login')):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                parser = SelectorParser()
                parser.feed(response.content.decode())
                self.assertEqual(len(parser.buttons), 1)
                button = parser.buttons[0]
                self.assertEqual(button['attrs']['type'], 'button')
                self.assertEqual(button['attrs']['aria-label'], 'Modo oscuro')
                self.assertEqual(button['attrs']['title'], 'Tema claro. Cambiar a oscuro')
                self.assertEqual(button['attrs']['aria-pressed'], 'false')
                self.assertEqual(button['text'], '')
                self.assertEqual(len(button['icons']), 2)
                self.assertEqual([icon['data-tema-icon'] for icon in button['icons']], ['claro', 'oscuro'])
                for icon in button['icons']:
                    self.assertEqual(icon['aria-hidden'], 'true')
                    self.assertEqual(icon['focusable'], 'false')
                self.assertContains(response, 'agenda/tema.js')


class TemaToggleTests(SimpleTestCase):
    def test_toggle_behavior_through_dom_events(self):
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            self.skipTest('Node.js is unavailable for DOM event contract tests')
        result = subprocess.run(
            [node, '--test', 'agenda/tests/test_tema_ui.cjs'], cwd=settings.BASE_DIR,
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, '')

    def test_styles_display_only_the_active_icon(self):
        css = (Path(settings.BASE_DIR) / 'agenda/static/agenda/base.css').read_text(encoding='utf-8')
        for rule in (
            '[data-tema-icon="oscuro"]{display:none}',
            ':root[data-theme="oscuro"] [data-tema-icon="claro"]{display:none}',
            ':root[data-theme="oscuro"] [data-tema-icon="oscuro"]{display:block}',
        ):
            self.assertIn(rule, css)


class TemaCssTests(SimpleTestCase):
    def test_oscuro_define_todas_las_variables_sin_depender_del_sistema(self):
        css = CSS.read_text(encoding='utf-8')
        inicio = css.index(':root[data-theme="oscuro"]{')
        bloque = css[inicio:css.index('}', inicio)]
        for variable in VARIABLES:
            with self.subTest(variable=variable):
                self.assertIn(f'{variable}:', bloque)
        self.assertIn('color-scheme:dark', bloque)

    def test_claro_y_oscuro_definen_las_mismas_variables(self):
        css = CSS.read_text(encoding='utf-8')
        for tema in ('claro', 'oscuro'):
            inicio = css.index(f':root[data-theme="{tema}"]{{')
            bloque = css[inicio:css.index('}', inicio)]
            for variable in VARIABLES:
                with self.subTest(tema=tema, variable=variable):
                    self.assertIn(f'{variable}:', bloque)

    def test_preferencia_del_sistema_solo_aplica_sin_tema_elegido(self):
        ruta = finders.find('agenda/tema.css')
        self.assertIsNotNone(ruta, 'El CSS de tema debe ser un recurso estático localizable.')
        base = Path(ruta).read_text(encoding='utf-8')
        self.assertIn(':root:not([data-theme]){', base)
        self.assertNotIn('data-theme="light"', base)

    def test_base_carga_estilos_globales_antes_del_tema_y_del_modulo(self):
        request = RequestFactory().get('/')
        request.user = AnonymousUser()
        html = render_to_string('agenda/base_agenda.html', request=request)
        enlaces = [f'href="{static(nombre)}' for nombre in (
            'agenda/base.css', 'agenda/tema.css', 'agenda/agenda.css')]
        for enlace in enlaces:
            self.assertIn(enlace, html)
        self.assertLess(html.index(enlaces[0]), html.index(enlaces[1]))
        self.assertLess(html.index(enlaces[1]), html.index(enlaces[2]))
        self.assertNotIn('<style>', html)

    @override_settings(DEBUG=True)
    def test_componentes_compartidos_tienen_una_definicion_canonica(self):
        respuesta = serve(RequestFactory().get('/static/agenda/agenda.css'), 'agenda/agenda.css')
        try:
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta['Content-Type'].split(';')[0], 'text/css')
            css = b''.join(respuesta.streaming_content).decode('utf-8')
            # Count final definitions across the shared stylesheets actually served.
            for nombre in ('agenda/base.css', 'agenda/tema.css'):
                compartida = serve(RequestFactory().get(f'/static/{nombre}'), nombre)
                try:
                    self.assertEqual(compartida.status_code, 200)
                    self.assertEqual(compartida['Content-Type'].split(';')[0], 'text/css')
                    css += '\n' + b''.join(compartida.streaming_content).decode('utf-8')
                finally:
                    compartida.close()
            css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
            selectores = re.findall(r'([^{}]+)\{', css)
            selectores = [selector.strip() for selector in selectores]
            componentes = (
                '.pg-head', '.pg-head h1', '.pg-sub', '.pg-actions', '.volver',
                '.volver:hover', '.stack', '.center', '.split', '.sep', '.mini',
                '.num-ok', '.num-bad', '.num-warn', '.pills', '.pill', '.pill:hover',
                '.pill.on', '.avatar', '.avatar.lg', '.avatar.sm', '.meter',
                '.meter svg', '.meter .num', '.meter .num b', '.meter .num span',
                '.meter circle.arco', '.cum', '.cum .track', '.cum .fill', '.fill.v',
                '.fill.a', '.fill.r', '.cum .txt', '.cum .txt b', 'td.r,th.r',
                '.cargo-pond', '.persona', '.persona .id', '.persona .id b',
                '.persona .id span', '.persona .linea', '.zona', '.zona:hover',
                '.zona.off', '.resumen', '.resumen h2', '.resumen .big', '.resumen .lab',
            )
            for selector in componentes:
                with self.subTest(selector=selector):
                    self.assertEqual(selectores.count(selector), 1)
            self.assertEqual(selectores.count('.grid.g-4-1'), 2)
            # `agenda.css` define el breakpoint canónico del layout una sola vez.
            # `base.css` suma el suyo para el encabezado global, que también se sirve
            # fuera de la agenda, así que no se cuenta en el total compartido.
            agenda_css = Path(finders.find('agenda/agenda.css')).read_text(encoding='utf-8')
            self.assertEqual(len(re.findall(r'@media\s*\(max-width:900px\)', agenda_css)), 1)
            self.assertLessEqual(len(re.findall(r'@media\s*\(max-width:900px\)', css)), 2)
            self.assertIn('.periodo-filtro{align-items:flex-end}', css)
            self.assertIn('.perfil-actividades .btn:hover{box-shadow:0 0 0 1px var(--accent)}', css)
        finally:
            respuesta.close()

    @override_settings(DEBUG=True)
    def test_css_global_se_sirve_como_archivo_estatico(self):
        request = RequestFactory().get('/static/agenda/base.css')
        respuesta = serve(request, 'agenda/base.css')
        try:
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta['Content-Type'].split(';')[0], 'text/css')
            contenido = b''.join(respuesta.streaming_content).decode('utf-8')
            self.assertIn("--f-body:'Inter'", contenido)
            self.assertIn('.btn.ok{', contenido)
            self.assertIn('.btn.bad{', contenido)
        finally:
            respuesta.close()


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TemaNavbarTests(TestCase):
    def test_selector_visible_en_la_pagina_publica_y_en_cada_rol(self):
        self.assertContains(self.client.get(reverse('cuentas:login')), 'data-tema-toggle', count=1)
        for rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
            usuario = Usuario.objects.create_user(
                f'{rol.lower()}@example.com', 'Prueba!Segura-73', first_name='Ana', last_name='Pérez', rol=rol)
            with self.subTest(rol=rol):
                self.client.force_login(usuario)
                respuesta = self.client.get(reverse('cuentas:inicio'), follow=True)
                self.assertContains(respuesta, 'data-tema-toggle', count=1)
                self.assertContains(respuesta, 'data-tema-icon="claro"')
                self.assertContains(respuesta, 'data-tema-icon="oscuro"')
