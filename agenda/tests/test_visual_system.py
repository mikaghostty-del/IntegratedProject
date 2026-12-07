"""Approved palettes are a public stylesheet contract, independent of OS theme."""
import re
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import AnonymousUser
from django.template.loader import render_to_string
from django.test import RequestFactory, SimpleTestCase
from django.urls import reverse


class VisualSystemTests(SimpleTestCase):
    def test_approved_palettes_and_contrast(self):
        css = (Path(settings.BASE_DIR) / 'agenda/static/agenda/tema.css').read_text(encoding='utf-8')
        for theme, background, surface in (
            ('claro', '#F6F2EA', '#FFFDF9'),
            ('oscuro', '#1A1413', '#251D1C'),
        ):
            block = css.split(f':root[data-theme="{theme}"]{{', 1)[1].split('}', 1)[0]
            tokens = dict(re.findall(r'(--[\w-]+):\s*(#[\da-fA-F]{6})', block))
            with self.subTest(theme=theme):
                self.assertEqual(tokens['--bg'], background)
                self.assertEqual(tokens['--surface'], surface)
                for foreground, backdrop, minimum in (
                    ('--ink', '--bg', 4.5), ('--muted', '--surface', 4.5),
                    ('--accent', '--surface', 4.5), ('--accent-fg', '--action', 4.5),
                    ('--focus', '--surface', 3), ('--control-border', '--surface', 3),
                    ('--ok', '--ok-bg', 4.5), ('--bad', '--bad-bg', 4.5),
                    ('--warn', '--warn-bg', 4.5),
                ):
                    self.assertGreaterEqual(self.contrast(tokens[foreground], tokens[backdrop]), minimum,
                                            (theme, foreground, backdrop))

    @staticmethod
    def contrast(first, second):
        def luminance(color):
            channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in channels]
            return sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))
        light, dark = sorted((luminance(first), luminance(second)), reverse=True)
        return (light + .05) / (dark + .05)

    def test_templates_load_extracted_styles_without_style_blocks(self):
        for template, stylesheet in (
            ('base.html', 'base.css'), ('landing.html', 'landing.css'),
            ('cuentas/mi_cuenta.html', 'cuenta.css'), ('indicadores/metas_cargo.html', 'metas.css'),
        ):
            source = (Path(settings.BASE_DIR) / 'templates' / template).read_text(encoding='utf-8')
            with self.subTest(template=template):
                self.assertNotIn('<style>', source)
                self.assertIn(f"agenda/{stylesheet}", source)

    def test_rendered_pages_preserve_styles_and_account_action(self):
        request = RequestFactory().get('/')
        request.user = AnonymousUser()
        for template, stylesheet in (
            ('landing.html', 'landing.css'), ('cuentas/mi_cuenta.html', 'cuenta.css'),
            ('indicadores/metas_cargo.html', 'metas.css'),
        ):
            with self.subTest(template=template):
                html = render_to_string(template, request=request)
                self.assertIn(f'agenda/{stylesheet}', html)
                self.assertIn('agenda/tema.css', html)
                self.assertNotIn('<style>', html)
                if template == 'cuentas/mi_cuenta.html':
                    self.assertIn(reverse('cuentas:cambiar_contrasena'), html)
                    self.assertIn('name="csrfmiddlewaretoken"', html)

    def test_semantic_actions_are_not_replaced_by_theme_overrides(self):
        root = Path(settings.BASE_DIR) / 'agenda/static/agenda'
        theme = (root / 'tema.css').read_text(encoding='utf-8')
        base = (root / 'base.css').read_text(encoding='utf-8')
        self.assertNotIn('.btn', theme)
        self.assertNotIn('.swal', theme)
        self.assertIn('.btn.ok{background:var(--ok-action)', base)
        self.assertIn('.btn.bad{background:var(--bad-action)', base)
        agenda = (root / 'agenda.css').read_text(encoding='utf-8')
        self.assertEqual(agenda.count('.pg-head{'), 1)
        self.assertEqual(agenda.count('.persona{'), 1)
        self.assertNotIn('#DBEAFE', agenda)

    def test_landing_hero_focus_overrides_brand_white_with_theme_contrast(self):
        root = Path(settings.BASE_DIR) / 'agenda/static/agenda'
        landing = (root / 'landing.css').read_text(encoding='utf-8')
        # The transparent landing hero must override base's white brand outline.
        self.assertIn('.hero :focus-visible{outline-color:var(--focus)}', landing)
        theme_css = (root / 'tema.css').read_text(encoding='utf-8')
        for theme in ('claro', 'oscuro'):
            block = theme_css.split(f':root[data-theme="{theme}"]{{', 1)[1].split('}', 1)[0]
            tokens = dict(re.findall(r'(--[\w-]+):\s*(#[\da-fA-F]{6})', block))
            with self.subTest(theme=theme):
                self.assertGreaterEqual(self.contrast(tokens['--focus'], tokens['--bg']), 3)
        html = render_to_string('landing.html')
        self.assertLess(html.index('agenda/base.css'), html.index('agenda/landing.css'))

    def test_public_login_loads_shared_theme(self):
        response = self.client.get(reverse('cuentas:login'))
        self.assertContains(response, 'agenda/tema.css')
        self.assertContains(response, 'agenda/base.css')
        self.assertContains(response, 'data-tema-toggle', count=1)
        self.assertContains(response, 'data-tema-icon="oscuro"')
