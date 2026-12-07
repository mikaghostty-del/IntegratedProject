"""Confirmación compartida: modal progresivo y fallback popover sin JavaScript."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.validadores import Rol
from indicadores.models import Periodo
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ConfirmacionesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = get_user_model().objects.create_user(
            email='admin@example.com', password='Prueba!Segura-73', first_name='Ana', last_name='Pérez',
            rol=Rol.ADMINISTRADOR)
        cls.delegacion = Delegacion.objects.create(nombre='Centro')
        cls.inactiva = Delegacion.objects.create(nombre='Antigua', activa=False)
        cls.cargo = Cargo.objects.create(nombre='Gestor')
        cls.cargo_inactivo = Cargo.objects.create(nombre='Antiguo', activo=False)
        cls.otro = get_user_model().objects.create_user(
            email='otro@example.com', password='Prueba!Segura-73', first_name='Luis', last_name='Rojas',
            rol=Rol.ADMINISTRADOR)
        cls.abierto = Periodo.objects.create(nombre='4T', fecha_inicio=date(2026, 10, 1),
                                             fecha_fin=date(2026, 12, 31), abierto=True)
        cls.cerrado = Periodo.objects.create(nombre='3T', fecha_inicio=date(2026, 7, 1),
                                             fecha_fin=date(2026, 9, 30), abierto=False)

    def setUp(self):
        self.client.force_login(self.admin)

    def test_delegaciones_piden_confirmar_desactivar_y_activar(self):
        html = self.client.get(reverse('organizacion:delegacion_list')).content.decode()
        for delegacion, vista in ((self.delegacion, 'delegacion_delete'), (self.inactiva, 'delegacion_activar')):
            with self.subTest(delegacion=delegacion.nombre):
                self.assertIn(f'popovertarget="conf-{delegacion.pk}"', html)
                self.assertIn(f'<dialog id="conf-{delegacion.pk}" popover="manual"', html)
                self.assertIn(f'{"Desactivar" if delegacion.activa else "Activar"} {delegacion.nombre}</button>', html)
                self.assertIn(f'action="{reverse("organizacion:" + vista, args=[delegacion.pk])}"', html)

    def test_cargos_piden_confirmar_desactivar_y_activar(self):
        html = self.client.get(reverse('organizacion:cargo_list')).content.decode()
        for cargo, vista in ((self.cargo, 'cargo_delete'), (self.cargo_inactivo, 'cargo_activar')):
            with self.subTest(cargo=cargo.nombre):
                self.assertIn(f'popovertarget="conf-{cargo.pk}"', html)
                self.assertIn(f'action="{reverse("organizacion:" + vista, args=[cargo.pk])}"', html)

    def test_usuarios_piden_confirmar_eliminar(self):
        html = self.client.get(reverse('cuentas:usuarios_list')).content.decode()
        self.assertIn(f'popovertarget="conf-{self.otro.pk}"', html)
        self.assertIn(f'action="{reverse("cuentas:usuario_eliminar", args=[self.otro.pk])}"', html)
        # Ya no es un enlace directo a la página de eliminación
        self.assertNotIn(f'<a href="{reverse("cuentas:usuario_eliminar", args=[self.otro.pk])}"', html)

    def test_periodos_piden_confirmar_abrir_y_cerrar_con_sus_campos(self):
        html = self.client.get(reverse('indicadores:periodos')).content.decode()
        for periodo, accion in ((self.abierto, 'cerrar'), (self.cerrado, 'abrir')):
            with self.subTest(periodo=periodo.nombre):
                self.assertIn(f'popovertarget="conf-{periodo.pk}"', html)
                self.assertIn(f'<input type="hidden" name="accion" value="{accion}">', html)
                self.assertIn(f'<input type="hidden" name="periodo" value="{periodo.pk}">', html)

    def test_el_formulario_del_aviso_ejecuta_la_accion(self):
        # Delegación: desactivar y activar
        self.client.post(reverse('organizacion:delegacion_delete', args=[self.delegacion.pk]))
        self.delegacion.refresh_from_db()
        self.assertFalse(self.delegacion.activa)
        self.client.post(reverse('organizacion:delegacion_activar', args=[self.delegacion.pk]))
        self.delegacion.refresh_from_db()
        self.assertTrue(self.delegacion.activa)
        # Cargo: desactivar
        self.client.post(reverse('organizacion:cargo_delete', args=[self.cargo.pk]))
        self.cargo.refresh_from_db()
        self.assertFalse(self.cargo.activo)
        # Período: cerrar y abrir con los mismos campos que envía el aviso
        self.client.post(reverse('indicadores:periodos'), {'accion': 'cerrar', 'periodo': self.abierto.pk})
        self.abierto.refresh_from_db()
        self.assertFalse(self.abierto.abierto)
        self.client.post(reverse('indicadores:periodos'), {'accion': 'abrir', 'periodo': self.cerrado.pk})
        self.cerrado.refresh_from_db()
        self.assertTrue(self.cerrado.abierto)
        # Usuario: eliminar
        self.client.post(reverse('cuentas:usuario_eliminar', args=[self.otro.pk]))
        self.assertFalse(get_user_model().objects.filter(pk=self.otro.pk).exists())

    def test_los_avisos_no_estan_dentro_de_un_formulario_ajeno(self):
        html = self.client.get(reverse('indicadores:periodos')).content.decode()
        self.assertNotIn('<form method="post">{% csrf_token %}<input type="hidden" name="periodo"', html)
