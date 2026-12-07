from html.parser import HTMLParser

from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, CategoriaOrganizacion, Delegacion


class CatalogoHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.rows = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            self.ids.append(attrs['id'])
        if tag == 'tr' and 'comunitarias-fila' in attrs.get('class', '').split():
            self.rows += 1


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ComunitariasMovilTests(TestCase):
    def test_catalogo_responsivo_conserva_datos_y_controles_por_propietario(self):
        norte = Delegacion.objects.create(nombre='Norte')
        sur = Delegacion.objects.create(nombre='Sur')
        cargo = Cargo.objects.create(nombre='Gestor')
        cultural = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        admin = Usuario.objects.create_user(email='admin@ejemplo.cl', password='Clave!Prueba873',
                                            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
        funcionario = Usuario.objects.create_user(email='func@ejemplo.cl', password='Clave!Prueba873',
                                                  first_name='Ana', last_name='Prueba', rol=Rol.FUNCIONARIO,
                                                  delegacion=norte, cargo=cargo)
        self.client.force_login(admin)
        crear = '/organizacion/comunitarias/nueva/'
        for nombre, delegacion in [('Propia', norte), ('Ajena', sur)]:
            self.assertEqual(self.client.post(crear, {'nombre': nombre, 'delegacion': delegacion.pk,
                                                     'categoria': cultural.pk, 'numero_registro_pj': '001A'}).status_code, 302)
        self.client.force_login(funcionario)
        respuesta = self.client.get('/organizacion/comunitarias/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'organizacion/comunitarias.css')
        self.assertContains(respuesta, 'data-label="Delegación responsable"', count=2)
        self.assertContains(respuesta, 'data-label="Estado"', count=2)
        self.assertContains(respuesta, 'Ver ficha', count=2)
        self.assertContains(respuesta, '001A', count=0)
        for pk in (1, 2):
            self.assertContains(self.client.get(f'/organizacion/comunitarias/{pk}/'), '001A')
        self.assertContains(respuesta, 'Cultural', count=3)  # dos filas + la opción del filtro de tipo
        self.assertContains(respuesta, '/organizacion/comunitarias/1/editar/', count=1)
        self.assertNotContains(respuesta, '/organizacion/comunitarias/2/editar/')
        self.assertContains(respuesta, 'id="conf-1"', count=1)
        self.assertNotContains(respuesta, 'id="conf-2"')
        html = CatalogoHTML()
        html.feed(respuesta.content.decode())
        self.assertEqual(html.rows, 2)
        self.assertEqual(len(html.ids), len(set(html.ids)))
        ruta = finders.find('organizacion/comunitarias.css')
        self.assertTrue(ruta)
        with open(ruta, encoding='utf-8') as archivo:
            css = archivo.read()
        self.assertIn('@media', css)
        self.assertIn('.comunitarias-fila', css)
        self.assertNotIn('word-break: break-all', css)
