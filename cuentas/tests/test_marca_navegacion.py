"""Brand assets and delegate sidebar presentation contracts."""
from html.parser import HTMLParser
from types import SimpleNamespace

from django.contrib.staticfiles import finders
from django.template.loader import render_to_string
from django.test import SimpleTestCase, RequestFactory
from django.urls import reverse


class CommunityLink(HTMLParser):
    def __init__(self, href):
        super().__init__()
        self.href = href
        self.inside = False
        self.has_svg = False

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.inside = dict(attrs).get('href') == self.href
        if tag == 'svg' and self.inside:
            self.has_svg = True

    def handle_endtag(self, tag):
        if tag == 'a':
            self.inside = False


class NavigationBrandTests(SimpleTestCase):
    def test_delegate_sidebar_has_no_pending_badge(self):
        for context in ({'conteos': {'pendientes': 3}}, {'mesa': {'cantidad': 2}}):
            with self.subTest(context=context):
                html = render_to_string('includes/delegado_destinos.html', context)
                self.assertNotIn('sidebar-badge', html)
                self.assertIn(reverse('actividades:cola_validacion'), html)
                self.assertIn('Revisión', html)

    def test_community_destination_has_svg(self):
        html = render_to_string('includes/delegado_destinos.html')
        link = CommunityLink(reverse('organizacion:comunitaria_list'))
        link.feed(html)
        self.assertTrue(link.has_svg)
        self.assertIn('Organizaciones comunitarias', html)

    def test_header_uses_supplied_brand_for_every_role(self):
        for role in ('Delegado', 'Administrador', 'Coordinador', 'Funcionario', ''):
            with self.subTest(role=role):
                request = RequestFactory().get('/')
                request.user = SimpleNamespace(is_authenticated=bool(role), rol=role)
                # Brand-only unit test: supply display context instead of querying periods.
                html = render_to_string('base.html', {
                    'periodo': SimpleNamespace(nombre='Trimestre de prueba'),
                }, request=request)
                if role == 'Delegado':
                    self.assertIn('Trimestre de prueba', html)
                self.assertIn('class="sgr-brand-logo"', html)
                self.assertIn('Sistema de Gestión de Requerimientos', html)
                self.assertIn('stroke="#B81428"', html)
                if role:
                    self.assertIn(reverse('cuentas:inicio'), html)
                    self.assertIn(reverse('cuentas:mi_cuenta'), html)
                else:
                    self.assertIn(reverse('cuentas:login'), html)

    def test_brand_text_is_independent_from_svg(self):
        html = render_to_string('includes/_marca.html')
        self.assertIn('class="sgr-brand-copy"', html)
        self.assertIn('<strong>SGR</strong>', html)
        self.assertNotIn('<text ', html)
        self.assertIn('Sistema de Gestión de Requerimientos', html)

    def test_standalone_logo_has_no_wordmark(self):
        import xml.etree.ElementTree as ET
        path = finders.find('agenda/brand/escudo.svg')
        self.assertIsNotNone(path)
        root = ET.parse(path).getroot()
        self.assertEqual(len(root.findall('.//{http://www.w3.org/2000/svg}path')), 3)
        self.assertEqual(root.findall('.//{http://www.w3.org/2000/svg}text'), [])

    def test_login_exposes_svg_favicon(self):
        response = self.client.get(reverse('cuentas:login'))
        self.assertContains(response, 'rel="icon" type="image/svg+xml"')
        self.assertContains(response, '/static/agenda/brand/favicon.svg')
        self.assertIsNotNone(finders.find('agenda/brand/favicon.svg'))
