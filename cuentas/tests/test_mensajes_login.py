"""Spanish login feedback at the rendered HTTP boundary."""

from html.parser import HTMLParser

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import translation

from organizacion.models import Cargo, Delegacion


class LoginElements(HTMLParser):
    def __init__(self, response):
        super().__init__()
        self.elements = []
        self.feed(response.content.decode(response.charset))

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

    def named(self, tag, attribute, value):
        return [attrs for name, attrs in self.elements
                if name == tag and attrs.get(attribute) == value]


@override_settings(
    LANGUAGE_CODE="en-us",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class MensajesLoginTests(TestCase):
    password = "Faro!Bruma-73_Cauce"
    required = "Este campo es obligatorio."
    invalid_email = "Ingrese un correo electrónico válido."
    invalid_login = "El correo o la contraseña no son válidos."

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            email="ana@example.com", password=cls.password,
            first_name="Ana", last_name="Pérez", rol="Coordinador",
        )
        cls.inactive = get_user_model().objects.create_user(
            email="inactiva@example.com", password=cls.password,
            first_name="Inés", last_name="Pérez", rol="Coordinador", is_active=False,
        )

    def post(self, username, password=None, **extra):
        with translation.override("en"):
            response = self.client.post("/login/", {
                "username": username,
                "password": self.password if password is None else password,
                **extra,
            })
            self.assertEqual(translation.get_language(), "en")
            return response

    def assert_field_error(self, response, field, message):
        self.assertEqual(response.status_code, 200)
        self.assertIn(field, response.context["form"].errors)
        self.assertEqual(list(response.context["form"].errors[field]), [message])
        elements = LoginElements(response)
        field_id = f"id_{field}"
        inputs = elements.named("input", "id", field_id)
        self.assertEqual(len(inputs), 1)
        self.assertEqual(inputs[0].get("aria-invalid"), "true")
        self.assertIn(f"{field_id}_error", inputs[0].get("aria-describedby", "").split())
        self.assertEqual(len(elements.named("label", "for", field_id)), 1)
        self.assertEqual(len(elements.named("ul", "id", f"{field_id}_error")), 1)
        self.assertContains(response, '<div class="emsg" role="alert">')
        self.assertContains(response, message)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_required_fields_are_spanish_and_associated(self):
        response = self.post("", "")
        for field in ("username", "password"):
            with self.subTest(field=field):
                self.assert_field_error(response, field, self.required)
        self.assertFalse(response.context["form"].non_field_errors())

    def test_invalid_email_is_a_spanish_field_error(self):
        for email in ("sin-arroba", "ana@", "ana@@example.com", "ana@example com"):
            with self.subTest(email=email):
                response = self.post(email)
                self.assert_field_error(response, "username", self.invalid_email)
                self.assertFalse(response.context["form"].non_field_errors())
                self.assertNotContains(response, self.password)

    def test_email_length_feedback_and_exact_boundary(self):
        domain = "b" * 63 + "." + "c" * 63 + "." + "d" * 57 + ".com"
        email = "a" * 64 + "@" + domain
        self.assertEqual(len(email), 254)
        response = self.post(email)
        self.assertNotIn("username", response.context["form"].errors)
        self.assertEqual(list(response.context["form"].non_field_errors()), [self.invalid_login])
        response = self.post(email.replace(".com", "d.com"))
        self.assert_field_error(
            response, "username", "El correo electrónico no puede superar los 254 caracteres.",
        )
        self.assertFalse(response.context["form"].non_field_errors())

    def test_null_character_feedback_is_spanish(self):
        response = self.post(self.user.email, "secret\x00value")
        self.assert_field_error(response, "password", "No se permiten caracteres nulos.")
        self.assertNotContains(response, "secret")

    def test_credentials_share_generic_accessible_banner(self):
        for email, password in (
            (self.user.email, "incorrect-secret"),
            (self.inactive.email, self.password),
            ("desconocida@example.com", self.password),
        ):
            with self.subTest(email=email):
                response = self.post(email, password)
                self.assertEqual(response.status_code, 200)
                form = response.context["form"]
                self.assertEqual(list(form.non_field_errors()), [self.invalid_login])
                self.assertEqual(set(form.errors), {"__all__"})
                self.assertContains(response, '<div class="banner bad" role="alert">')
                self.assertContains(response, self.invalid_login)
                self.assertNotContains(response, password)
                elements = LoginElements(response)
                password_input = elements.named("input", "name", "password")[0]
                self.assertFalse(password_input.get("value"))
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_get_defers_validation_to_server_without_errors(self):
        with translation.override("en"):
            response = self.client.get("/login/")
            self.assertEqual(translation.get_language(), "en")
        elements = LoginElements(response)
        forms = elements.named("form", "action", "/login/")
        self.assertEqual(len(forms), 1)
        self.assertIn("novalidate", forms[0])
        self.assertFalse(response.context["form"].errors)
        self.assertNotContains(response, 'role="alert"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_invalid_post_preserves_email_and_next_but_not_password(self):
        response = self.post(self.user.email, "private-secret", next="/cuentas/inicio/?vista=resumen")
        elements = LoginElements(response)
        self.assertEqual(elements.named("input", "name", "username")[0]["value"], self.user.email)
        self.assertEqual(
            elements.named("input", "name", "next")[0]["value"],
            "/cuentas/inicio/?vista=resumen",
        )
        self.assertNotContains(response, "private-secret")

    def test_valid_login_for_all_roles_keeps_normalization_and_password_spaces(self):
        delegation = Delegacion.objects.create(nombre="Norte")
        position = Cargo.objects.create(nombre="Analista")
        for role in ("Administrador", "Coordinador", "Delegado", "Funcionario"):
            with self.subTest(role=role):
                self.client.logout()
                user = get_user_model().objects.create_user(
                    email=f"{role.lower()}@example.com", password="  " + self.password + "  ",
                    first_name="Elena", last_name="Pérez", rol=role,
                    delegacion=delegation, cargo=position,
                )
                response = self.post("  " + user.email.upper() + "  ", "  " + self.password + "  ")
                self.assertRedirects(response, "/cuentas/inicio/", fetch_redirect_response=False)
                self.assertEqual(self.client.session["_auth_user_id"], str(user.pk))
