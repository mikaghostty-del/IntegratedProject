from datetime import date

from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, CategoriaOrganizacion, Delegacion, OrganizacionComunitaria


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FichaComunitariaTests(TestCase):
    lista = '/organizacion/comunitarias/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.cultural = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR,
        )
        self.funcionario = Usuario.objects.create_user(
            email='func@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.FUNCIONARIO,
            delegacion=self.norte, cargo=self.cargo,
        )

    def alta(self, nombre, delegacion, **extra):
        return OrganizacionComunitaria.objects.create(nombre=nombre, delegacion=delegacion, **extra)

    def test_ficha_muestra_todos_los_campos(self):
        organizacion = self.alta(
            'Club Ficha', self.norte, categoria=self.cultural, domicilio_legal='Calle Uno 123',
            socios_activos=6, socios_detalle='6 CLUBES', fecha_constitucion=date(2020, 1, 2),
            numero_registro_pj='3786 PEND', fecha_inscripcion=date(2021, 3, 4),
            registro_directorio='352-BIS',
        )
        self.client.force_login(self.admin)
        respuesta = self.client.get(f'{self.lista}{organizacion.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        for texto in ('Club Ficha', 'Cultural', 'Calle Uno 123', '6 CLUBES', '02/01/2020',
                      '3786 PEND', '04/03/2021', '352-BIS', 'Norte', 'Activa'):
            self.assertContains(respuesta, texto)

    def test_lista_enlaza_la_ficha_y_ya_no_la_inlinea(self):
        organizacion = self.alta('Club Lista', self.norte, domicilio_legal='Calle Secreta')
        self.client.force_login(self.admin)
        respuesta = self.client.get(self.lista)
        self.assertContains(respuesta, f'href="{self.lista}{organizacion.pk}/"')
        self.assertNotContains(respuesta, '<details')
        self.assertNotContains(respuesta, 'Calle Secreta')

    def test_ficha_muestra_acciones_solo_del_propietario(self):
        propia = self.alta('Propia', self.norte)
        ajena = self.alta('Ajena', self.sur, socios_activos=3)
        self.client.force_login(self.funcionario)
        respuesta = self.client.get(f'{self.lista}{propia.pk}/')
        self.assertContains(respuesta, f'{self.lista}{propia.pk}/editar/')
        self.assertContains(respuesta, f'{self.lista}{propia.pk}/desactivar/')
        respuesta = self.client.get(f'{self.lista}{ajena.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ajena')
        self.assertNotContains(respuesta, f'{self.lista}{ajena.pk}/editar/')
        self.assertNotContains(respuesta, f'{self.lista}{ajena.pk}/desactivar/')

    def test_estado_desde_la_ficha_vuelve_a_la_ficha(self):
        organizacion = self.alta('Propia', self.norte)
        self.client.force_login(self.funcionario)
        ficha = f'{self.lista}{organizacion.pk}/'
        self.assertRedirects(self.client.post(f'{ficha}desactivar/', {'volver': 'ficha'}), ficha)
        self.assertFalse(OrganizacionComunitaria.objects.get(pk=organizacion.pk).activa)
        self.assertRedirects(self.client.post(f'{ficha}activar/', {'volver': 'ficha'}), ficha)
        self.assertTrue(OrganizacionComunitaria.objects.get(pk=organizacion.pk).activa)

    def test_estado_desde_el_listado_vuelve_al_listado(self):
        organizacion = self.alta('Propia', self.norte)
        self.client.force_login(self.funcionario)
        self.assertRedirects(self.client.post(f'{self.lista}{organizacion.pk}/desactivar/', {'volver': 'lista'}),
                             self.lista)

    def test_ficha_inexistente_da_404(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(f'{self.lista}999/').status_code, 404)
