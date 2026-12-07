"""Presentación del detalle mediante HTTP y base efímera."""
from html.parser import HTMLParser
from django.test import override_settings
from .test_solicitudes import SolicitudesTests


class Formularios(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.forms = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == 'form':
            self.forms.append(dict(attrs))


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class DetalleDisenoTests(SolicitudesTests):
    def test_agrupacion_anclas_y_mensaje_unico(self):
        url = self.nueva()
        r = self.client.get(url)
        self.assertContains(r, 'Solicitud ingresada en el Tubo. Todavía no suma a las metas.', count=1)
        for texto in ('<h1>', 'Contacto y territorio', 'Compromiso municipal',
                      'id="actualizar-avance"', 'id="historial-seguimiento"',
                      'solicitud-detalle.css'):
            self.assertContains(r, texto)

    def test_contrato_formularios_por_rol(self):
        url = self.nueva()
        for usuario, acciones in ((self.funcionario, ('estado/', 'foto/')),
                                  (self.delegado, ('estado/', 'reasignar/'))):
            self.client.force_login(usuario)
            r = self.client.get(url)
            forms = [f for f in Formularios(r.content.decode()).forms
                     if f.get('action', '').startswith(url)]
            self.assertEqual({f['action'] for f in forms}, {url + a for a in acciones})
            self.assertTrue(all(f['method'] == 'post' for f in forms))
            self.assertContains(r, 'name="csrfmiddlewaretoken"')
            self.assertContains(r, 'name="revision" value="1"', count=2)
            if usuario == self.funcionario:
                self.assertEqual(forms[1]['enctype'], 'multipart/form-data')

    def test_revision_errores_y_ancla_preservados(self):
        from .base import imagen_png
        url = self.nueva()
        self.assertEqual(self.client.post(url + 'foto/', {
            'revision': self.revision(url), 'foto': imagen_png()}).status_code, 302)
        self.client.force_login(self.delegado)
        r = self.client.get(url)
        self.assertContains(r, 'id="revision-evidencia"')
        self.assertContains(r, 'id="historial-seguimiento"')
        self.assertNotContains(r, 'id="actualizar-avance"')
        revision = self.revision(url)
        r = self.client.post(url + 'revisar/', {'revision': revision, 'accion': 'rechazar'})
        self.assertContains(r, 'El motivo del rechazo es obligatorio.', status_code=400)
        self.assertContains(r, '<option value="rechazar" selected>Rechazar</option>', status_code=400, html=True)
        self.assertEqual(self.revision(url), revision)
        r = self.client.post(url + 'revisar/', {
            'revision': 999, 'accion': 'rechazar', 'motivo': 'No guardar decisión'})
        self.assertContains(r, 'La solicitud cambió. Recargue antes de reintentar.', status_code=409)
        self.assertNotContains(self.client.get(url), 'No guardar decisión')
        self.assertEqual(self.revision(url), revision)
