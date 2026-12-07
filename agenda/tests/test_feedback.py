"""Public rendering contract for shared feedback; native focus needs browser proof."""
from pathlib import Path

from django.contrib.messages import constants
from django.contrib.messages.storage.base import Message
from django.template.loader import render_to_string
from django.test import SimpleTestCase, RequestFactory
from django.middleware.csrf import get_token


class FeedbackTests(SimpleTestCase):
    def test_messages_are_persistent_nonmodal_and_escaped(self):
        messages = [Message(level, '<script>unsafe</script>') for level in (
            constants.SUCCESS, constants.INFO, constants.WARNING, constants.ERROR,
            constants.DEBUG, 99)]
        html = render_to_string('base.html', {'messages': messages})
        self.assertNotIn('<dialog', html)
        self.assertEqual(html.count('role="status"'), 1)
        self.assertEqual(html.count('role="alert"'), 1)
        self.assertNotIn('aria-live=', html)
        self.assertEqual(html.count('aria-label="Cerrar aviso"'), 6)
        self.assertEqual(html.count('type="button" data-feedback-close'), 6)
        self.assertEqual(html.count('&lt;script&gt;unsafe&lt;/script&gt;'), 6)
        self.assertEqual(html.count('class="swal swal-info"'), 3)
        for kind in ('success', 'warning', 'error'):
            self.assertIn(f'class="swal swal-{kind}"', html)
        css = Path('agenda/static/agenda/base.css').read_text(encoding='utf-8')
        self.assertNotIn('swal-salir', css)
        self.assertNotIn('animation:', css)
        self.assertIn('.swal-ok', css)

    def test_confirmation_preserves_post_and_safe_cancel(self):
        request = RequestFactory().get('/')
        get_token(request)
        html = render_to_string('includes/_confirmar_desactivar.html', {
            'id': 7, 'nombre': '<Nombre>', 'url': '/estado/7/',
            'accion': 'desactivar', 'clase': 'bad',
            'campo1': 'accion', 'valor1': 'cerrar',
            'campo2': 'periodo', 'valor2': '7',
        }, request=request)
        self.assertIn('<dialog id="conf-7" popover="manual"', html)
        self.assertIn('aria-labelledby="conf-7-title"', html)
        self.assertIn('aria-describedby="conf-7-description"', html)
        self.assertIn('method="post" action="/estado/7/"', html)
        self.assertIn('name="csrfmiddlewaretoken"', html)
        self.assertIn('name="accion" value="cerrar"', html)
        self.assertIn('name="periodo" value="7"', html)
        self.assertIn('autofocus', html)
        self.assertIn('type="button"', html)
        self.assertIn('popovertargetaction="hide">Cancelar', html)
        self.assertIn('Desactivar &lt;Nombre&gt;', html)
        self.assertIn('¿Estás seguro?', html)
        self.assertNotIn('<style>', html)
        self.assertNotIn('style=', html)
