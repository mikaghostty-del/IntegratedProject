"""Contrato compartido de datos y dependencias, sin acceso a la base de datos."""

import ast
from importlib import import_module
from inspect import getsource

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from ..models import Usuario
from ..validadores import Rol


class PruebasContratoUsuario(SimpleTestCase):
    def contrato(self):
        try:
            return import_module("cuentas.contratos")
        except ModuleNotFoundError as error:
            if error.name != "cuentas.contratos":
                raise
            self.fail("Falta cuentas.contratos como contrato compartido independiente.")

    def usuario(self):
        return Usuario(
            pk=17, email="cuenta@example.com", first_name="Ana", last_name="Pérez",
            rol=Rol.FUNCIONARIO, delegacion_id=23, cargo_id=31, is_active=True,
            password="hash-original", version_sesion=7, is_staff=False, is_superuser=True,
        )

    def test_campos_y_orden_del_contrato(self):
        contrato = self.contrato()
        campos = ("email", "first_name", "last_name", "rol", "delegacion", "cargo", "is_active")
        self.assertEqual(contrato.CAMPOS_USUARIO, campos)
        self.assertEqual(
            contrato.CAMPOS_ESTADO,
            campos + ("password", "version_sesion", "is_staff", "is_superuser"),
        )

    def test_instantanea_completa_con_claves_foraneas_sin_consultas(self):
        contrato = self.contrato()
        self.assertEqual(
            contrato.estado_usuario(self.usuario()),
            ("cuenta@example.com", "Ana", "Pérez", Rol.FUNCIONARIO, 23, 31,
             True, "hash-original", 7, False, True),
        )
        usuario = Usuario(rol=Rol.COORDINADOR)
        self.assertEqual(contrato.estado_usuario(usuario)[4:6], (None, None))

    def test_cada_campo_del_estado_detecta_mutaciones(self):
        contrato = self.contrato()
        cambios = (
            ("email", "otra@example.com"), ("first_name", "Beatriz"),
            ("last_name", "Gómez"), ("rol", Rol.DELEGADO),
            ("delegacion_id", 29), ("cargo_id", 37), ("is_active", False),
            ("password", "otro-hash"), ("version_sesion", 8),
            ("is_staff", True), ("is_superuser", False),
        )
        for indice, (campo, valor) in enumerate(cambios):
            with self.subTest(campo=campo):
                usuario = self.usuario()
                original = contrato.estado_usuario(usuario)
                setattr(usuario, campo, valor)
                esperado = list(original)
                esperado[indice] = valor
                self.assertEqual(contrato.estado_usuario(usuario), tuple(esperado))
                self.assertNotEqual(contrato.estado_usuario(usuario), original)

    def test_clave_de_identidad_no_forma_parte_del_estado_editable(self):
        contrato = self.contrato()
        usuario = self.usuario()
        original = contrato.estado_usuario(usuario)
        usuario.pk = 99
        self.assertEqual(contrato.estado_usuario(usuario), original)

    def test_formularios_y_servicios_comparten_los_mismos_objetos(self):
        contrato = self.contrato()
        formularios = import_module("cuentas.formularios")
        servicios = import_module("cuentas.servicios")
        for modulo in (formularios, servicios):
            self.assertIs(modulo.CAMPOS_USUARIO, contrato.CAMPOS_USUARIO)
            self.assertIs(modulo.estado_usuario, contrato.estado_usuario)
        self.assertIs(formularios.FormularioUsuario.Meta.fields, contrato.CAMPOS_USUARIO)

    def test_servicios_no_importan_formularios_y_contrato_no_importa_capas(self):
        servicios = ast.parse(getsource(import_module("cuentas.servicios")))
        importados = []
        for nodo in ast.walk(servicios):
            if isinstance(nodo, ast.ImportFrom):
                importados.extend([nodo.module or "", *(alias.name for alias in nodo.names)])
            elif isinstance(nodo, ast.Import):
                importados.extend(alias.name for alias in nodo.names)
        self.assertFalse(
            any("formularios" in nombre.split(".") or "forms" in nombre.split(".")
                for nombre in importados),
            "Los servicios no deben depender de formularios.",
        )
        contrato = ast.parse(getsource(self.contrato()))
        self.assertFalse(any(isinstance(nodo, (ast.Import, ast.ImportFrom))
                             for nodo in ast.walk(contrato)))

    def test_servicio_rechaza_campos_privados_fuera_de_la_lista_permitida(self):
        contrato = self.contrato()
        servicios = import_module("cuentas.servicios")
        usuario = Usuario(rol=Rol.COORDINADOR)
        datos = {campo: getattr(usuario, campo) for campo in contrato.CAMPOS_USUARIO}
        servicios.validar_datos(datos)
        for campo in ("id", "pk", "password", "version_sesion", "is_staff", "is_superuser",
                      "last_login", "date_joined", "groups", "user_permissions", "username"):
            with self.subTest(campo=campo):
                with self.assertRaisesMessage(ValidationError, "campos no permitidos"):
                    servicios.validar_datos({**datos, campo: "no permitido"})

    def test_contrasena_opcional_conserva_validacion_de_confirmacion(self):
        contrato = self.contrato()
        servicios = import_module("cuentas.servicios")
        usuario = Usuario(rol=Rol.COORDINADOR)
        datos = {campo: getattr(usuario, campo) for campo in contrato.CAMPOS_USUARIO}
        for clave in ("", "  Nueva-clave!73982  "):
            servicios.validar_datos({**datos, "contrasena1": clave, "contrasena2": clave})
        servicios.validar_datos(datos)
        with self.assertRaisesMessage(ValidationError, "contraseñas deben coincidir"):
            servicios.validar_datos({**datos, "contrasena1": "nueva"})
