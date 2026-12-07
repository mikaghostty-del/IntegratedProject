"""Contratos renderizados; la geometría final requiere navegador."""
from pathlib import Path
import re

from django.test import TestCase, override_settings
from django.urls import reverse
from . import test_gestion_acotada as fixtures


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GestionPresentacionTests(TestCase):
    crear_cuenta = fixtures.GestionAcotadaTests.__dict__["crear_cuenta"]
    setUpTestData = classmethod(fixtures.GestionAcotadaTests.setUpTestData.__func__)

    def test_presentacion_y_confirmacion_en_ambos_ambitos(self):
        for scope, actor, usuario in (("delegados", self.coordinador, self.delegado),
                                      ("funcionarios", self.delegado, self.funcionario)):
            # The preceding roundtrip revokes the delegate's old session version.
            actor.refresh_from_db()
            self.client.force_login(actor)
            lista = reverse(f"cuentas:{scope}_list")
            for activa, accion, color in ((True, "Desactivar", "bad"), (False, "Activar", "ok")):
                with self.subTest(scope=scope, activa=activa):
                    pagina = self.client.get(lista, {"q": usuario.email})
                    self.assertEqual(pagina.status_code, 200)
                    html = pagina.content.decode()
                    for texto in ('class="gestion-cuentas"', 'cuentas/gestion.css?v=gestion-cuentas-1',
                                  'class="gestion-busqueda"', 'class="gestion-campo"',
                                  '<td><div class="gestion-acciones">',
                                  f'class="btn gestion-estado {color}"',
                                  f'aria-label="{accion} {usuario.email}"',
                                  f'popovertarget="conf-{usuario.pk}"',
                                  f'class="btn {color}">{accion} {usuario.email}</button>',
                                  f'href="{reverse(f"cuentas:{scope}_editar", kwargs={"pk": usuario.pk})}"',
                                  'name="csrfmiddlewaretoken"', '>Cancelar</button>',
                                  'Activa</span>' if activa else 'Inactiva</span>'):
                        self.assertIn(texto, html)
                    self.assertNotIn('<td class="acts">', html)
                    self.assertEqual(html.count(f'id="conf-{usuario.pk}"'), 1)
                    url = reverse(f"cuentas:{scope}_{accion.lower()}", kwargs={"pk": usuario.pk})
                    self.assertIn(f'<form method="post" action="{url}">', html)
                    # Only CSRF is submitted by this confirmation; no nested forms.
                    formulario = re.search(rf'<dialog id="conf-{usuario.pk}".*?</dialog>', html, re.S).group()
                    self.assertEqual(formulario.count('<form '), 1)
                    self.assertEqual(re.findall(r'name="([^"]+)"', formulario), ['csrfmiddlewaretoken'])
                    respuesta = self.client.post(url)
                    self.assertRedirects(respuesta, lista, fetch_redirect_response=False)
                    siguiente = self.client.get(lista, {"q": usuario.email})
                    self.assertEqual(siguiente.context['page_obj'][0].is_active, not activa)

    def test_css_local_consumidor_de_tokens(self):
        css = (Path(__file__).resolve().parents[1] / 'static/cuentas/gestion.css').read_text()
        self.assertNotRegex(css, r'#[0-9a-fA-F]{3,8}\b|rgba?\(')
        for token in ('surface', 'bg', 'bad', 'bad-bg', 'ok', 'ok-bg', 'focus'):
            self.assertIn(f'var(--{token})', css)
        for contrato in ('min-width:0', 'overflow-x:auto', 'min-height:44px', ':focus-visible', '@media'):
            self.assertIn(contrato, css)
        for selector in re.findall(r'([^{}]+)\{', css):
            if not selector.strip().startswith('@'):
                self.assertTrue(all('.gestion-cuentas' in s for s in selector.split(',')), selector)
