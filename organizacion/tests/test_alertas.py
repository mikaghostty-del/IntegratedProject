"""Alertas emergentes (estilo SweetAlert) tras crear, editar, activar, desactivar y eliminar."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.validadores import Rol
from indicadores.models import Periodo
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AlertasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_user(
            email='admin@example.com', password='Prueba!Segura-73', first_name='Ana', last_name='Pérez',
            rol=Rol.ADMINISTRADOR)
        cls.delegacion = Delegacion.objects.create(nombre='Centro')
        cls.cargo = Cargo.objects.create(nombre='Gestor')
        cls.otro = get_user_model().objects.create_user(
            email='otro@example.com', password='Prueba!Segura-73', first_name='Luis', last_name='Rojas',
            rol=Rol.ADMINISTRADOR)
        cls.abierto = Periodo.objects.create(nombre='4T', fecha_inicio=date(2026, 10, 1),
                                             fecha_fin=date(2026, 12, 31), abierto=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def alerta(self, respuesta, texto, tipo='success'):
        self.assertContains(respuesta, f'class="swal swal-{tipo}"')
        self.assertContains(respuesta, texto)

    def test_delegacion_crear_editar_desactivar_y_activar(self):
        r = self.client.post(reverse('organizacion:delegacion_create'), {'nombre': 'Norte', 'activa': 'on'}, follow=True)
        self.alerta(r, 'Delegación «Norte» creada correctamente.')
        norte = Delegacion.objects.get(nombre='Norte')
        r = self.client.post(reverse('organizacion:delegacion_update', args=[norte.pk]), {'nombre': 'Norte 2'}, follow=True)
        self.alerta(r, 'Delegación «Norte 2» actualizada correctamente.')
        r = self.client.post(reverse('organizacion:delegacion_delete', args=[norte.pk]), follow=True)
        self.alerta(r, 'Delegación «Norte 2» desactivada.')
        r = self.client.post(reverse('organizacion:delegacion_activar', args=[norte.pk]), follow=True)
        self.alerta(r, 'Delegación «Norte 2» activada.')

    def test_cargo_crear_editar_desactivar_y_activar(self):
        r = self.client.post(reverse('organizacion:cargo_create'), {'nombre': 'Técnico', 'descripcion': '', 'activo': 'on'}, follow=True)
        self.alerta(r, 'Cargo «Técnico» creada correctamente.')
        tecnico = Cargo.objects.get(nombre='Técnico')
        r = self.client.post(reverse('organizacion:cargo_update', args=[tecnico.pk]), {'nombre': 'Técnico 2', 'descripcion': ''}, follow=True)
        self.alerta(r, 'Cargo «Técnico 2» actualizado correctamente.')
        r = self.client.post(reverse('organizacion:cargo_delete', args=[tecnico.pk]), follow=True)
        self.alerta(r, 'Cargo «Técnico 2» desactivado.')
        r = self.client.post(reverse('organizacion:cargo_activar', args=[tecnico.pk]), follow=True)
        self.alerta(r, 'Cargo «Técnico 2» activado.')

    def test_periodo_cerrar_y_abrir(self):
        r = self.client.post(reverse('indicadores:periodos'), {'accion': 'cerrar', 'periodo': self.abierto.pk}, follow=True)
        self.alerta(r, 'Período cerrado.')
        r = self.client.post(reverse('indicadores:periodos'), {'accion': 'abrir', 'periodo': self.abierto.pk}, follow=True)
        self.alerta(r, 'Período abierto.')

    def test_usuario_eliminar(self):
        r = self.client.post(reverse('cuentas:usuario_eliminar', args=[self.otro.pk]), follow=True)
        self.alerta(r, 'La cuenta se eliminó correctamente.')

    def test_la_alerta_aparece_una_sola_vez(self):
        self.client.post(reverse('organizacion:cargo_delete', args=[self.cargo.pk]))
        primera = self.client.get(reverse('organizacion:cargo_list'))
        segunda = self.client.get(reverse('organizacion:cargo_list'))
        self.assertContains(primera, 'class="swal swal-success"')
        self.assertNotContains(segunda, 'class="swal ')

    def test_el_aviso_es_persistente_no_modal_y_visible_sin_javascript(self):
        self.client.post(reverse('organizacion:cargo_delete', args=[self.cargo.pk]))
        response = self.client.get(reverse('organizacion:cargo_list'))
        self.alerta(response, 'Cargo «Gestor» desactivado.')
        html = response.content.decode()
        self.assertIn('<div class="swal swal-success">', html)
        self.assertEqual(html.count('role="status"'), 1)
        self.assertNotIn('role="alert"', html)
        self.assertNotIn('<dialog open', html)
        self.assertNotIn('<form method="dialog">', html)
        # Only the enhancement's close control is hidden; the notice is server-rendered.
        self.assertIn('type="button" data-feedback-close aria-label="Cerrar aviso" hidden', html)
        self.assertNotIn('class="swal swal-success" hidden', html)
        self.assertNotIn('class="swal swal-success" style=', html)
        # The action still transitions to inactive and exposes the original POST reversal.
        self.assertContains(response, 'Inactivo')
        self.assertIn(f'method="post" action="{reverse("organizacion:cargo_activar", args=[self.cargo.pk])}"', html)
        self.assertIn('name="csrfmiddlewaretoken"', html)
