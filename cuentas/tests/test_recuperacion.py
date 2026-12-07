"""Recuperación pública por correo sin modificar bases locales."""
import re
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import SESSION_KEY
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from cuentas.models import Usuario
from cuentas.validadores import Rol


@override_settings(
    MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class RecuperacionTests(TestCase):
    clave = "Anterior!Cauce-7284"
    nueva = " Nueva!Bruma-84_Cauce "

    def setUp(self):
        self.usuario = Usuario.objects.create_user(
            email="persona@example.com", password=self.clave,
            first_name="Persona", last_name="Prueba", rol=Rol.COORDINADOR,
        )
        self.ruta = reverse("cuentas:recuperar_contrasena")

    def enlace(self):
        self.client.post(self.ruta, {"email": self.usuario.email})
        self.assertEqual(len(mail.outbox), 1)
        mensaje = mail.outbox[0]
        self.assertEqual(mensaje.to, [self.usuario.email])
        self.assertEqual(mensaje.subject, "Recuperar contraseña · SGR")
        self.assertNotIn(self.clave, mensaje.body)
        return re.search(r"http://testserver(/\S+)", mensaje.body).group(1)

    def test_solicitud_generica_no_enumera_ni_modifica_identidad(self):
        antes = Usuario.objects.values().get(pk=self.usuario.pk)
        for correo, cantidad in [("persona@example.com", 1), ("nadie@example.com", 0)]:
            with self.subTest(correo=correo):
                mail.outbox = []
                respuesta = self.client.post(self.ruta, {"email": correo})
                self.assertRedirects(respuesta, reverse("cuentas:recuperacion_enviada"))
                self.assertContains(self.client.get(respuesta.url), "Si existe una cuenta activa")
                self.assertEqual(len(mail.outbox), cantidad)
                self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)
        self.assertContains(self.client.get(reverse("cuentas:login")), self.ruta)

    def test_inactiva_o_sin_clave_no_recibe_correo(self):
        for inutilizable in (False, True):
            if inutilizable:
                self.usuario.is_active = True
                self.usuario.set_unusable_password()
            else:
                self.usuario.is_active = False
            self.usuario.save()
            antes = Usuario.objects.values().get(pk=self.usuario.pk)
            respuesta = self.client.post(self.ruta, {"email": self.usuario.email})
            self.assertEqual(respuesta.status_code, 302)
            self.assertEqual(len(mail.outbox), 0)
            self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)

    def test_flujo_cambia_solo_password_revoca_sesion_y_token(self):
        otra = Client()
        otra.force_login(self.usuario)
        enlace = self.enlace()
        respuesta = self.client.get(enlace)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("set-password", respuesta.url)
        antes = Usuario.objects.values().get(pk=self.usuario.pk)
        resultado = self.client.post(respuesta.url, {
            "new_password1": self.nueva, "new_password2": self.nueva,
        })
        self.assertRedirects(resultado, reverse("cuentas:recuperacion_completa"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(self.nueva))
        despues = Usuario.objects.values().get(pk=self.usuario.pk)
        self.assertNotEqual(antes.pop("password"), despues.pop("password"))
        self.assertEqual(antes, despues)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertEqual(otra.get(reverse("cuentas:mi_cuenta")).status_code, 302)
        self.assertFalse(Client().get(enlace).context["validlink"])
        self.assertTrue(self.client.login(email=self.usuario.email, password=self.nueva))

    def test_formulario_y_errores_en_espanol_sin_filtrar_idioma(self):
        with translation.override("en"):
            destino = self.client.get(self.enlace()).url
            antes = Usuario.objects.values().get(pk=self.usuario.pk)
            casos = [
                (None, []),
                ("123", ["La contraseña es demasiado corta. Debe contener por lo menos 8 caracteres.",
                         "Esta contraseña es demasiado común.",
                         "Esta contraseña es completamente numérica."]),
                (self.nueva, ["Los dos campos de contraseña no coinciden."]),
            ]
            for primera, errores in casos:
                with self.subTest(primera=primera):
                    if primera is None:
                        respuesta = self.client.get(destino)
                    else:
                        respuesta = self.client.post(destino, {
                            "new_password1": primera,
                            "new_password2": "distinta" if primera == self.nueva else primera,
                        })
                    self.assertEqual(translation.get_language(), "en")
                    self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)
                    for texto in [
                        "Su contraseña no puede asemejarse tanto a su otra información personal.",
                        "Su contraseña debe contener al menos 8 caracteres.",
                        "Su contraseña no puede ser una clave utilizada comúnmente.",
                        "Su contraseña no puede ser completamente numérica.",
                        "Contraseña nueva", "Contraseña nueva (confirmación)",
                        "Para verificar, introduzca la misma contraseña anterior.",
                        *errores,
                    ]:
                        self.assertContains(respuesta, texto)
                    self.assertNotContains(respuesta, "Your password")
                    self.assertNotContains(respuesta, "New password")

    def test_claves_invalidas_no_mutan(self):
        destino = self.client.get(self.enlace()).url
        antes = Usuario.objects.values().get(pk=self.usuario.pk)
        for primera, segunda in [("123", "123"), (self.nueva, "distinta")]:
            respuesta = self.client.post(destino, {
                "new_password1": primera, "new_password2": segunda,
            })
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context["form"].errors)
            self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)

    def test_token_caducado_invalido_y_revocado_no_mutan(self):
        enlace = self.enlace()
        antes = Usuario.objects.values().get(pk=self.usuario.pk)
        with patch("django.contrib.auth.tokens.PasswordResetTokenGenerator._now",
                   return_value=timezone.now().replace(tzinfo=None) + timedelta(seconds=3601)):
            self.assertFalse(self.client.get(enlace).context["validlink"])
        self.assertFalse(self.client.get(enlace.rstrip("/") + "x/").context["validlink"])
        self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)
        for activo in (False, True):
            self.usuario.is_active = activo
            self.usuario.save(update_fields=["is_active"])
            self.assertFalse(self.client.get(enlace).context["validlink"])

    def test_csrf_en_solicitud_y_confirmacion(self):
        cliente = Client(enforce_csrf_checks=True)
        antes = Usuario.objects.values().get(pk=self.usuario.pk)
        self.assertEqual(cliente.post(self.ruta, {"email": self.usuario.email}).status_code, 403)
        destino = cliente.get(self.enlace()).url
        self.assertEqual(cliente.post(destino, {
            "new_password1": self.nueva, "new_password2": self.nueva,
        }).status_code, 403)
        self.assertEqual(Usuario.objects.values().get(pk=self.usuario.pk), antes)

    def test_revalida_si_la_cuenta_cambia_antes_de_guardar(self):
        destino = self.client.get(self.enlace()).url
        from cuentas.recuperacion import ConfirmarRecuperacion
        original = ConfirmarRecuperacion.form_valid

        def cambiar_y_guardar(vista, form):
            self.usuario.is_active = False
            self.usuario.save(update_fields=["is_active"])
            return original(vista, form)

        with patch.object(ConfirmarRecuperacion, "form_valid", cambiar_y_guardar):
            respuesta = self.client.post(destino, {
                "new_password1": self.nueva, "new_password2": self.nueva,
            })
        self.assertEqual(respuesta.status_code, 200)
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.is_active)
        self.assertTrue(self.usuario.check_password(self.clave))

    def test_fallo_smtp_no_revela_cuenta_ni_cambia_clave(self):
        with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("SMTP")):
            with self.assertLogs("django.contrib.auth", level="ERROR"):
                respuesta = self.client.post(self.ruta, {"email": self.usuario.email})
        self.assertRedirects(respuesta, reverse("cuentas:recuperacion_enviada"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(self.clave))

    def test_acceso_y_cambio_existentes_conservan_su_comportamiento(self):
        self.assertTrue(self.client.login(email=self.usuario.email, password=self.clave))
        self.assertEqual(self.client.get(reverse("cuentas:mi_cuenta")).status_code, 200)
        respuesta = self.client.post(reverse("cuentas:cambiar_contrasena"), {
            "old_password": self.clave, "new_password1": self.nueva,
            "new_password2": self.nueva,
        })
        self.assertRedirects(respuesta, reverse("cuentas:mi_cuenta"))
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password(self.nueva))
