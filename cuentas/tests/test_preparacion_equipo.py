"""Prerrequisitos de catálogos y recorrido real de alta, sin datos locales."""

from io import StringIO

from django.core.management import call_command, get_commands
from django.test import TestCase, override_settings
from django.urls import reverse

from organizacion.models import Cargo, Delegacion
from ..formularios import FormularioCrearUsuario, FormularioDeAcceso, FormularioEditarUsuario
from ..models import Usuario
from ..validadores import Rol


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasPreparacionEquipo(TestCase):
    clave = "Faro!Bruma-73_Cauce"
    aviso_delegacion = "No hay delegaciones disponibles. Delegado y Funcionario requieren una delegación."
    aviso_cargo = "No hay cargos disponibles. Funcionario requiere un cargo."

    @classmethod
    def setUpTestData(cls):
        cls.actor = Usuario.objects.create_user(
            email="admin@example.com", password=cls.clave,
            first_name="Ana", last_name="Pérez", rol=Rol.ADMINISTRADOR,
        )

    def avisos(self, formulario):
        self.assertTrue(hasattr(formulario, "advertencias_catalogos"),
                        "Faltan las advertencias de prerrequisitos de catálogos.")
        return formulario.advertencias_catalogos

    def datos(self, rol, **cambios):
        datos = dict(email=f"{rol.lower()}@example.com", first_name="Inés", last_name="Gómez",
                     rol=rol, delegacion="", cargo="", is_active="on",
                     contrasena1=self.clave, contrasena2=self.clave)
        datos.update(cambios)
        return datos

    def ingresar(self):
        respuesta = self.client.post(reverse("cuentas:login"),
                                     {"username": self.actor.email, "password": self.clave})
        self.assertRedirects(respuesta, reverse("cuentas:inicio"), fetch_redirect_response=False)

    def test_formulario_vacio_advierte_sin_ocultar_roles_ni_agregar_campos(self):
        formulario = FormularioCrearUsuario()
        self.assertEqual(self.avisos(formulario), [self.aviso_delegacion, self.aviso_cargo])
        self.assertEqual(set(formulario.fields),
                         {"email", "first_name", "last_name", "rol", "delegacion", "cargo",
                          "is_active", "contrasena1", "contrasena2"})
        self.assertEqual([valor for valor, _ in formulario.fields["rol"].choices if valor], Rol.values)

    def test_avisos_con_delegacion_sola_cargo_solo_y_ambos(self):
        delegacion = Delegacion.objects.create(nombre="Norte")
        self.assertEqual(self.avisos(FormularioCrearUsuario()), [self.aviso_cargo])
        delegacion.delete()
        Cargo.objects.create(nombre="Analista")
        self.assertEqual(self.avisos(FormularioCrearUsuario()), [self.aviso_delegacion])
        Delegacion.objects.create(nombre="Sur")
        self.assertEqual(self.avisos(FormularioCrearUsuario()), [])

    def test_avisos_reflejan_querysets_actuales_sin_cache_permanente(self):
        formulario = FormularioCrearUsuario()
        self.assertEqual(len(self.avisos(formulario)), 2)
        Delegacion.objects.create(nombre="Norte")
        Cargo.objects.create(nombre="Analista")
        self.assertEqual(self.avisos(formulario), [])
        formulario.fields["cargo"].queryset = Cargo.objects.none()
        self.assertEqual(self.avisos(formulario), [self.aviso_cargo])

    def test_acceso_no_consulta_catalogos(self):
        with self.assertNumQueries(0):
            FormularioDeAcceso()

    def test_http_roles_globales_se_crean_sin_catalogos_y_avisos_visibles(self):
        self.ingresar()
        respuesta = self.client.get(reverse("cuentas:usuario_crear"))
        self.assertContains(respuesta, self.aviso_delegacion)
        self.assertContains(respuesta, self.aviso_cargo)
        self.assertNotContains(respuesta, "docs/guia-equipo.md")
        self.assertContains(respuesta, "Cree delegaciones y cargos desde Organización.")
        self.assertNotContains(respuesta, "todavía no está implementada")
        for rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
            with self.subTest(rol=rol):
                respuesta = self.client.post(reverse("cuentas:usuario_crear"), self.datos(rol))
                self.assertRedirects(respuesta, reverse("cuentas:usuarios_list"), fetch_redirect_response=False)
                usuario = Usuario.objects.get(email=self.datos(rol)["email"])
                self.assertEqual(usuario.rol, rol)
                self.assertIsNone(usuario.delegacion_id)
                self.assertIsNone(usuario.cargo_id)
                self.assertTrue(usuario.check_password(self.clave))
        self.assertFalse(Delegacion.objects.exists() or Cargo.objects.exists())

    def test_http_roles_condicionados_rechazados_sin_crear_ni_omitir_avisos(self):
        self.ingresar()
        for rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
            with self.subTest(rol=rol):
                respuesta = self.client.post(reverse("cuentas:usuario_crear"), self.datos(rol))
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn("delegacion", respuesta.context["form"].errors)
                if rol == Rol.FUNCIONARIO:
                    self.assertIn("cargo", respuesta.context["form"].errors)
                self.assertContains(respuesta, self.aviso_delegacion)
                self.assertContains(respuesta, self.aviso_cargo)
                self.assertEqual(Usuario.objects.count(), 1)

    def test_advertencias_no_son_una_entrada_post_permitida(self):
        self.ingresar()
        respuesta = self.client.post(reverse("cuentas:usuario_crear"),
                                     self.datos(Rol.COORDINADOR, advertencias_catalogos="eludir"))
        self.assertContains(respuesta, "campos no permitidos")
        self.assertEqual(Usuario.objects.count(), 1)

    def test_demo_confirmada_permite_altas_reales_y_repetir_preserva_cuentas(self):
        self.assertIn("preparar_catalogos_demo", get_commands(), "Falta el comando de demostración.")
        call_command("preparar_catalogos_demo", "--confirmar-demo", stdout=StringIO())
        delegacion = Delegacion.objects.get(nombre="Delegación de demostración")
        cargo = Cargo.objects.get(nombre="Cargo de demostración")
        self.ingresar()
        for rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
            with self.subTest(rol=rol):
                datos = self.datos(rol, delegacion=delegacion.pk,
                                   cargo=cargo.pk if rol == Rol.FUNCIONARIO else "")
                respuesta = self.client.post(reverse("cuentas:usuario_crear"), datos)
                self.assertRedirects(respuesta, reverse("cuentas:usuarios_list"), fetch_redirect_response=False)
                usuario = Usuario.objects.get(email=datos["email"])
                self.assertEqual(usuario.delegacion_id, delegacion.pk)
                self.assertEqual(usuario.cargo_id, cargo.pk if rol == Rol.FUNCIONARIO else None)
                self.assertNotEqual(usuario.password, self.clave)
                self.assertTrue(usuario.check_password(self.clave))
        original = list(Usuario.objects.order_by("pk").values())
        call_command("preparar_catalogos_demo", "--confirmar-demo", stdout=StringIO())
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), original)
        self.assertEqual(Delegacion.objects.count(), 1)
        self.assertEqual(Cargo.objects.count(), 1)
        self.assertEqual(self.avisos(FormularioCrearUsuario()), [])

    def test_edicion_conserva_relaciones_y_rechaza_quitar_las_obligatorias(self):
        delegacion = Delegacion.objects.create(nombre="Norte")
        cargo = Cargo.objects.create(nombre="Analista")
        usuario = Usuario.objects.create_user(
            email="existente@example.com", password=self.clave,
            first_name="Inés", last_name="Gómez", rol=Rol.FUNCIONARIO,
            delegacion=delegacion, cargo=cargo,
        )
        formulario = FormularioEditarUsuario(instance=usuario)
        self.assertEqual(self.avisos(formulario), [])
        self.assertEqual(list(formulario.fields["delegacion"].queryset), [delegacion])
        self.assertEqual(list(formulario.fields["cargo"].queryset), [cargo])
        self.ingresar()
        respuesta = self.client.post(reverse("cuentas:usuario_editar", kwargs={"pk": usuario.pk}),
                                     self.datos(Rol.FUNCIONARIO, email=usuario.email,
                                                contrasena1="", contrasena2=""))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("delegacion", respuesta.context["form"].errors)
        self.assertIn("cargo", respuesta.context["form"].errors)
        usuario.refresh_from_db()
        self.assertEqual((usuario.delegacion_id, usuario.cargo_id), (delegacion.pk, cargo.pk))

    def test_edicion_global_vacia_advierte_sin_exigir_catalogos(self):
        formulario = FormularioEditarUsuario(instance=self.actor)
        self.assertEqual(self.avisos(formulario), [self.aviso_delegacion, self.aviso_cargo])
        self.ingresar()
        respuesta = self.client.post(reverse("cuentas:usuario_editar", kwargs={"pk": self.actor.pk}),
                                     self.datos(Rol.ADMINISTRADOR, email=self.actor.email,
                                                contrasena1="", contrasena2="", first_name="Beatriz"))
        self.assertRedirects(respuesta, reverse("cuentas:inicio"), fetch_redirect_response=False)
        self.actor.refresh_from_db()
        self.assertEqual(self.actor.first_name, "Beatriz")
