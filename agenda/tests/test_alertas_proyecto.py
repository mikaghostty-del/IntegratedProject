"""Alertas de éxito en todo el proyecto: al crear, editar, desactivar, validar o cambiar algo."""
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from actividades.models import Actividad
from actividades.tests.base import BaseActividades, CLAVE, HOY, imagen_png
from cuentas.models import Usuario
from cuentas.validadores import Rol

CLAVE_NUEVA = 'Nueva-Clave-Segura-91!'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AlertasDelProyectoTests(BaseActividades):
    def alerta(self, respuesta, texto):
        self.assertContains(respuesta, 'class="swal swal-success"')
        self.assertContains(respuesta, texto)
        self.assertNotContains(respuesta, '<dialog open')
        self.assertContains(respuesta, 'role="status"')
        self.assertContains(respuesta, 'aria-label="Cerrar aviso"')

    def test_usuarios_crear_y_editar(self):
        self.client.force_login(self.administrador)
        datos = dict(email='nuevo@example.com', first_name='Nora', last_name='Díaz', rol=Rol.COORDINADOR,
                     delegacion='', cargo='', is_active='on', contrasena1=CLAVE, contrasena2=CLAVE)
        r = self.client.post(reverse('cuentas:usuario_crear'), datos, follow=True)
        self.alerta(r, 'La cuenta se creó correctamente.')
        nuevo = Usuario.objects.get(email='nuevo@example.com')
        datos.update(first_name='Norita', contrasena1='', contrasena2='')
        r = self.client.post(reverse('cuentas:usuario_editar', args=[nuevo.pk]), datos, follow=True)
        self.alerta(r, 'La cuenta se actualizó correctamente.')

    def test_cambiar_contrasena(self):
        self.client.force_login(self.funcionario)
        r = self.client.post(reverse('cuentas:cambiar_contrasena'), {
            'old_password': CLAVE, 'new_password1': CLAVE_NUEVA, 'new_password2': CLAVE_NUEVA}, follow=True)
        self.alerta(r, 'La contraseña se cambió correctamente.')

    def test_asignar_entregar_y_validar(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('actividades:asignar'), dict(
            funcionario=self.funcionario.pk, item=self.item.pk, fecha=HOY.isoformat(), descripcion='Visita'), follow=True)
        self.alerta(r, 'asignada.')
        actividad = Actividad.objects.get()
        self.client.force_login(self.funcionario)
        r = self.client.post(reverse('actividades:entregar', args=[actividad.pk]), {
            'foto': imagen_png(), 'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro'}, follow=True)
        self.alerta(r, 'Evidencia enviada para revisión.')
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('actividades:validar', args=[actividad.evidencia.pk]),
                             {'accion': 'rechazar', 'observacion': 'Foto borrosa'}, follow=True)
        self.alerta(r, 'Evidencia rechazada.')
        self.client.force_login(self.funcionario)
        r = self.client.post(reverse('actividades:corregir', args=[actividad.evidencia.pk]),
                             {'foto': imagen_png('nueva.png')}, follow=True)
        self.alerta(r, 'Evidencia reenviada para revisión.')
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('actividades:validar', args=[actividad.evidencia.pk]), {'accion': 'aprobar'}, follow=True)
        self.alerta(r, 'Evidencia aprobada.')

    def test_registrar_actividad(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)
        r = self.client.post(reverse('actividades:registrar'), {
            'fecha': HOY.isoformat(), 'item': self.item.pk, 'descripcion': 'Visita', 'accion': 'Derivación',
            'contacto': 'Vecino', 'telefono': '+56912345678', 'foto': imagen_png(),
            'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro'}, follow=True)
        self.alerta(r, 'registrada.')

    def test_toda_baja_pide_confirmacion(self):
        """Cada consumidor conserva el disparador y la confirmación con fallback sin JS."""
        self.client.force_login(self.administrador)
        for nombre in ('cuentas:usuarios_list', 'organizacion:delegacion_list', 'organizacion:cargo_list',
                       'indicadores:items', 'indicadores:periodos'):
            with self.subTest(pantalla=nombre):
                html = self.client.get(reverse(nombre)).content.decode()
                self.assertIn('popovertarget="conf-', html)
                self.assertIn('¿Estás seguro?', html)
                self.assertIn('<dialog id="conf-', html)
                self.assertIn('popover="manual" class="dlg" aria-labelledby=', html)
                self.assertIn('autofocus popovertarget=', html)
                self.assertIn('name="csrfmiddlewaretoken"', html)
