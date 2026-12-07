"""Contratos HTTP de la composición compacta, sin duplicar pruebas de métricas."""
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

from django.test import override_settings

from actividades.tests.base import BaseActividades
from indicadores.models import Periodo


class Controles(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.forms = []
        self.selects = {}
        self.actual = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form' and attrs.get('method', '').lower() == 'get':
            self.forms.append(attrs)
        if tag == 'select':
            self.actual = attrs.get('name')
            self.selects[self.actual] = []
        if tag == 'option' and self.actual and 'selected' in attrs:
            self.selects[self.actual].append(attrs.get('value'))

    def handle_endtag(self, tag):
        if tag == 'select':
            self.actual = None


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ResumenUITests(BaseActividades):
    def test_barra_unica_y_composicion_accesible(self):
        anterior = Periodo.objects.create(
            nombre='Anterior', fecha_inicio=date(2026, 7, 1),
            fecha_fin=date(2026, 9, 30), abierto=False)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            for ruta in ('/agenda/delegaciones/', f'/agenda/delegaciones/{self.delegacion.pk}/'):
                with self.subTest(rol=usuario.rol, ruta=ruta):
                    respuesta = self.client.get(ruta, {
                        'periodo': anterior.pk, 'orden': 'total', 'direccion': 'desc'})
                    self.assertEqual(respuesta.status_code, 200)
                    html = respuesta.content.decode()
                    controles = Controles(html)
                    self.assertEqual(len(controles.forms), 1)
                    self.assertEqual(controles.selects, {
                        'periodo': [str(anterior.pk)], 'orden': ['total'], 'direccion': ['desc']})
                    self.assertContains(respuesta, '>Aplicar</button>', count=1)
                    self.assertContains(respuesta, '<h1>', count=1)
                    self.assertContains(respuesta, 'agenda/resumenes.css?v=resumenes-v3')
                    self.assertContains(respuesta, '<details class="resumen-calculo">')
                    self.assertContains(respuesta, '<summary>Cómo se calcula</summary>')
                    self.assertContains(respuesta, 'Período cerrado')
                    self.assertContains(respuesta, 'estados actuales de evidencia, no decisiones históricas')
                    for obsoleto in ('>Consultar</button>', '>Ordenar</button>', 'class="note"',
                                     'class="card center"', 'class="meter"'):
                        self.assertNotContains(respuesta, obsoleto)
                    if ruta != '/agenda/delegaciones/':
                        self.assertContains(respuesta, 'role="region" aria-label="Conteos por funcionario" tabindex="0"')
                        self.assertContains(respuesta, '<th scope="col">', count=9)
                        self.assertContains(respuesta, f'data-persona="{self.funcionario.pk}"')
                    else:
                        self.assertContains(respuesta, 'Ver detalle')
                        for etiqueta in ('Aprobadas', 'En revisión', 'Rechazadas', 'Sin evidencia'):
                            self.assertContains(respuesta, f'<dt>{etiqueta}</dt>')

    def test_css_contratos_semanticos(self):
        css = (Path(__file__).parent.parent / 'static/agenda/resumenes.css').read_text()
        self.assertRegex(css, r'\.resumenes\s*\{[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s*;')
        self.assertRegex(css, r'\.resumenes\s*>\s*\*\s*\{[^}]*min-width:\s*0\s*;')
        for regla in ('overflow-x: auto', 'min-height: 44px', ':focus-visible',
                      'prefers-reduced-motion: reduce', 'transition: none',
                      'text-align: right', 'word-break: normal', 'var(--surface)',
                      'var(--ink)', 'var(--line)'):
            self.assertIn(regla, css)
        for obsoleto in ('gradient(', 'opacity:'):
            self.assertNotIn(obsoleto, css)
        self.assertNotRegex(css, r'(?:\{|;)\s*transform\s*:')
