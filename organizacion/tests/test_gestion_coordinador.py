"""Coordinación mantiene delegaciones, nunca cargos ni cuentas administrativas."""
from django.test import TestCase, override_settings
from django.urls import reverse
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Delegacion, Cargo


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GestionCoordinadorTests(TestCase):
    def test_delegaciones_sin_borrado_y_limites(self):
        actor = Usuario.objects.create_user(email="coord@example.com", password="Clave!Prueba873",
            first_name="Ana", last_name="Pruebas", rol=Rol.COORDINADOR)
        self.client.force_login(actor)
        self.assertEqual(self.client.get(reverse("organizacion:delegacion_list")).status_code, 200)
        respuesta = self.client.post(reverse("organizacion:delegacion_create"), {"nombre": "Norte", "activa": "on"})
        self.assertRedirects(respuesta, reverse("organizacion:delegacion_list"))
        obj = Delegacion.objects.get(nombre="Norte")
        self.assertEqual(self.client.post(reverse("organizacion:delegacion_update", args=[obj.pk]), {"nombre": "Nuevo"}).status_code, 302)
        for accion, esperado in (("delete", False), ("activar", True)):
            url = reverse(f"organizacion:delegacion_{accion}", args=[obj.pk])
            self.assertEqual(self.client.get(url).status_code, 405)
            self.assertEqual(self.client.post(url).status_code, 302)
            obj.refresh_from_db()
            self.assertEqual(obj.activa, esperado)
            self.assertEqual(obj.nombre, "Nuevo")
        antes = list(Delegacion.objects.values()), list(Usuario.objects.values())
        for nombre in ("organizacion:cargo_list", "organizacion:cargo_create", "cuentas:usuarios_list"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)
        self.assertEqual((list(Delegacion.objects.values()), list(Usuario.objects.values())), antes)
        self.assertEqual(Cargo.objects.count(), 0)
