"""Enlaces de navegación comprobados mediante HTML y solicitudes HTTP."""
from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion


class EnlacesNavbar(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.en_nav = False
        self.enlace = None
        self.enlaces = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'nav':
            self.en_nav = True
        if self.en_nav and tag == 'a':
            self.enlace = [attrs.get('href'), '']

    def handle_data(self, data):
        if self.enlace is not None:
            self.enlace[1] += data

    def handle_endtag(self, tag):
        if tag == 'a' and self.enlace is not None:
            self.enlaces.append((self.enlace[0], ' '.join(self.enlace[1].split())))
            self.enlace = None
        if tag == 'nav':
            self.en_nav = False


class EnlacesNavbarTests(TestCase):
    def test_normaliza_espacios_sin_perder_destino_ni_texto(self):
        html = '''<nav>
          <a href="/funcionarios/">
            <span><svg><path d="M0 0"></path></svg></span>
            <span>Funcionarios\n del equipo</span>
          </a>
          <a href="/inicio/">SGR Administrador</a>
        </nav>'''
        enlaces = EnlacesNavbar(html).enlaces
        self.assertEqual(enlaces, [('/funcionarios/', 'Funcionarios del equipo'),
                                   ('/inicio/', 'SGR Administrador')])
        self.assertNotIn(('/otro/', 'Funcionarios del equipo'), enlaces)
        self.assertNotIn(('/funcionarios/', 'Funcionarios'), enlaces)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class NavegacionOrganizacionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre='Norte')
        cls.cargo = Cargo.objects.create(nombre='Analista')
        cls.usuarios = {}
        for rol in Rol.values:
            cls.usuarios[rol] = get_user_model().objects.create_user(
                email=f'{rol.lower()}@example.com', password='Prueba!Segura-73',
                first_name='Ana', last_name='Pérez', rol=rol,
                delegacion=cls.delegacion, cargo=cls.cargo,
            )

    def navbar(self, url):
        response = self.client.get(url, follow=True)
        self.assertEqual(response.status_code, 200)
        enlaces = EnlacesNavbar(response.content.decode()).enlaces
        self.assertTrue(enlaces)
        return enlaces

    def test_administrador_navega_desde_inicio_listados_y_formularios(self):
        self.client.force_login(self.usuarios[Rol.ADMINISTRADOR])
        paginas = [reverse('cuentas:inicio')]
        for prefijo, objeto in [('delegacion', self.delegacion), ('cargo', self.cargo)]:
            paginas.extend([
                reverse(f'organizacion:{prefijo}_list'),
                reverse(f'organizacion:{prefijo}_create'),
                reverse(f'organizacion:{prefijo}_update', kwargs={'pk': objeto.pk}),
            ])
        for pagina in paginas:
            with self.subTest(pagina=pagina):
                enlaces = self.navbar(pagina)
                for nombre, etiqueta in [('delegacion_list', 'Delegaciones'),
                                          ('cargo_list', 'Cargos')]:
                    destino = reverse(f'organizacion:{nombre}')
                    self.assertIn((destino, etiqueta), enlaces)
                    self.assertEqual(self.client.get(destino, follow=True).status_code, 200)

    def test_conserva_usuarios_marca_y_menus_pendientes(self):
        self.client.force_login(self.usuarios[Rol.ADMINISTRADOR])
        enlaces = self.navbar(reverse('cuentas:inicio'))
        for destino, etiqueta in [(reverse('cuentas:usuarios_list'), 'Usuarios'),
                                   (reverse('cuentas:inicio'), 'SGR Sistema de Gestión de Requerimientos Administrador')]:
            self.assertIn((destino, etiqueta), enlaces)
            self.assertEqual(self.client.get(destino, follow=True).status_code, 200)
        self.assertIn(('#', 'Auditoría'), enlaces)
        self.assertIn((reverse('indicadores:metas'), 'Ítems y Metas'), enlaces)
        for nombre, etiqueta in [('indicadores:periodos', 'Períodos'),
                                 ('agenda:panel_admin', 'Panel'),
                                 ('agenda:delegaciones', 'Resumen global'),
                                 ('agenda:tubo', 'Agenda')]:
            destino = reverse(nombre)
            self.assertIn((destino, etiqueta), enlaces)
            self.assertEqual(self.client.get(destino, follow=True).status_code, 200)

    def test_otros_roles_no_reciben_destinos_de_organizacion(self):
        destinos = {reverse('organizacion:delegacion_list'), reverse('organizacion:cargo_list')}
        for rol in [Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO]:
            with self.subTest(rol=rol):
                self.client.force_login(self.usuarios[rol])
                enlaces = self.navbar(reverse('cuentas:inicio'))
                visibles = {url for url, _ in enlaces}
                if rol == Rol.COORDINADOR:
                    self.assertIn(reverse('organizacion:delegacion_list'), visibles)
                    self.assertIn((reverse('cuentas:delegados_list'), 'Delegados'), enlaces)
                    self.assertNotIn(reverse('organizacion:cargo_list'), visibles)
                else:
                    self.assertTrue(destinos.isdisjoint(visibles))
                    if rol == Rol.DELEGADO:
                        self.assertIn((reverse('cuentas:funcionarios_list'), 'Funcionarios'), enlaces)
