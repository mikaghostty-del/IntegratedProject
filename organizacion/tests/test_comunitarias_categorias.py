from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import CategoriaOrganizacion, Delegacion, OrganizacionComunitaria

SIEMBRA = ['Adulto mayor', 'Deportiva', 'Centro de madres', 'Cultural', 'Juvenil', 'Comité',
           'Otra funcional']


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CategoriasComunitariasTests(TestCase):
    lista = '/organizacion/comunitarias/'
    crear = '/organizacion/comunitarias/nueva/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR,
        )
        self.deportiva, _ = CategoriaOrganizacion.objects.get_or_create(nombre='Deportiva')
        self.cultural, _ = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')

    def alta(self, nombre, categoria=None):
        return OrganizacionComunitaria.objects.create(
            nombre=nombre, delegacion=self.norte, categoria=categoria)

    def test_migracion_siembra_las_siete_categorias(self):
        self.assertEqual(list(CategoriaOrganizacion.objects.filter(nombre__in=SIEMBRA)
                              .order_by('nombre').values_list('nombre', flat=True)),
                         sorted(SIEMBRA))

    def test_categoria_obligatoria_al_crear(self):
        self.client.force_login(self.admin)
        respuesta = self.client.post(self.crear, {'nombre': 'Sin Categoria', 'delegacion': self.norte.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('categoria', respuesta.context['form'].errors)
        self.assertFalse(OrganizacionComunitaria.objects.filter(nombre='Sin Categoria').exists())
        respuesta = self.client.post(self.crear, {'nombre': 'Con Categoria', 'delegacion': self.norte.pk,
                                                 'categoria': self.deportiva.pk})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Con Categoria').categoria,
                         self.deportiva)

    def test_editar_una_organizacion_sin_categoria_sigue_permitido(self):
        self.client.force_login(self.admin)
        organizacion = self.alta('Sin Categoria')
        self.assertIsNone(organizacion.categoria)
        respuesta = self.client.post(f'{self.lista}{organizacion.pk}/editar/',
                                     {'nombre': 'Sin Categoria', 'delegacion': self.norte.pk})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(OrganizacionComunitaria.objects.get(pk=organizacion.pk).domicilio_legal, '')

    def test_filtra_por_categoria_y_por_sin_clasificar(self):
        self.client.force_login(self.admin)
        self.alta('Deportiva Uno', self.deportiva)
        self.alta('Cultural Uno', self.cultural)
        self.alta('Sin Clasificar')
        por_categoria = self.client.get(self.lista, {'categoria': self.cultural.pk})
        self.assertEqual([o.nombre for o in por_categoria.context['organizaciones']],
                         ['Cultural Uno'])
        sin_clasificar = self.client.get(self.lista, {'categoria': 'sin_clasificar'})
        self.assertEqual([o.nombre for o in sin_clasificar.context['organizaciones']],
                         ['Sin Clasificar'])
        todas = self.client.get(self.lista)
        self.assertEqual(todas.context['organizaciones'].paginator.count, 3)

    def test_listado_y_ficha_muestran_la_categoria(self):
        self.client.force_login(self.admin)
        con = self.alta('Con Categoria', self.cultural)
        sin = self.alta('Sin Categoria')
        listado = self.client.get(self.lista)
        self.assertContains(listado, 'Cultural')
        self.assertContains(listado, 'Sin clasificar')
        self.assertContains(self.client.get(f'{self.lista}{con.pk}/'), 'Cultural')
        self.assertContains(self.client.get(f'{self.lista}{sin.pk}/'), 'Sin clasificar')
