"""Los dos destinos de metas se alcanzan entre sí desde páginas reales (S2).

``BaseAsignaciones`` aporta delegación, cargo, funcionarios y plantilla del período abierto.
Las pruebas navegan con el cliente HTTP autenticado del Delegado: la pantalla de
asignaciones tiene que mostrar la navegación completa, marcar su propio destino como página
actual y ofrecer el regreso a Ítems y Metas, sin saltar a otra persona ni a otro período.
"""
import re

from django.test import override_settings
from django.urls import reverse

from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from organizacion.tests.test_navegacion import EnlacesNavbar


def _nav(html):
    return EnlacesNavbar(html).enlaces


def _marcado(html, url):
    """¿El enlace a ``url`` está marcado con ``aria-current="page"``?"""
    return re.search(r'<a[^>]*href="%s"[^>]*aria-current="page"' % re.escape(url), html)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class NavegacionAsignacionesTests(BaseAsignaciones):
    def abrir(self, nombre, datos=None):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse(nombre), datos or {})
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode()
