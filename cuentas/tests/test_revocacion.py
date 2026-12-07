"""Revocación en la siguiente resolución, incluso al reutilizar cookies antiguas."""

from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import models, transaction
from django.test import Client, TestCase, override_settings


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class RevocacionSesionTests(TestCase):
    clave = "Faro!Bruma-73_Cauce"

    def setUp(self):
        self.usuario = get_user_model().objects.create_user(
            email="ana@example.com", password=self.clave,
            first_name="Ana", last_name="Pérez", rol="Coordinador",
        )

    def version(self, usuario=None):
        usuario = usuario or self.usuario
        self.assertTrue(hasattr(usuario, "version_sesion"), "Falta la versión persistida de sesión.")
        return usuario.version_sesion

    def cambiar_estado(self, activo):
        self.usuario.refresh_from_db()
        self.usuario.is_active = activo
        self.usuario.save(update_fields=["is_active"])
        self.usuario.refresh_from_db()

    def cliente_autenticado(self):
        cliente = Client()
        cliente.force_login(self.usuario)
        return cliente

    def reproducir_cookie(self, cookie):
        cliente = Client()
        cliente.cookies[settings.SESSION_COOKIE_NAME] = cookie
        respuesta = cliente.get("/cuentas/inicio/")
        self.assertRedirects(respuesta, "/login/?next=/cuentas/inicio/", fetch_redirect_response=False)
        self.assertNotIn("_auth_user_id", cliente.session)

    def test_version_persistida_entera_no_editable(self):
        try:
            campo = get_user_model()._meta.get_field("version_sesion")
        except FieldDoesNotExist:
            self.fail("Falta el campo version_sesion para la revocación persistente.")
        self.assertIsInstance(campo, models.IntegerField)
        self.assertFalse(campo.editable)
        self.assertFalse(campo.null)
        self.assertGreaterEqual(self.version(), 0)

    def test_hash_cambia_por_version_y_por_contrasena(self):
        original = self.usuario.get_session_auth_hash()
        self.usuario.version_sesion = self.version() + 1
        por_version = self.usuario.get_session_auth_hash()
        self.assertNotEqual(original, por_version)
        self.usuario.set_password("Otra!Clave-84_Cauce")
        self.assertNotEqual(por_version, self.usuario.get_session_auth_hash())

    def test_hash_respeta_secret_explicito_y_claves_de_respaldo(self):
        self.version()
        with override_settings(SECRET_KEY="actual", SECRET_KEY_FALLBACKS=["anterior"]):
            respaldo = list(self.usuario.get_session_auth_fallback_hash())
            self.assertEqual(respaldo, [self.usuario._get_session_auth_hash(secret="anterior")])
            self.assertNotEqual(respaldo[0], self.usuario.get_session_auth_hash())
            self.usuario.version_sesion += 1
            self.assertNotEqual(respaldo, list(self.usuario.get_session_auth_fallback_hash()))

    def test_rotacion_secret_con_respaldo_conserva_sesion_valida(self):
        with override_settings(SECRET_KEY="anterior", SECRET_KEY_FALLBACKS=[]):
            cliente = self.cliente_autenticado()
        with override_settings(SECRET_KEY="actual", SECRET_KEY_FALLBACKS=["anterior"]):
            self.assertEqual(cliente.get("/cuentas/inicio/").status_code, 200)

    def test_desactivar_revoca_en_siguiente_peticion(self):
        cliente = self.cliente_autenticado()
        cookie = cliente.cookies[settings.SESSION_COOKIE_NAME].value
        self.cambiar_estado(False)
        self.reproducir_cookie(cookie)

    def test_reactivar_no_revive_dos_cookies_sin_peticion_intermedia(self):
        clientes = [self.cliente_autenticado(), self.cliente_autenticado()]
        cookies = [cliente.cookies[settings.SESSION_COOKIE_NAME].value for cliente in clientes]
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        for cookie in cookies:
            with self.subTest(cookie=cookie):
                self.reproducir_cookie(cookie)
        nuevo = Client()
        respuesta = nuevo.post("/login/", {"username": self.usuario.email, "password": self.clave})
        self.assertRedirects(respuesta, "/cuentas/inicio/", fetch_redirect_response=False)
        self.assertEqual(nuevo.get("/cuentas/inicio/").status_code, 200)

    def test_cookie_con_secret_anterior_no_elude_revocacion(self):
        with override_settings(SECRET_KEY="anterior", SECRET_KEY_FALLBACKS=[]):
            cookie = self.cliente_autenticado().cookies[settings.SESSION_COOKIE_NAME].value
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        with override_settings(SECRET_KEY="actual", SECRET_KEY_FALLBACKS=["anterior"]):
            self.reproducir_cookie(cookie)

    def test_cambio_contrasena_revoca_cookie_anterior(self):
        cookie = self.cliente_autenticado().cookies[settings.SESSION_COOKIE_NAME].value
        self.usuario.set_password("Otra!Clave-84_Cauce")
        self.usuario.save(update_fields=["password"])
        self.reproducir_cookie(cookie)

    def test_cada_transicion_incrementa_exactamente_una_version(self):
        inicial = self.version()
        self.cambiar_estado(False)
        self.assertEqual(self.version(), inicial + 1)
        self.cambiar_estado(True)
        self.assertEqual(self.version(), inicial + 2)

    def test_estado_sin_cambio_y_guardado_ordinario_no_incrementan(self):
        inicial = self.version()
        self.cambiar_estado(True)
        self.usuario.first_name = "Elena"
        self.usuario.save()
        self.usuario.refresh_from_db()
        self.assertEqual(self.version(), inicial)

    def test_estado_excluido_de_guardado_parcial_no_incrementa(self):
        inicial = self.version()
        self.usuario.is_active = False
        self.usuario.first_name = "Elena"
        self.usuario.save(update_fields=["first_name"])
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.assertEqual(self.version(), inicial)
        self.assertEqual(self.usuario.first_name, "Elena")

    def test_guardado_parcial_valida_estado_persistido_y_no_campos_excluidos(self):
        inicial = self.version()
        self.usuario.email = "sin-arroba"
        self.usuario.rol = "Funcionario"
        self.usuario.is_active = False
        self.usuario.save(update_fields=["is_active"])
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.is_active)
        self.assertEqual(self.usuario.email, "ana@example.com")
        self.assertEqual(self.usuario.rol, "Coordinador")
        self.assertEqual(self.version(), inicial + 1)

    def test_version_manipulada_no_se_persiste_ni_restaura_hash(self):
        inicial = self.version()
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        for valor in (-1, inicial, inicial + 100):
            with self.subTest(valor=valor):
                usuario = get_user_model().objects.get(pk=self.usuario.pk)
                usuario.version_sesion = valor
                try:
                    usuario.save()
                except (ValidationError, ValueError):
                    pass
                usuario.refresh_from_db()
                self.assertEqual(self.version(usuario), inicial + 2)

    def test_version_manipulada_en_guardado_parcial_no_se_persiste(self):
        inicial = self.version()
        self.usuario.version_sesion = inicial + 100
        try:
            self.usuario.save(update_fields=["version_sesion"])
        except (ValidationError, ValueError):
            pass
        self.usuario.refresh_from_db()
        self.assertEqual(self.version(), inicial)

    def test_guardado_completo_obsoleto_no_revive_cookie(self):
        inicial = self.version()
        obsoleto = get_user_model().objects.get(pk=self.usuario.pk)
        cookie = self.cliente_autenticado().cookies[settings.SESSION_COOKIE_NAME].value
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        obsoleto.first_name = "Elena"
        obsoleto.save()
        self.usuario.refresh_from_db()
        self.assertEqual(self.version(), inicial + 2)
        self.reproducir_cookie(cookie)

    def test_transicion_obsoleta_incrementa_version_autoritativa(self):
        inicial = self.version()
        obsoleto = get_user_model().objects.get(pk=self.usuario.pk)
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        obsoleto.is_active = False
        obsoleto.save(update_fields=["is_active"])
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.is_active)
        self.assertEqual(self.version(), inicial + 3)

    def test_update_rechaza_campos_protegidos_sin_escritura(self):
        for cambios in ({"is_active": False}, {"version_sesion": 99}):
            with self.subTest(cambios=cambios):
                if "version_sesion" in cambios:
                    self.version()
                with self.assertRaisesRegex((ValidationError, ValueError), "(?i)(activ|versi|sesi|masiv|proteg)"):
                    get_user_model().objects.filter(pk=self.usuario.pk).update(**cambios)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)

    def test_bulk_update_rechaza_campos_protegidos_sin_escritura(self):
        for campo, valor in (("is_active", False), ("version_sesion", 99)):
            with self.subTest(campo=campo):
                if campo == "version_sesion":
                    self.version()
                setattr(self.usuario, campo, valor)
                with self.assertRaisesRegex((ValidationError, ValueError), "(?i)(activ|versi|sesi|masiv|proteg)"):
                    get_user_model().objects.bulk_update([self.usuario], [campo])
                self.usuario.refresh_from_db()
                self.assertTrue(self.usuario.is_active)

    def test_escritura_masiva_no_protegida_sigue_disponible(self):
        inicial = self.version()
        get_user_model().objects.filter(pk=self.usuario.pk).update(first_name="Elena")
        self.usuario.refresh_from_db()
        self.usuario.last_name = "Gómez"
        get_user_model().objects.bulk_update([self.usuario], ["last_name"])
        self.usuario.refresh_from_db()
        self.assertEqual((self.usuario.first_name, self.usuario.last_name), ("Elena", "Gómez"))
        self.assertEqual(self.version(), inicial)

    def test_validacion_fallida_no_persiste_estado_ni_version(self):
        inicial = self.version()
        self.usuario.is_active = False
        self.usuario.rol = "Funcionario"
        with self.assertRaises(ValidationError):
            self.usuario.save()
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.assertEqual(self.version(), inicial)

    def test_rollback_revierte_estado_version_y_mantiene_sesion(self):
        inicial = self.version()
        cliente = self.cliente_autenticado()
        with self.assertRaisesRegex(RuntimeError, "fallo posterior"):
            with transaction.atomic():
                self.cambiar_estado(False)
                self.assertEqual(self.version(), inicial + 1)
                raise RuntimeError("fallo posterior")
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.assertEqual(self.version(), inicial)
        self.assertEqual(cliente.get("/cuentas/inicio/").status_code, 200)

    def test_guardado_obsoleto_no_reactiva_estado_cambiado(self):
        obsoleto = get_user_model().objects.get(pk=self.usuario.pk)
        self.cambiar_estado(False)
        obsoleto.first_name = "Elena"
        with self.assertRaises(ValidationError):
            obsoleto.save()
        self.usuario.refresh_from_db()
        self.assertFalse(self.usuario.is_active)

    def test_cas_sin_fila_coincidente_falla_sin_persistir(self):
        inicial = self.version()
        consulta = type(get_user_model().objects.all())
        self.assertTrue(hasattr(consulta, "_actualizar_estado"), "Falta la escritura CAS de estado.")
        filas = get_user_model().objects.filter(
            pk=self.usuario.pk, version_sesion=inicial + 1, is_active=True,
        )._actualizar_estado(activo=False, version=inicial + 2)
        self.assertEqual(filas, 0)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.usuario.is_active = False
        with patch.object(consulta, "_actualizar_estado", return_value=0):
            with self.assertRaises(ValidationError):
                self.usuario.save(update_fields=["is_active"])
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.assertEqual(self.version(), inicial)

    def test_fallo_de_guardado_posterior_a_cas_revierte_version(self):
        inicial = self.version()
        self.usuario.is_active = False
        self.usuario.first_name = "Elena"
        with patch.object(models.Model, "save", side_effect=RuntimeError("fallo de escritura")):
            with self.assertRaisesRegex(RuntimeError, "fallo de escritura"):
                self.usuario.save()
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.is_active)
        self.assertEqual(self.usuario.first_name, "Ana")
        self.assertEqual(self.version(), inicial)

    def test_instancia_nueva_con_pk_existente_no_reinicia_version(self):
        self.cambiar_estado(False)
        self.cambiar_estado(True)
        version = self.version()
        reemplazo = get_user_model()(
            pk=self.usuario.pk, email="reemplazo@example.com", password=self.usuario.password,
            first_name="Elena", last_name="Pérez", rol="Coordinador",
        )
        with self.assertRaises(ValidationError):
            reemplazo.save()
        self.usuario.refresh_from_db()
        self.assertEqual(self.version(), version)
        self.assertEqual(self.usuario.first_name, "Ana")
