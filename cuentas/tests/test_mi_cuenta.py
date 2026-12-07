"""Own profile and password changes across the four product roles."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import HASH_SESSION_KEY, SESSION_KEY
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import OperationalError
from django.http import HttpResponse
from django.test import Client, RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import translation

from organizacion.models import Cargo, Delegacion
from ..models import Usuario
from ..validadores import Rol


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasMiCuenta(TestCase):
    clave = " Clave-fixture!7824 "
    nueva = " Nueva!Bruma-84_Cauce "

    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre="Delegación de pruebas")
        cls.cargo = Cargo.objects.create(nombre="Cargo de pruebas")
        cls.usuarios = []
        for rol in Rol.values:
            cls.usuarios.append(Usuario.objects.create_user(
                email=f"{rol.lower()}@example.com", password=cls.clave,
                first_name=rol, last_name="Pruebas", rol=rol,
                delegacion=cls.delegacion if rol in (Rol.DELEGADO, Rol.FUNCIONARIO) else None,
                cargo=cls.cargo if rol == Rol.FUNCIONARIO else None,
            ))

    def setUp(self):
        self.usuario = self.usuarios[0]

    def ruta(self, nombre="mi_cuenta"):
        try:
            return reverse(f"cuentas:{nombre}")
        except NoReverseMatch:
            self.fail(f"Missing own-account route cuentas:{nombre}.")

    def datos(self, **cambios):
        return dict(old_password=self.clave, new_password1=self.nueva,
                    new_password2=self.nueva, **cambios)

    def estado(self, usuario=None):
        return Usuario.objects.filter(pk=(usuario or self.usuario).pk).values().get()

    def acceder(self, usuario=None, cliente=None):
        (cliente or self.client).force_login(usuario or self.usuario)

    def servicio(self, actor=None, hash_sesion=None, actual=None, nueva=None):
        from .. import servicios
        cambiar = getattr(servicios, "cambiar_contrasena_propia", None)
        self.assertIsNotNone(cambiar, "Missing serialized own-password service.")
        actor = actor or self.usuario
        return cambiar(actor, hash_sesion or actor.get_session_auth_hash(),
                       self.clave if actual is None else actual,
                       self.nueva if nueva is None else nueva)

    def test_rutas_sin_identificador(self):
        self.assertEqual(self.ruta(), "/cuentas/mi-cuenta/")
        self.assertEqual(self.ruta("cambiar_contrasena"), "/cuentas/mi-cuenta/contrasena/")

    def test_perfil_propio_solo_lectura_para_cuatro_roles(self):
        for usuario in self.usuarios:
            with self.subTest(rol=usuario.rol):
                self.acceder(usuario)
                antes = self.estado(usuario)
                respuesta = self.client.get(self.ruta(), {"pk": self.usuarios[-1].pk})
                self.assertEqual(respuesta.status_code, 200)
                self.assertTemplateUsed(respuesta, "cuentas/mi_cuenta.html")
                self.assertContains(respuesta, usuario.email)
                for otro in self.usuarios:
                    if otro.pk != usuario.pk:
                        self.assertNotContains(respuesta, otro.email)
                self.assertContains(respuesta, usuario.get_full_name())
                self.assertContains(respuesta, usuario.rol)
                self.assertContains(respuesta, usuario.delegacion.nombre if usuario.delegacion else "Sin asignar")
                if usuario.cargo:
                    self.assertContains(respuesta, usuario.cargo.nombre)
                self.assertEqual(set(respuesta.context["form"].fields),
                                 {"old_password", "new_password1", "new_password2"})
                for campo in ("email", "rol", "delegacion", "cargo", "is_active"):
                    self.assertNotContains(respuesta, f'name="{campo}"')
                self.assertEqual(self.estado(usuario), antes)
                self.assertContains(self.client.get(reverse("cuentas:inicio"), follow=True),
                                    f'href="{self.ruta()}"')

    def test_cambio_propio_para_cuatro_roles_sin_otros_campos(self):
        for usuario in self.usuarios:
            with self.subTest(rol=usuario.rol):
                self.acceder(usuario)
                antes = self.estado(usuario)
                respuesta = self.client.post(self.ruta("cambiar_contrasena"), self.datos())
                self.assertRedirects(respuesta, self.ruta())
                despues = self.estado(usuario)
                self.assertNotEqual(despues.pop("password"), antes.pop("password"))
                self.assertEqual(despues, antes)
                usuario.refresh_from_db()
                self.assertTrue(usuario.check_password(self.nueva))
                self.assertFalse(usuario.check_password(self.nueva.strip()))

    def test_campos_forjados_no_mutan_ninguna_cuenta(self):
        self.acceder()
        antes = list(Usuario.objects.order_by("pk").values())
        for campo in ("pk", "user_id", "email", "first_name", "last_name", "rol",
                      "delegacion", "cargo", "is_active", "is_staff", "is_superuser",
                      "version_sesion", "password", "groups", "user_permissions"):
            with self.subTest(campo=campo):
                respuesta = self.client.post(self.ruta("cambiar_contrasena"), self.datos(**{campo: "999"}))
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context["form"].non_field_errors())
                self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_errores_de_clave_no_mutan_ni_rotan_sesion(self):
        self.acceder()
        antes = self.estado()
        sesion = self.client.session.session_key
        casos = [dict(old_password="incorrecta"), dict(old_password=self.clave.strip()),
                 dict(new_password2="Otra!Clave-84"), dict(new_password1="123", new_password2="123"),
                 dict(old_password=""), dict(new_password1="", new_password2="")]
        for cambios in casos:
            with self.subTest(cambios=cambios):
                datos = self.datos()
                datos.update(cambios)
                respuesta = self.client.post(self.ruta("cambiar_contrasena"), datos)
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context["form"].errors)
                self.assertEqual(self.estado(), antes)
                self.assertEqual(self.client.session.session_key, sesion)
                self.assertNotContains(respuesta, f'value="{self.nueva}"')

    def test_errores_django_en_espanol_con_idioma_activo_ingles(self):
        self.acceder()
        antes = self.estado()
        sesion = self.client.session.session_key
        casos = [
            ({campo: "" for campo in ("old_password", "new_password1", "new_password2")},
             "required", "Este campo es obligatorio."),
            ({"old_password": "incorrecta"}, "password_incorrect",
             "Su contraseña antigua es incorrecta. Por favor, vuelva a introducirla."),
            ({"new_password2": "Otra!Clave-84"}, "password_mismatch",
             "Los dos campos de contraseña no coinciden."),
            ({"new_password1": "Ab!7", "new_password2": "Ab!7"}, "password_too_short",
             "La contraseña es demasiado corta. Debe contener por lo menos 8 caracteres."),
            ({"new_password1": "password", "new_password2": "password"}, "password_too_common",
             "Esta contraseña es demasiado común."),
            ({"new_password1": "839274610582", "new_password2": "839274610582"},
             "password_entirely_numeric", "Esta contraseña es completamente numérica."),
            ({"new_password1": self.usuario.email, "new_password2": self.usuario.email},
             "password_too_similar", "La contraseña es demasiado similar a la de correo."),
        ]
        with translation.override("en"):
            self.assertEqual(translation.get_language(), "en")
            for cambios, codigo, mensaje in casos:
                with self.subTest(codigo=codigo):
                    datos = self.datos()
                    datos.update(cambios)
                    respuesta = self.client.post(self.ruta("cambiar_contrasena"), datos)
                    self.assertContains(respuesta, mensaje)
                    errores = respuesta.context["form"].errors.as_data()
                    self.assertIn(codigo, [error.code for lista in errores.values() for error in lista])
                    if codigo == "required":
                        self.assertEqual(set(errores), {"old_password", "new_password1", "new_password2"})
                        self.assertEqual(respuesta.content.decode().count(mensaje), 3)
                    self.assertEqual(self.estado(), antes)
                    self.assertEqual(self.client.session.session_key, sesion)
                    self.assertEqual(translation.get_language(), "en")

    def test_ayudas_espanolas_en_get_y_post_sin_cambiar_formulario_administrativo(self):
        from ..formularios import FormularioCrearUsuario
        self.acceder()
        ayudas = (
            "Su contraseña no puede asemejarse tanto a su otra información personal.",
            "Su contraseña debe contener al menos 8 caracteres.",
            "Su contraseña no puede ser una clave utilizada comúnmente.",
            "Su contraseña no puede ser completamente numérica.",
            "Repita exactamente la contraseña, incluidos sus espacios.",
        )
        with translation.override("en"):
            for metodo, nombre in (("get", "mi_cuenta"), ("post", "cambiar_contrasena")):
                with self.subTest(metodo=metodo):
                    respuesta = getattr(self.client, metodo)(self.ruta(nombre))
                    for ayuda in ayudas:
                        self.assertContains(respuesta, ayuda)
                    self.assertEqual(translation.get_language(), "en")
                    self.assertIn(
                        "Su contraseña debe contener al menos 8 caracteres.",
                        FormularioCrearUsuario().fields["contrasena1"].help_text,
                    )
                    self.assertNotIn(
                        "Your password", FormularioCrearUsuario().fields["contrasena1"].help_text,
                    )

    def test_errores_del_servicio_se_resuelven_en_espanol_sin_filtrar_idioma(self):
        from django.contrib.auth.password_validation import CommonPasswordValidator
        self.acceder()
        antes = self.estado()
        sesion = self.client.session.session_key

        def rechazar(*args):
            self.assertEqual(translation.get_language(), "es")
            CommonPasswordValidator().validate("password")

        with translation.override("en"):
            with patch("cuentas.views.cambiar_contrasena_propia", side_effect=rechazar):
                respuesta = self.client.post(self.ruta("cambiar_contrasena"), self.datos())
            self.assertContains(respuesta, "Esta contraseña es demasiado común.")
            self.assertTrue(respuesta.context["form"].non_field_errors())
            self.assertEqual(translation.get_language(), "en")
            self.assertEqual(self.estado(), antes)
            self.assertEqual(self.client.session.session_key, sesion)

    def test_anonimo_redirigido_en_ambas_rutas(self):
        for nombre, metodo in (("mi_cuenta", "get"), ("cambiar_contrasena", "post")):
            ruta = self.ruta(nombre)
            self.assertRedirects(getattr(self.client, metodo)(ruta),
                                 f"/login/?next={ruta}", fetch_redirect_response=False)

    def test_inactivo_y_reactivado_no_recuperan_sesion(self):
        for reactivar in (False, True):
            for nombre, metodo in (("mi_cuenta", "get"), ("cambiar_contrasena", "post")):
                with self.subTest(reactivar=reactivar, nombre=nombre):
                    self.usuario.refresh_from_db()
                    self.usuario.is_active = True
                    self.usuario.save(update_fields=["is_active"])
                    self.acceder()
                    self.usuario.is_active = False
                    self.usuario.save(update_fields=["is_active"])
                    if reactivar:
                        self.usuario.is_active = True
                        self.usuario.save(update_fields=["is_active"])
                    antes = self.estado()
                    respuesta = getattr(self.client, metodo)(self.ruta(nombre), self.datos())
                    self.assertEqual(respuesta.status_code, 302)
                    self.assertNotIn(SESSION_KEY, self.client.session)
                    self.assertEqual(self.estado(), antes)

    def test_metodos_no_permitidos_no_mutan(self):
        self.acceder()
        antes = self.estado()
        for nombre, metodos in (("mi_cuenta", ("post", "put", "delete", "head")),
                                ("cambiar_contrasena", ("get", "put", "delete", "head"))):
            for metodo in metodos:
                with self.subTest(nombre=nombre, metodo=metodo):
                    self.assertEqual(getattr(self.client, metodo)(self.ruta(nombre)).status_code, 405)
                    self.assertEqual(self.estado(), antes)

    def test_csrf_real_rechaza_sin_token_y_acepta_token(self):
        cliente = Client(enforce_csrf_checks=True)
        self.acceder(cliente=cliente)
        antes = self.estado()
        ruta = self.ruta("cambiar_contrasena")
        self.assertEqual(cliente.post(ruta, self.datos()).status_code, 403)
        self.assertEqual(self.estado(), antes)
        self.assertEqual(cliente.get(self.ruta()).status_code, 200)
        datos = self.datos(csrfmiddlewaretoken=cliente.cookies[settings.CSRF_COOKIE_NAME].value)
        self.assertRedirects(cliente.post(ruta, datos), self.ruta())

    def test_rota_actual_y_revoca_cookie_capturada_y_otro_cliente(self):
        self.acceder()
        otro = Client()
        self.acceder(cliente=otro)
        anterior = self.client.cookies[settings.SESSION_COOKIE_NAME].value
        hash_anterior = self.client.session[HASH_SESSION_KEY]
        self.assertRedirects(self.client.post(self.ruta("cambiar_contrasena"), self.datos()), self.ruta())
        self.assertNotEqual(self.client.session.session_key, anterior)
        self.assertNotEqual(self.client.session[HASH_SESSION_KEY], hash_anterior)
        self.assertEqual(self.client.get(self.ruta()).status_code, 200)
        capturado = Client()
        capturado.cookies[settings.SESSION_COOKIE_NAME] = anterior
        for cliente in (capturado, otro):
            respuesta = cliente.post(self.ruta("cambiar_contrasena"), self.datos())
            self.assertEqual(respuesta.status_code, 302)
            self.assertNotIn(SESSION_KEY, cliente.session)

    def test_servicio_relee_actor_y_solo_guarda_password(self):
        self.usuario.email = "forjado@example.com"
        self.usuario.rol = Rol.FUNCIONARIO
        self.usuario.is_staff = True
        antes = self.estado()
        actualizado = self.servicio()
        self.assertEqual(actualizado.email, antes["email"])
        despues = self.estado()
        antes.pop("password")
        despues.pop("password")
        self.assertEqual(despues, antes)

    def test_conserva_banderas_tecnicas_y_datos_de_sesion(self):
        self.usuario.is_staff = True
        self.usuario.is_superuser = True
        self.usuario.save(update_fields=["is_staff", "is_superuser"])
        self.acceder()
        sesion = self.client.session
        sesion["rol"] = Rol.FUNCIONARIO
        sesion["preferencia"] = "conservar"
        sesion.save()
        antes = self.estado()
        self.assertRedirects(self.client.post(self.ruta("cambiar_contrasena"), self.datos()), self.ruta())
        despues = self.estado()
        antes.pop("password")
        despues.pop("password")
        self.assertEqual(despues, antes)
        self.assertEqual(self.client.session["rol"], Rol.FUNCIONARIO)
        self.assertEqual(self.client.session["preferencia"], "conservar")
        self.assertContains(self.client.get(self.ruta()), self.usuario.rol)

    def test_servicio_rechaza_actor_inactivo_eliminado_y_anonimo(self):
        from django.contrib.auth.models import AnonymousUser
        for actor in (AnonymousUser(), Usuario(pk=999999), self.usuario):
            with self.subTest(actor=type(actor).__name__, pk=actor.pk):
                if actor is self.usuario:
                    persistido = Usuario.objects.get(pk=actor.pk)
                    persistido.is_active = False
                    persistido.save(update_fields=["is_active"])
                antes = list(Usuario.objects.order_by("pk").values())
                with self.assertRaises(PermissionDenied):
                    self.servicio(actor=actor, hash_sesion="invalid")
                self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_servicio_rechaza_hash_obsoleto_tras_clave_o_reactivacion(self):
        from ..servicios import ConflictoUsuario
        for cambio in ("password", "is_active"):
            with self.subTest(cambio=cambio):
                self.usuario.refresh_from_db()
                hash_anterior = self.usuario.get_session_auth_hash()
                vigente = Usuario.objects.get(pk=self.usuario.pk)
                if cambio == "password":
                    vigente.set_password("Otra!Clave-95_Faro")
                    vigente.save(update_fields=["password"])
                else:
                    vigente.is_active = False
                    vigente.save(update_fields=["is_active"])
                    vigente.is_active = True
                    vigente.save(update_fields=["is_active"])
                antes = self.estado()
                with self.assertRaises(ConflictoUsuario):
                    self.servicio(hash_sesion=hash_anterior)
                self.assertEqual(self.estado(), antes)

    def test_servicio_revalida_actual_y_validadores(self):
        antes = self.estado()
        for actual, nueva in (("incorrecta", self.nueva), (self.clave, "123")):
            with self.subTest(actual=actual, nueva=nueva):
                with self.assertRaises(ValidationError):
                    self.servicio(actual=actual, nueva=nueva)
                self.assertEqual(self.estado(), antes)

    def test_conflicto_http_entre_validacion_y_escritura(self):
        from ..servicios import ConflictoUsuario
        from .. import views
        self.assertTrue(hasattr(views, "cambiar_contrasena_propia"), "Missing own-password view service.")
        self.acceder()
        antes = self.estado()
        with patch("cuentas.views.cambiar_contrasena_propia", side_effect=ConflictoUsuario()):
            respuesta = self.client.post(self.ruta("cambiar_contrasena"), self.datos())
        self.assertEqual(respuesta.status_code, 409)
        self.assertTrue(respuesta.context["form"].non_field_errors())
        self.assertEqual(self.estado(), antes)

    def test_fallo_despues_de_escritura_revierte_y_devuelve_409(self):
        self.acceder()
        antes = self.estado()
        sesion = self.client.session.session_key
        guardar = Usuario.save

        def fallo(usuario, **kwargs):
            guardar(usuario, **kwargs)
            raise OperationalError("database is locked")

        with patch.object(Usuario, "save", fallo):
            respuesta = self.client.post(self.ruta("cambiar_contrasena"), self.datos())
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(self.estado(), antes)
        self.assertEqual(self.client.session.session_key, sesion)


class PruebasIdiomaMiCuenta(SimpleTestCase):
    def test_solicitudes_solapadas_restauran_su_idioma_incluso_ante_excepcion(self):
        from .. import views
        for metodo, vista in (("get", views.mi_cuenta), ("post", views.cambiar_contrasena)):
            for fallar in (False, True):
                with self.subTest(metodo=metodo, excepcion=fallar):
                    primera_dentro, segunda_dentro, primera_fuera = Event(), Event(), Event()

                    def renderizar(request, *args, **kwargs):
                        self.assertEqual(translation.get_language(), "es")
                        if request.idioma == "en":
                            primera_dentro.set()
                            self.assertTrue(segunda_dentro.wait(5), "Second request did not enter.")
                        else:
                            segunda_dentro.set()
                            self.assertTrue(primera_fuera.wait(5), "First request did not exit.")
                        if fallar:
                            raise RuntimeError("render failed")
                        return HttpResponse("rendered")

                    def solicitar(idioma):
                        request = getattr(RequestFactory(), metodo)("/cuentas/mi-cuenta/")
                        request.user = SimpleNamespace(is_authenticated=True)
                        request.session = {}
                        request.idioma = idioma
                        with translation.override(idioma):
                            try:
                                respuesta = vista(request)
                            except RuntimeError as error:
                                resultado = str(error)
                            else:
                                resultado = respuesta.status_code
                            finally:
                                restaurado = translation.get_language()
                                if idioma == "en":
                                    primera_fuera.set()
                            return restaurado, resultado

                    with patch("cuentas.views.FormularioCambiarContrasena") as formulario:
                        formulario.return_value.is_valid.return_value = False
                        with patch("cuentas.views.render", side_effect=renderizar):
                            with ThreadPoolExecutor(max_workers=2) as ejecutor:
                                primera = ejecutor.submit(solicitar, "en")
                                self.assertTrue(primera_dentro.wait(5), "First request did not enter.")
                                segunda = ejecutor.submit(solicitar, "fr")
                                resultados = [primera.result(timeout=10), segunda.result(timeout=10)]
                    esperado = "render failed" if fallar else 200
                    self.assertEqual(resultados, [("en", esperado), ("fr", esperado)])
