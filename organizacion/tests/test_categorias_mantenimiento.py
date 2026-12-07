from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import CategoriaOrganizacion, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CategoriasMantenimientoTests(TestCase):
    lista = '/organizacion/categorias/'
    crear = '/organizacion/categorias/nueva/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
        self.delegado = Usuario.objects.create_user(
            email='delegado@ejemplo.cl', password='Clave!Prueba873',
            first_name='Rosa', last_name='Prueba', rol=Rol.DELEGADO, delegacion=self.norte)

    def test_administrador_lista_y_busca(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(self.lista)
        self.assertEqual(respuesta.status_code, 200)
        nombres = [c.nombre for c in respuesta.context['categorias']]
        self.assertIn('Cultural', nombres)
        buscada = self.client.get(self.lista, {'q': 'cult'})
        self.assertEqual([c.nombre for c in buscada.context['categorias']], ['Cultural'])

    def test_administrador_crea_y_no_acepta_duplicados(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(self.crear, {'nombre': 'Religiosa',
                                                       'descripcion': 'Iglesias y comunidades'}).status_code, 302)
        creada = CategoriaOrganizacion.objects.get(nombre='Religiosa')
        self.assertEqual(creada.descripcion, 'Iglesias y comunidades')
        duplicada = self.client.post(self.crear, {'nombre': ' religiosa '})
        self.assertEqual(duplicada.status_code, 200)
        self.assertEqual(list(duplicada.context['form'].errors['nombre']),
                         ['Ya existe una categoría con ese nombre.'])
        self.assertEqual(CategoriaOrganizacion.objects.filter(nombre__iexact='Religiosa').count(), 1)

    def test_edita_y_cambia_estado(self):
        self.client.force_login(self.admin)
        categoria = CategoriaOrganizacion.objects.get(nombre='Juvenil')
        editar = f'{self.lista}{categoria.pk}/editar/'
        self.assertEqual(self.client.post(editar, {'nombre': 'Juvenil y estudiantil',
                                                   'descripcion': 'Agrupaciones jóvenes'}).status_code, 302)
        categoria.refresh_from_db()
        self.assertEqual(categoria.nombre, 'Juvenil y estudiantil')
        self.assertEqual(self.client.post(f'{self.lista}{categoria.pk}/desactivar/').status_code, 302)
        categoria.refresh_from_db()
        self.assertFalse(categoria.activa)
        self.assertEqual(self.client.post(f'{self.lista}{categoria.pk}/activar/').status_code, 302)
        categoria.refresh_from_db()
        self.assertTrue(categoria.activa)

    def test_roles_sin_permiso_no_entran(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.assertEqual(self.client.post(self.crear, {'nombre': 'Forjada'}).status_code, 403)
        self.assertFalse(CategoriaOrganizacion.objects.filter(nombre='Forjada').exists())

    def test_categoria_inactiva_no_se_ofrece_al_crear_organizacion(self):
        self.client.force_login(self.admin)
        categoria = CategoriaOrganizacion.objects.get(nombre='Comité')
        categoria.desactivar()
        respuesta = self.client.post('/organizacion/comunitarias/nueva/',
                                     {'nombre': 'Club', 'delegacion': self.norte.pk,
                                      'categoria': categoria.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('categoria', respuesta.context['form'].errors)

    def test_desactivar_una_categoria_no_la_borra(self):
        self.client.force_login(self.admin)
        categoria = CategoriaOrganizacion.objects.get(nombre='Comité')
        antes = CategoriaOrganizacion.objects.count()
        self.assertEqual(self.client.post(f'{self.lista}{categoria.pk}/desactivar/').status_code, 302)
        self.assertEqual(CategoriaOrganizacion.objects.count(), antes)
        categoria.refresh_from_db()
        self.assertFalse(categoria.activa)
        self.assertEqual(self.client.post(f'{self.lista}{categoria.pk}/activar/').status_code, 302)
        categoria.refresh_from_db()
        self.assertTrue(categoria.activa)
