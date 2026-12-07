"""Validación explícita del alta y edición sin autoridad implícita del formulario."""

from importlib import import_module
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from organizacion.models import Cargo, Delegacion
from ..models import Usuario
from ..validadores import Rol


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasFormulariosUsuario(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre="Delegación de pruebas")
        cls.cargo = Cargo.objects.create(nombre="Cargo de pruebas")
        cls.usuario = Usuario.objects.create_user(
            email="existente@example.com", password="Clave-fixture!7824",
            first_name="Cuenta", last_name="Existente", rol=Rol.COORDINADOR,
        )

    def formulario(self, editar=False, **cambios):
        nombre = "FormularioEditarUsuario" if editar else "FormularioCrearUsuario"
        clase = getattr(import_module("cuentas.formularios"), nombre, None)
        self.assertTrue(callable(clase), f"Falta {nombre} en cuentas.formularios.")
        datos = dict(email=" nueva@EXAMPLE.com ", first_name=" Ana ", last_name=" Pérez ",
                     rol=Rol.COORDINADOR, delegacion="", cargo="", is_active="on",
                     contrasena1="Una-clave!73982", contrasena2="Una-clave!73982")
        if editar:
            datos.update(email=self.usuario.email, contrasena1="", contrasena2="")
        datos.update(cambios)
        return clase(data=datos, **({"instance": self.usuario} if editar else {}))

    def test_campos_explicitos_sin_asignacion_masiva(self):
        esperados = {"email", "first_name", "last_name", "rol", "delegacion", "cargo",
                     "is_active", "contrasena1", "contrasena2"}
        for editar in (False, True):
            with self.subTest(editar=editar):
                self.assertEqual(set(self.formulario(editar).fields), esperados)

    def test_identidad_normalizada_antes_de_validar(self):
        formulario = self.formulario()
        self.assertTrue(formulario.is_valid(), formulario.errors)
        self.assertEqual(formulario.cleaned_data["email"], "nueva@example.com")
        self.assertEqual(formulario.cleaned_data["first_name"], "Ana")
        self.assertEqual(formulario.cleaned_data["last_name"], "Pérez")

    def test_campos_obligatorios_y_rol_sin_privilegio_por_defecto(self):
        for campo in ("email", "first_name", "last_name", "rol", "contrasena1", "contrasena2"):
            with self.subTest(campo=campo):
                formulario = self.formulario(**{campo: ""})
                self.assertFalse(formulario.is_valid())
                self.assertIn(campo, formulario.errors)

    def test_confirmacion_de_contrasena(self):
        for editar in (False, True):
            with self.subTest(editar=editar):
                formulario = self.formulario(editar, contrasena1="Nueva-clave!12389",
                                             contrasena2="Otra-clave!12389")
                self.assertFalse(formulario.is_valid())
                self.assertIn("contrasena2", formulario.errors)

    def test_edicion_exige_confirmar_cualquier_contrasena_nueva(self):
        for primero, segundo in (("Nueva-clave!73894", ""), ("", "Nueva-clave!73894")):
            with self.subTest(primero=primero):
                self.assertFalse(self.formulario(True, contrasena1=primero,
                                                contrasena2=segundo).is_valid())

    def test_espacios_de_contrasena_no_se_recortan(self):
        clave = "  Clave-con-espacios!7284  "
        formulario = self.formulario(contrasena1=clave, contrasena2=clave)
        self.assertTrue(formulario.is_valid(), formulario.errors)
        self.assertEqual(formulario.cleaned_data["contrasena1"], clave)

    def test_validadores_django_reciben_identidad_normalizada(self):
        observado = []

        def validar(clave, usuario=None, **opciones):
            observado.append((clave, usuario.email, usuario.first_name, usuario.last_name))
            raise ValidationError("La contraseña de prueba no está permitida.")

        with patch("django.contrib.auth.password_validation.validate_password", validar):
            # Importar después del parche también cubre una importación directa del validador.
            formulario = self.formulario()
            with patch("cuentas.formularios.validate_password", validar, create=True):
                self.assertFalse(formulario.is_valid())
        self.assertIn(("Una-clave!73982", "nueva@example.com", "Ana", "Pérez"), observado)
        self.assertIn("contraseña", str(formulario.errors).lower())

    def test_contrasenas_comunes_y_similares_se_rechazan(self):
        for clave in ("password", "nueva@example.com"):
            with self.subTest(clave=clave):
                self.assertFalse(self.formulario(contrasena1=clave, contrasena2=clave).is_valid())

    def test_correo_duplicado_sin_distincion_de_mayusculas(self):
        formulario = self.formulario(email=" EXISTENTE@EXAMPLE.COM ")
        self.assertFalse(formulario.is_valid())
        self.assertIn("email", formulario.errors)

    def test_edicion_conserva_correo_propio(self):
        formulario = self.formulario(True)
        self.assertTrue(formulario.is_valid(), formulario.errors)

    def test_asignaciones_obligatorias_por_rol(self):
        for rol, campos in ((Rol.DELEGADO, {"delegacion"}),
                            (Rol.FUNCIONARIO, {"delegacion", "cargo"})):
            with self.subTest(rol=rol):
                formulario = self.formulario(rol=rol)
                self.assertFalse(formulario.is_valid())
                self.assertTrue(campos.issubset(formulario.errors))

    def test_funcionario_con_referencias_validas(self):
        formulario = self.formulario(rol=Rol.FUNCIONARIO, delegacion=self.delegacion.pk,
                                     cargo=self.cargo.pk)
        self.assertTrue(formulario.is_valid(), formulario.errors)

    def test_rol_y_referencias_inexistentes_rechazados(self):
        for campo, valor in (("rol", "Superadmin"), ("delegacion", 999999), ("cargo", 999999)):
            with self.subTest(campo=campo):
                formulario = self.formulario(**{campo: valor})
                self.assertFalse(formulario.is_valid())
                self.assertIn(campo, formulario.errors)

    def test_campos_tecnicos_inyectados_se_rechazan_no_se_ignoran(self):
        for campo in ("password", "raw_password", "is_staff", "is_superuser", "groups",
                      "user_permissions", "version_sesion", "id", "actor"):
            for editar in (False, True):
                with self.subTest(campo=campo, editar=editar):
                    formulario = self.formulario(editar, **{campo: "1"})
                    self.assertFalse(formulario.is_valid(), f"Se aceptó el campo {campo}.")

    def test_validar_no_persiste_ni_modifica_el_hash(self):
        hash_anterior = self.usuario.password
        formulario = self.formulario(True, first_name="Nombre nuevo")
        self.assertTrue(formulario.is_valid(), formulario.errors)
        self.usuario.refresh_from_db()
        self.assertEqual(self.usuario.first_name, "Cuenta")
        self.assertEqual(self.usuario.password, hash_anterior)

    def test_error_de_modelo_en_campo_excluido_es_no_asociado(self):
        formulario = self.formulario()
        with patch.object(Usuario, "clean", side_effect=ValidationError(
                {"password": "La contraseña no puede asignarse directamente."})):
            self.assertFalse(formulario.is_valid())
        self.assertTrue(formulario.non_field_errors())

    def test_formulario_no_guarda_sin_actor_autorizado(self):
        formulario = self.formulario()
        self.assertTrue(formulario.is_valid(), formulario.errors)
        with self.assertRaises(TypeError):
            formulario.save()

    def test_correo_malformado_y_nombres_vacios_producen_errores_de_campo(self):
        for campo, valor in (("email", "sin-correo"), ("first_name", "   "), ("last_name", "   ")):
            with self.subTest(campo=campo):
                formulario = self.formulario(**{campo: valor})
                self.assertFalse(formulario.is_valid())
                self.assertIn(campo, formulario.errors)
