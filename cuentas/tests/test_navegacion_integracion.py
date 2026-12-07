"""Destinos de metas en la navegación real de Delegado y Administrador (S2).

Se ingresan páginas HTTP autenticadas y se leen los enlaces del ``<nav>`` que el usuario
efectivamente ve, nunca una plantilla renderizada aislada. El Funcionario no debe recibir
los destinos de gestión de metas de otras personas: la navegación no amplía permisos.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion
from organizacion.tests.test_navegacion import EnlacesNavbar

# Los tres destinos que S2 pide incorporar en la navegación existente.
DESTINOS = (
    ('indicadores:metas', 'Ítems y Metas'),
    ('organizacion:felicitacion_reclamo_list', 'Felicitaciones y reclamos'),
)

# Destinos que el Delegado ya tenía: la incorporación no debe quitarlos.
DESTINOS_ANTERIORES = (
    ('cuentas:funcionarios_list', 'Funcionarios'),
    ('actividades:cola_validacion', 'Revisión'),
    ('agenda:tubo', 'Agenda'),
    ('organizacion:comunitaria_list', 'Organizaciones comunitarias'),
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class NavegacionIntegracionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre='Norte')
        cls.cargo = Cargo.objects.create(nombre='Analista')
        cls.usuarios = {
            rol: get_user_model().objects.create_user(
                email=f'{rol.lower()}@example.com', password='Prueba!Segura-73',
                first_name='Ana', last_name='Pérez', rol=rol,
                delegacion=cls.delegacion, cargo=cls.cargo,
            )
            for rol in (Rol.DELEGADO, Rol.ADMINISTRADOR, Rol.FUNCIONARIO)
        }

    def enlaces(self, rol):
        """Los enlaces del nav de la página de inicio que ese rol ve de verdad."""
        self.client.force_login(self.usuarios[rol])
        respuesta = self.client.get(reverse('cuentas:inicio'), follow=True)
        self.assertEqual(respuesta.status_code, 200)
        return EnlacesNavbar(respuesta.content.decode()).enlaces

    def test_delegado_ve_los_tres_destinos_en_su_pagina_real(self):
        enlaces = self.enlaces(Rol.DELEGADO)
        for nombre, texto in DESTINOS:
            with self.subTest(destino=nombre):
                self.assertIn((reverse(nombre), texto), enlaces)

    def test_delegado_conserva_los_destinos_que_ya_tenia(self):
        enlaces = self.enlaces(Rol.DELEGADO)
        for nombre, texto in DESTINOS_ANTERIORES:
            with self.subTest(destino=nombre):
                self.assertIn((reverse(nombre), texto), enlaces)

    def test_administrador_ve_los_tres_destinos_en_su_pagina_real(self):
        enlaces = self.enlaces(Rol.ADMINISTRADOR)
        for nombre, texto in DESTINOS:
            with self.subTest(destino=nombre):
                self.assertIn((reverse(nombre), texto), enlaces)

    def test_funcionario_no_recibe_los_destinos_de_gestion_de_metas(self):
        destinos = {href for href, _ in self.enlaces(Rol.FUNCIONARIO)}
        for nombre in ('indicadores:metas',):
            with self.subTest(destino=nombre):
                self.assertNotIn(reverse(nombre), destinos)
        # El registro personal de reconocimientos sigue siendo visible para él.
        self.assertIn(reverse('organizacion:felicitacion_reclamo_list'), destinos)
