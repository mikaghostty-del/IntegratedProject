"""Contrato público de la navegación de la mesa de delegación."""
from html.parser import HTMLParser

from django.urls import reverse
from actividades.tests.base import BaseActividades


class CurrentLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.primary_nav = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'nav':
            self.primary_nav = 'delegado-destinos' in attrs.get('class', '').split()
        if tag == 'a' and self.primary_nav and attrs.get('aria-current') == 'page':
            self.links.append(attrs.get('href'))

    def handle_endtag(self, tag):
        if tag == 'nav':
            self.primary_nav = False


class MesaNavegacionTests(BaseActividades):
    def render(self, usuario, route='cuentas:inicio'):
        self.client.force_login(usuario)
        return self.client.get(reverse(route), follow=True)

    def test_destinos_categorizados_en_sidebar(self):
        r = self.render(self.delegado)
        for nombre in ('cuentas:inicio', 'agenda:tubo', 'actividades:cola_validacion',
                       'actividades:asignar', 'cuentas:funcionarios_list', 'indicadores:metas',
                       'actividades:cambios', 'cuentas:mi_cuenta'):
            with self.subTest(nombre=nombre):
                self.assertContains(r, 'href="%s"' % reverse(nombre))
        self.assertNotContains(r, 'href="#"')
        self.assertContains(r, 'Destinos principales, lateral')
        self.assertContains(r, 'PRINCIPAL')
        self.assertContains(r, 'OPERACIÓN & ACTIVIDADES')
        self.assertContains(r, 'EQUIPO & METAS')
        self.assertContains(r, 'AUDITORÍA & SISTEMA')

    def test_recursos_solo_delegado(self):
        r = self.render(self.delegado)
        self.assertContains(r, 'delegado.css')
        self.assertContains(r, 'delegado.js')
        for usuario in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=usuario.rol):
                r = self.render(usuario)
                self.assertNotContains(r, 'delegado.css')
                self.assertNotContains(r, 'delegado.js')
                self.assertContains(r, 'data-tema-toggle')
                self.assertContains(r, reverse('cuentas:mi_cuenta'))
                self.assertContains(r, reverse('cuentas:salir'))

    def test_destino_actual_marcado_en_sidebar(self):
        self.client.force_login(self.delegado)
        for route in ('cuentas:inicio', 'agenda:tubo',
                      'actividades:cola_validacion', 'cuentas:funcionarios_list'):
            with self.subTest(route=route):
                url = reverse(route)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                links = CurrentLinks()
                links.feed(response.content.decode())
                self.assertEqual(links.links, [url])

    def test_alerta_explica_puntaje_pendiente_sin_codigo_interno(self):
        activity = self.crear_actividad()
        evidence = self.crear_evidencia(activity)
        evidence.aprobar(self.delegado)
        self.client.force_login(self.delegado)
        response = self.client.get(reverse('actividades:cola_validacion'))
        self.assertContains(response, 'Evidencia aprobada · puntaje pendiente')
        self.assertNotContains(self.client.get(reverse('cuentas:inicio')),
                               'Evidencia aprobada · puntaje pendiente')
