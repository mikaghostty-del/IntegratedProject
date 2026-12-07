"""Contrato de autoridad de producto, independiente de privilegios técnicos."""

from importlib import import_module
from types import SimpleNamespace

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import SimpleTestCase

from ..validadores import Rol


class ContratoNombreAdministrador(SimpleTestCase):
    def test_enum_contiene_solo_los_cuatro_roles_vigentes(self):
        self.assertEqual(Rol.choices, [
            ("Administrador", "Administrador"), ("Coordinador", "Coordinador"),
            ("Delegado", "Delegado"), ("Funcionario", "Funcionario"),
        ])
        self.assertTrue(hasattr(Rol, "ADMINISTRADOR"))
        self.assertFalse(hasattr(Rol, "SUPERADMIN"))

    def test_campo_admite_nombre_completo_y_check_vigente(self):
        from ..models import Usuario

        campo = Usuario._meta.get_field("rol")
        self.assertEqual(campo.max_length, 13)
        self.assertEqual(list(campo.choices), Rol.choices)
        restriccion = next(
            regla for regla in Usuario._meta.constraints if regla.name == "usuario_rol_valido"
        )
        self.assertEqual(restriccion.condition.children, [("rol__in", [
            "Administrador", "Coordinador", "Delegado", "Funcionario",
        ])])

    def test_formulario_ofrece_administrador_y_rechaza_valor_heredado(self):
        from ..formularios import FormularioCrearUsuario, FormularioEditarUsuario

        for clase in (FormularioCrearUsuario, FormularioEditarUsuario):
            with self.subTest(formulario=clase.__name__):
                campo = clase().fields["rol"]
                self.assertIn(("Administrador", "Administrador"), list(campo.choices))
                self.assertEqual(campo.clean("Administrador"), "Administrador")
                with self.assertRaises(ValidationError):
                    campo.clean("Superadmin")

    def test_modelo_rechaza_rol_heredado_sin_consultar_datos(self):
        from ..models import Usuario

        usuario = Usuario(email="legado@example.com", first_name="Ana",
                          last_name="Pérez", rol="Superadmin")
        with self.assertRaises(ValidationError) as contexto:
            usuario.clean_fields()
        self.assertIn("rol", contexto.exception.message_dict)

    def test_politica_reconoce_solo_nombre_vigente(self):
        modulo = import_module("cuentas.permisos")
        politica = getattr(modulo, "es_administrador", None)
        self.assertTrue(callable(politica), "Falta la política es_administrador.")
        usuario = SimpleNamespace(is_authenticated=True, is_active=True,
                                  rol="Administrador", is_staff=False, is_superuser=False)
        self.assertIs(politica(usuario), True)
        usuario.rol = "Superadmin"
        self.assertIs(politica(usuario), False)


class PruebasPermisos(SimpleTestCase):
    def politica(self, nombre):
        try:
            modulo = import_module("cuentas.permisos")
        except ModuleNotFoundError as error:
            if error.name != "cuentas.permisos":
                raise
            self.fail("Falta la política de autorización cuentas.permisos.")
        funcion = getattr(modulo, nombre, None)
        self.assertTrue(callable(funcion), f"Falta la política {nombre}.")
        return funcion

    def usuario(self, **cambios):
        datos = dict(is_authenticated=True, is_active=True, rol=Rol.ADMINISTRADOR,
                     is_staff=False, is_superuser=False)
        datos.update(cambios)
        return SimpleNamespace(**datos)

    def test_administrador_activo_no_necesita_banderas_tecnicas(self):
        self.assertIs(self.politica("es_administrador")(self.usuario()), True)

    def test_roles_restantes_no_reciben_autoridad_tecnica(self):
        politica = self.politica("es_administrador")
        for rol in (Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO, "", "Superadmin"):
            with self.subTest(rol=rol):
                self.assertIs(politica(self.usuario(rol=rol, is_staff=True,
                                                   is_superuser=True)), False)

    def test_inactivo_y_no_autenticado_no_tienen_autoridad(self):
        politica = self.politica("es_administrador")
        for cambios in ({"is_active": False}, {"is_authenticated": False}):
            with self.subTest(cambios=cambios):
                self.assertIs(politica(self.usuario(**cambios)), False)

    def test_anonimo_no_tiene_autoridad(self):
        self.assertIs(self.politica("es_administrador")(AnonymousUser()), False)

    def test_exigir_rechaza_cada_identidad_sin_autoridad(self):
        exigir = self.politica("exigir_administrador")
        for usuario in (AnonymousUser(), self.usuario(is_active=False),
                        self.usuario(rol=Rol.COORDINADOR)):
            with self.subTest(usuario=usuario):
                with self.assertRaises(PermissionDenied):
                    exigir(usuario)

    def test_exigir_admite_administrador_activo(self):
        self.politica("exigir_administrador")(self.usuario())
