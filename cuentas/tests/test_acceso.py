"""Contrato HTTP del acceso básico; no acredita autorización de operaciones."""

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.test import Client, TestCase, override_settings
from django.urls import NoReverseMatch, resolve, reverse


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AccesoBasicoTests(TestCase):
    clave = "Faro!Bruma-73_Cauce"
    inicio = "/cuentas/inicio/"
    destino = "/cuentas/inicio/"
    salida = "/cuentas/salir/"

    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(
            email="ana@example.com", password=cls.clave,
            first_name="Ana", last_name="Pérez", rol="Coordinador",
        )

    def ingresar(self, cliente=None, **cambios):
        datos = {"username": self.usuario.email, "password": self.clave}
        datos.update(cambios)
        return (cliente or self.client).post("/login/", datos)

    def formulario(self, respuesta):
        self.assertIsNotNone(respuesta.context, "El acceso debe renderizar un formulario.")
        self.assertIn("form", respuesta.context, "Falta FormularioDeAcceso en el contexto.")
        return respuesta.context["form"]

    def test_rutas_nombradas_de_inicio_y_salida(self):
        for nombre, ruta in (("inicio", self.inicio), ("salir", self.salida)):
            with self.subTest(nombre=nombre):
                try:
                    resuelta = reverse(f"cuentas:{nombre}")
                except NoReverseMatch:
                    self.fail(f"Falta la ruta cuentas:{nombre} del acceso básico.")
                self.assertEqual(resuelta, ruta)

    def test_login_usa_vista_y_formulario_de_django(self):
        vista = getattr(resolve("/login/").func, "view_class", None)
        self.assertIsNotNone(vista, "El acceso debe basarse en LoginView.")
        self.assertTrue(issubclass(vista, LoginView))
        formulario = self.formulario(self.client.get("/login/"))
        self.assertIsInstance(formulario, AuthenticationForm)
        self.assertEqual(type(formulario).__name__, "FormularioDeAcceso")

    def test_etiquetas_autocompletado_y_clave_sin_recorte(self):
        respuesta = self.client.get("/login/")
        formulario = self.formulario(respuesta)
        self.assertEqual(formulario.fields["username"].label, "Correo electrónico")
        self.assertEqual(formulario.fields["password"].label, "Contraseña")
        self.assertFalse(formulario.fields["password"].strip)
        self.assertContains(respuesta, 'autocomplete="username"')
        self.assertContains(respuesta, 'autocomplete="current-password"')
        self.assertContains(respuesta, 'for="id_username"')
        self.assertContains(respuesta, 'for="id_password"')

    def test_correo_normalizado_autentica_y_redirige_al_inicio(self):
        respuesta = self.ingresar(username="  ANA@EXAMPLE.COM  ")
        self.assertRedirects(respuesta, self.destino, fetch_redirect_response=False)
        self.assertEqual(self.client.session.get("_auth_user_id"), str(self.usuario.pk))

    def test_contrasena_con_espacios_conserva_valor_exacto(self):
        usuario = get_user_model().objects.get(pk=self.usuario.pk)
        usuario.set_password("  " + self.clave + "  ")
        usuario.save(update_fields=["password"])
        respuesta = self.ingresar(password="  " + self.clave + "  ")
        self.assertRedirects(respuesta, self.destino, fetch_redirect_response=False)

    def test_clave_con_espacios_no_autentica_clave_sin_espacios(self):
        respuesta = self.ingresar(password=" " + self.clave + " ")
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(self.formulario(respuesta).non_field_errors())
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_errores_genericos_no_distinguen_cuenta_inactiva_o_desconocida(self):
        inactivo = get_user_model().objects.create_user(
            email="inactiva@example.com", password=self.clave,
            first_name="Inés", last_name="Pérez", rol="Coordinador", is_active=False,
        )
        errores = []
        for correo, clave in (
            (self.usuario.email, "clave-incorrecta"),
            ("desconocida@example.com", self.clave), (inactivo.email, self.clave),
        ):
            with self.subTest(correo=correo):
                respuesta = self.ingresar(username=correo, password=clave)
                self.assertEqual(respuesta.status_code, 200)
                mensajes = list(self.formulario(respuesta).non_field_errors())
                self.assertTrue(mensajes)
                self.assertNotIn(correo, " ".join(mensajes))
                self.assertNotIn("_auth_user_id", self.client.session)
                errores.append(mensajes)
        self.assertEqual(len(errores), 3, "Las tres respuestas deben ofrecer errores genéricos.")
        self.assertEqual(errores[0], errores[1])
        self.assertEqual(errores[0], errores[2])
        self.assertIn("contraseña", " ".join(errores[0]).lower())

    def test_errores_obligatorios_localizados_y_accesibles(self):
        respuesta = self.client.post("/login/", {"username": "", "password": ""})
        formulario = self.formulario(respuesta)
        for campo in ("username", "password"):
            with self.subTest(campo=campo):
                self.assertIn("obligatorio", " ".join(formulario.errors[campo]).lower())
                self.assertContains(respuesta, f'id="id_{campo}_error"')
                self.assertContains(respuesta, f'aria-describedby="id_{campo}_error"')
                self.assertContains(respuesta, 'aria-invalid="true"')

    def test_inicio_anonimo_exige_login_con_next(self):
        self.assertRedirects(
            self.client.get(self.inicio), "/login/?next=/cuentas/inicio/",
            fetch_redirect_response=False,
        )

    def test_cuatro_roles_ven_su_inicio_y_su_menu(self):
        delegacion = apps.get_model("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = apps.get_model("organizacion", "Cargo").objects.create(nombre="Analista")
        for rol in ("Administrador", "Coordinador", "Delegado", "Funcionario"):
            with self.subTest(rol=rol):
                usuario = get_user_model().objects.create_user(
                    email=f"{rol.lower()}@example.com", password=self.clave,
                    first_name="Elena", last_name="Pérez", rol=rol,
                    delegacion=delegacion, cargo=cargo,
                )
                self.client.force_login(usuario)
                respuesta = self.client.get(self.inicio, follow=True)
                self.assertEqual(respuesta.redirect_chain, [])
                self.assertEqual(respuesta.status_code, 200)
                self.assertTemplateUsed(respuesta, f"cuentas/home_{rol.lower()}.html")
                self.assertContains(respuesta, 'class="brand" href="/cuentas/inicio/"')
                self.assertTemplateUsed(respuesta, f"includes/nav_{rol.lower()}.html")
                self.assertContains(respuesta, "Elena")
                self.assertContains(respuesta, rol)
                self.client.logout()

    def test_rol_falsificado_en_sesion_no_cambia_menu_ni_persona(self):
        self.client.force_login(self.usuario)
        sesion = self.client.session
        sesion["rol"] = "administrador"
        sesion["persona_actual"] = "Persona falsificada"
        sesion.save()
        respuesta = self.client.get(self.inicio, follow=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "includes/nav_coordinador.html")
        self.assertTemplateNotUsed(respuesta, "includes/nav_administrador.html")
        self.assertContains(respuesta, "Ana")
        self.assertNotContains(respuesta, "Persona falsificada")

    def test_banderas_tecnicas_no_reemplazan_rol_persistido(self):
        usuario = get_user_model().objects.create_superuser(
            email="tecnica@example.com", password=self.clave,
            first_name="Eva", last_name="Pérez", rol="Coordinador",
        )
        self.client.force_login(usuario)
        respuesta = self.client.get(self.inicio, follow=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "cuentas/home_coordinador.html")
        self.assertTemplateNotUsed(respuesta, "includes/nav_administrador.html")

    def test_next_local_permitido(self):
        respuesta = self.ingresar(next="/cuentas/inicio/?vista=resumen")
        self.assertRedirects(respuesta, self.inicio + "?vista=resumen", fetch_redirect_response=False)

    def test_next_operativo_local_permitido(self):
        respuesta = self.ingresar(next="/agenda/delegaciones/?periodo=1")
        self.assertRedirects(respuesta, "/agenda/delegaciones/?periodo=1",
                             fetch_redirect_response=False)

    def test_inicio_compatible_no_acepta_next_externo(self):
        self.client.force_login(self.usuario)
        respuesta = self.client.get(self.inicio, {"next": "https://ajeno.example/"})
        self.assertEqual(respuesta.status_code, 200)          # el inicio no redirige a ningún destino externo

    def test_next_externo_o_esquema_inseguro_rechazado(self):
        for destino in ("https://ajeno.example/", "//ajeno.example/", "javascript:alert(1)"):
            with self.subTest(destino=destino):
                self.client.logout()
                respuesta = self.ingresar(next=destino)
                self.assertRedirects(respuesta, self.destino, fetch_redirect_response=False)

    def test_https_no_redirige_a_http_del_mismo_host(self):
        respuesta = self.client.post(
            "/login/", {"username": self.usuario.email, "password": self.clave,
                        "next": "http://testserver/cuentas/inicio/"}, secure=True,
        )
        self.assertRedirects(respuesta, self.destino, fetch_redirect_response=False)

    def test_login_rota_sesion_anonima_y_conserva_dato_inocuo(self):
        sesion = self.client.session
        sesion["preferencia"] = "resumen"
        sesion.save()
        anterior = sesion.session_key
        self.assertEqual(self.ingresar().status_code, 302)
        self.assertNotEqual(self.client.session.session_key, anterior)
        self.assertEqual(self.client.session["preferencia"], "resumen")

    def test_reingreso_del_mismo_usuario_tambien_rota_sesion(self):
        self.client.force_login(self.usuario)
        anterior = self.client.session.session_key
        self.assertEqual(self.ingresar().status_code, 302)
        self.assertNotEqual(self.client.session.session_key, anterior)

    def test_csrf_login_real_rechaza_sin_token_y_admite_token(self):
        cliente = Client(enforce_csrf_checks=True)
        respuesta = cliente.get("/login/")
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')
        self.assertEqual(self.ingresar(cliente).status_code, 403)
        self.assertNotIn("_auth_user_id", cliente.session)
        self.assertEqual(self.ingresar(
            cliente, csrfmiddlewaretoken=cliente.cookies[settings.CSRF_COOKIE_NAME].value,
        ).status_code, 302)

    def test_salida_get_no_cierra_y_post_vacia_toda_la_sesion(self):
        self.client.force_login(self.usuario)
        sesion = self.client.session
        sesion["dato_previo"] = "privado"
        sesion.save()
        self.assertEqual(self.client.get(self.salida).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)
        respuesta = self.client.post(self.salida)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(dict(self.client.session), {})
        self.assertRedirects(self.client.get(self.inicio), "/login/?next=/cuentas/inicio/", fetch_redirect_response=False)

    def test_csrf_salida_real_y_formulario_de_navegacion(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario)
        respuesta = cliente.get(self.inicio, follow=True)
        self.assertContains(respuesta, f'action="{self.salida}"')
        self.assertContains(respuesta, 'method="post"')
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')
        self.assertEqual(cliente.post(self.salida).status_code, 403)
        self.assertIn("_auth_user_id", cliente.session)
        respuesta = cliente.post(self.salida, {
            "csrfmiddlewaretoken": cliente.cookies[settings.CSRF_COOKIE_NAME].value,
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(dict(cliente.session), {})
