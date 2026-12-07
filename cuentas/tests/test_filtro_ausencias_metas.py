from datetime import timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades, crear_usuario
from cuentas.models import Ausencia
from cuentas.validadores import Rol


class Enlaces(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.hrefs = []
        self.feed(response.content.decode())

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.hrefs.append(dict(attrs).get('href', ''))


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FiltroAusenciasMetasTests(BaseActividades):
    def setUp(self):
        self.url = reverse('cuentas:ausencias_list')
        self.filtros = {'funcionario': self.funcionario.pk, 'periodo': self.periodo.pk}
        self.client.force_login(self.delegado)

    def ausencia(self, fecha, dias=1, funcionario=None):
        return Ausencia.objects.create(
            funcionario=funcionario or self.funcionario, registrado_por=self.delegado,
            motivo=Ausencia.Motivo.VACACIONES, fecha_inicio=fecha, dias=dias)

    def test_solapamiento_inclusivo_y_listado_sin_filtros(self):
        inicio, fin = self.periodo.fecha_inicio, self.periodo.fecha_fin
        anterior = self.ausencia(inicio - timedelta(days=4), 4)
        toca_inicio = self.ausencia(inicio - timedelta(days=8), 9)
        toca_fin = self.ausencia(fin, 2)
        posterior = self.ausencia(fin + timedelta(days=2))
        colega = crear_usuario('colega@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        otra_persona = self.ausencia(inicio, funcionario=colega)
        filtrada = self.client.get(self.url, self.filtros)
        self.assertEqual(filtrada.status_code, 200)
        self.assertEqual(list(filtrada.context['page_obj']), [toca_fin, toca_inicio])
        general = self.client.get(self.url)
        self.assertEqual(general.status_code, 200)
        self.assertCountEqual(general.context['page_obj'],
                              [anterior, toca_inicio, toca_fin, posterior, otra_persona])

    def test_filtro_no_amplia_alcance_ni_habilita_registro(self):
        registro = self.ausencia(self.periodo.fecha_inicio)
        for actor, esperado in ((self.delegado_ajeno, []), (self.administrador, [registro]),
                                (self.coordinador, [registro]), (self.funcionario, [registro])):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.get(self.url, self.filtros)
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(list(respuesta.context['page_obj']), esperado)
                if actor != self.delegado_ajeno:
                    self.assertNotContains(respuesta, reverse('cuentas:ausencia_crear'))
                    self.assertNotContains(respuesta, reverse('cuentas:ausencia_editar', args=[registro.pk]))

    def test_paginacion_y_formulario_conservan_el_contexto(self):
        inicio = self.periodo.fecha_inicio
        for dia in range(21):
            self.ausencia(inicio + timedelta(days=dia))
        self.ausencia(inicio - timedelta(days=1))
        primera = self.client.get(self.url, {**self.filtros, 'motivo': Ausencia.Motivo.VACACIONES})
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(len(primera.context['page_obj']), 20)
        for clave, valor in self.filtros.items():
            self.assertContains(primera, f'<input type="hidden" name="{clave}" value="{valor}">', html=True)
        siguiente, = [href for href in Enlaces(primera).hrefs if 'page=2' in href]
        self.assertEqual(parse_qs(urlsplit(siguiente).query), {
            **{clave: [str(valor)] for clave, valor in self.filtros.items()},
            'motivo': [Ausencia.Motivo.VACACIONES], 'page': ['2'],
        })
        segunda = self.client.get(self.url + siguiente)
        self.assertEqual(segunda.status_code, 200)
        self.assertEqual([a.fecha_inicio for a in segunda.context['page_obj']], [inicio])
        anterior, = [href for href in Enlaces(segunda).hrefs if 'page=1' in href]
        self.assertEqual(parse_qs(urlsplit(anterior).query), {
            **{clave: [str(valor)] for clave, valor in self.filtros.items()},
            'motivo': [Ausencia.Motivo.VACACIONES], 'page': ['1'],
        })
