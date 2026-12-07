"""La API pública vuelve a autorizar identidades persistidas bajo bloqueo."""
from importlib import import_module
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from cuentas.contratos import estado_usuario
from cuentas.validadores import Rol
from django.test import TestCase, override_settings
from . import test_gestion_acotada as fixtures


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GestionServiciosTests(TestCase):
    crear_cuenta = classmethod(fixtures.GestionAcotadaTests.crear_cuenta.__func__)
    setUpTestData = classmethod(fixtures.GestionAcotadaTests.setUpTestData.__func__)
    snapshot = fixtures.GestionAcotadaTests.snapshot

    def test_identidad_obsoleta_no_autoriza_mutaciones(self):
        servicios = import_module("cuentas.gestion_servicios")
        for scope, actor, objetivo in (("delegados", self.coordinador, self.delegado),
                                       ("funcionarios", self.delegado, self.funcionario)):
            for cambio in ("rol", "is_active", "delegacion"):
                if scope == "delegados" and cambio == "delegacion":
                    continue
                obsoleto = type(actor).objects.get(pk=actor.pk)
                original = getattr(actor, cambio)
                setattr(actor, cambio, {"rol": Rol.FUNCIONARIO, "is_active": False,
                                       "delegacion": self.otra}[cambio])
                if cambio == "rol":
                    actor.delegacion = self.delegacion
                    actor.cargo = self.cargo
                actor.save()
                antes = self.snapshot()
                datos = dict(email="nueva@example.com", first_name="Nueva", last_name="Cuenta",
                             cargo=self.cargo, contrasena1="Clave-nueva!73982", contrasena2="Clave-nueva!73982")
                if scope == "delegados":
                    datos["delegacion"] = self.delegacion
                for operacion in (
                    lambda: servicios.cambiar_estado(obsoleto, scope, objetivo.pk, False),
                    lambda: servicios.cambiar_estado(obsoleto, scope, objetivo.pk, True),
                    lambda: servicios.guardar_usuario(obsoleto, scope, datos, objetivo.pk, estado_usuario(objetivo)),
                    # Una delegación cambiada autoriza altas solo en el ámbito NUEVO,
                    # pero no puede conservar el ámbito antiguo a través del caché.
                ):
                    with self.assertRaises((PermissionDenied, Http404)):
                        operacion()
                    self.assertEqual(self.snapshot(), antes)
                if cambio != "delegacion":
                    with self.assertRaises(PermissionDenied):
                        servicios.guardar_usuario(obsoleto, scope, datos)
                    self.assertEqual(self.snapshot(), antes)
                else:
                    nuevo = servicios.guardar_usuario(obsoleto, scope, datos)
                    self.assertEqual(nuevo.delegacion_id, self.otra.pk)
                setattr(actor, cambio, original)
                actor.save()

    def test_forja_directa_no_escribe_y_delegacion_inactiva_no_autoriza(self):
        servicios = import_module("cuentas.gestion_servicios")
        datos = dict(email="nueva@example.com", first_name="Nueva", last_name="Cuenta",
                     cargo=self.cargo, contrasena1="Clave-nueva!73982", contrasena2="Clave-nueva!73982")
        for campo in ("rol", "delegacion", "is_staff", "is_superuser", "groups", "user_permissions", "is_active"):
            antes = self.snapshot()
            for pk, estado in ((None, None), (self.funcionario.pk, estado_usuario(self.funcionario))):
                with self.assertRaisesMessage(ValidationError, "Se enviaron campos no permitidos."):
                    servicios.guardar_usuario(self.delegado, "funcionarios", dict(datos, **{campo: True}), pk, estado)
                self.assertEqual(self.snapshot(), antes)
        self.delegacion.desactivar()
        antes = self.snapshot()
        with self.assertRaises(PermissionDenied):
            servicios.guardar_usuario(self.delegado, "funcionarios", datos)
        self.assertEqual(self.snapshot(), antes)

    def test_objetivo_trasladado_o_con_rol_distinto_rechazado_por_api(self):
        servicios = import_module("cuentas.gestion_servicios")
        for campo, valor in (("delegacion", self.otra), ("rol", Rol.DELEGADO)):
            self.funcionario.refresh_from_db()
            original = getattr(self.funcionario, campo)
            estado = estado_usuario(self.funcionario)
            setattr(self.funcionario, campo, valor)
            self.funcionario.save()
            antes = self.snapshot()
            for operacion in (
                lambda: servicios.cambiar_estado(self.delegado, "funcionarios", self.funcionario.pk, False),
                lambda: servicios.guardar_usuario(self.delegado, "funcionarios", {}, self.funcionario.pk, estado),
            ):
                with self.assertRaises(Http404):
                    operacion()
                self.assertEqual(self.snapshot(), antes)
            setattr(self.funcionario, campo, original)
            self.funcionario.save()

    def test_conflicto_de_objetivo_no_sobrescribe(self):
        servicios = import_module("cuentas.gestion_servicios")
        from cuentas.servicios import ConflictoUsuario
        estado = estado_usuario(self.funcionario)
        self.funcionario.last_name = "Concurrente"
        self.funcionario.save()
        antes = self.snapshot()
        with self.assertRaises(ConflictoUsuario):
            servicios.guardar_usuario(self.delegado, "funcionarios", {}, self.funcionario.pk, estado)
        self.assertEqual(self.snapshot(), antes)
