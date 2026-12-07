from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import CategoriaOrganizacion, Delegacion, OrganizacionComunitaria


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ComunitariasPaginacionTests(TestCase):
    lista = '/organizacion/comunitarias/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.deportiva = CategoriaOrganizacion.objects.get_or_create(nombre='Deportiva')[0]
        self.cultural = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR,
        )
        self.client.force_login(self.admin)

    def alta(self, nombre, **extra):
        return OrganizacionComunitaria.objects.create(nombre=nombre, delegacion=self.norte, **extra)

    def test_pagina_de_50_y_navegacion(self):
        for numero in range(55):
            self.alta(f'Organización {numero:02d}')
        primera = self.client.get(self.lista)
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(len(primera.context['organizaciones']), 50)
        self.assertEqual(primera.context['organizaciones'].paginator.num_pages, 2)
        nombres = [o.nombre for o in primera.context['organizaciones']]
        self.assertEqual(nombres, [f'Organización {numero:02d}' for numero in range(50)])
        segunda = self.client.get(self.lista, {'page': 2})
        self.assertEqual([o.nombre for o in segunda.context['organizaciones']],
                         [f'Organización {numero:02d}' for numero in range(50, 55)])

    def test_busca_por_numero_registro_pj_y_registro_directorio(self):
        self.alta('Club Uno', numero_registro_pj='3786 PEND', registro_directorio='9759')
        self.alta('Club Dos', numero_registro_pj='4006', registro_directorio='002B')
        self.alta('Club Tres')
        respuesta = self.client.get(self.lista, {'q': '3786'})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Club Uno'])
        respuesta = self.client.get(self.lista, {'q': '002B'})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Club Dos'])
        respuesta = self.client.get(self.lista, {'q': 'PEND'})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Club Uno'])

    def test_filtra_por_categoria_y_sin_clasificar(self):
        self.alta('Club Deportivo', categoria=self.deportiva)
        self.alta('Club Cultural', categoria=self.cultural)
        self.alta('Sin Tipo')
        respuesta = self.client.get(self.lista, {'categoria': self.deportiva.pk})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Club Deportivo'])
        respuesta = self.client.get(self.lista, {'categoria': 'sin_clasificar'})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Sin Tipo'])
        self.assertContains(self.client.get(self.lista, {'categoria': self.cultural.pk}), 'Club Cultural')
        self.assertEqual(len(self.client.get(self.lista, {'categoria': self.deportiva.pk, 'estado': 'inactivo'}
                                            ).context['organizaciones']), 0)
