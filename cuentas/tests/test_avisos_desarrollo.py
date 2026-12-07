"""Los avisos obsoletos no aparecen en las pantallas públicas ni autenticadas."""

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AvisosDesarrolloTests(TestCase):
    def test_login_sin_aviso_de_acceso_basico(self):
        respuesta = self.client.get("/login/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(
            respuesta, "Acceso básico de desarrollo. No está preparado para producción.")
        self.assertContains(respuesta, 'name="username"')
        self.assertContains(respuesta, 'name="password"')
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')

    def test_login_sin_aviso_de_negocio_no_implementado(self):
        respuesta = self.client.get("/login/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(
            respuesta, "Los datos y las acciones de negocio no están implementados.")
        self.assertContains(respuesta, "¿Olvidaste tu contraseña?")

    def test_inicios_de_cada_rol_sin_banner_de_desarrollo(self):
        delegacion = Delegacion.objects.create(nombre="Norte")
        cargo = Cargo.objects.create(nombre="Analista")
        for rol in ("Administrador", "Coordinador", "Delegado", "Funcionario"):
            with self.subTest(rol=rol):
                usuario = get_user_model().objects.create_user(
                    email=f"aviso-{rol.lower()}@example.com",
                    password="Clave-solo-pruebas-2026!",
                    first_name="Elena", last_name="Pérez", rol=rol,
                    delegacion=delegacion, cargo=cargo,
                )
                self.client.force_login(usuario)
                respuesta = self.client.get("/cuentas/inicio/")
                self.assertEqual(respuesta.status_code, 200)
                self.assertNotContains(
                    respuesta,
                    "Desarrollo: cuentas, Organización, actividades, pautas, períodos y agenda "
                    "de consulta disponibles según rol. Avisos, compromisos y auditoría general "
                    "no implementados. No está preparado para producción.",
                )
                self.assertContains(respuesta, 'action="/cuentas/salir/"')
                self.client.logout()
