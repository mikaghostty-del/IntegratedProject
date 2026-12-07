"""Preparación optativa de catálogos ficticios en la base efímera de pruebas."""

from io import StringIO
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.management import call_command, get_commands
from django.core.management.base import CommandError
from django.db import IntegrityError, OperationalError
from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasCatalogosDemo(TestCase):
    delegacion_demo = "Delegación de demostración"
    cargo_demo = "Cargo de demostración"

    def comando(self, confirmar=True):
        self.assertIn("preparar_catalogos_demo", get_commands(),
                      "Falta el comando explícito preparar_catalogos_demo.")
        salida = StringIO()
        argumentos = ["--confirmar-demo"] if confirmar else []
        call_command("preparar_catalogos_demo", *argumentos, stdout=salida)
        return salida.getvalue()

    def estado(self):
        return (
            list(Delegacion.objects.order_by("pk").values()),
            list(Cargo.objects.order_by("pk").values()),
            list(Usuario.objects.order_by("pk").values()),
        )

    def test_sin_confirmacion_no_consulta_ni_muta_catalogos(self):
        with self.assertNumQueries(0):
            with self.assertRaisesMessage(CommandError, "--confirmar-demo"):
                self.comando(confirmar=False)
        self.assertEqual(self.estado(), ([], [], []))

    @override_settings(DEBUG=False)
    def test_fuera_de_debug_no_consulta_ni_muta_incluso_con_confirmacion(self):
        with self.assertNumQueries(0):
            with self.assertRaisesMessage(CommandError, "DEBUG"):
                self.comando()
        self.assertEqual(self.estado(), ([], [], []))

    def test_crea_solo_dos_catalogos_y_repite_sin_guardar_ni_sobrescribir(self):
        ajena = Delegacion.objects.create(nombre="Delegación existente")
        ajeno = Cargo.objects.create(nombre="Cargo existente")
        usuario = Usuario.objects.create_superuser(
            email="admin@example.com", password="Faro!Bruma-73_Cauce",
            first_name="Ana", last_name="Pérez", rol=Rol.ADMINISTRADOR,
        )
        cuentas = list(Usuario.objects.values())
        self.assertIn("Creados: 2. Reutilizados: 0.", self.comando())
        self.assertEqual(Delegacion.objects.get(pk=ajena.pk).nombre, ajena.nombre)
        self.assertEqual(Cargo.objects.get(pk=ajeno.pk).nombre, ajeno.nombre)
        self.assertEqual(Delegacion.objects.filter(nombre=self.delegacion_demo).count(), 1)
        self.assertEqual(Cargo.objects.filter(nombre=self.cargo_demo).count(), 1)
        original = self.estado()
        with patch.object(Delegacion, "save", side_effect=AssertionError("No sobrescribir")), \
                patch.object(Cargo, "save", side_effect=AssertionError("No sobrescribir")):
            self.assertIn("Creados: 0. Reutilizados: 2.", self.comando())
        self.assertEqual(self.estado(), original)
        self.assertEqual(list(Usuario.objects.values()), cuentas)
        usuario.refresh_from_db()
        self.assertTrue(usuario.is_staff and usuario.is_superuser)
        self.assertEqual(usuario.version_sesion, 0)

    def test_reutiliza_una_muestra_existente_y_crea_solo_la_faltante(self):
        for modelo, nombre in ((Delegacion, self.delegacion_demo), (Cargo, self.cargo_demo)):
            with self.subTest(modelo=modelo.__name__):
                existente = modelo.objects.create(nombre=nombre)
                self.assertIn("Creados: 1. Reutilizados: 1.", self.comando())
                self.assertEqual(modelo.objects.get(nombre=nombre).pk, existente.pk)
                Delegacion.objects.all().delete()
                Cargo.objects.all().delete()

    def test_duplicados_de_cualquier_muestra_abortan_antes_de_crear(self):
        for modelo, nombre in ((Delegacion, self.delegacion_demo), (Cargo, self.cargo_demo)):
            with self.subTest(modelo=modelo.__name__):
                modelo.objects.create(nombre=nombre)
                modelo.objects.create(nombre=nombre)
                original = self.estado()
                with patch.object(Delegacion.objects, "create") as crear_delegacion, \
                        patch.object(Cargo.objects, "create") as crear_cargo:
                    with self.assertRaisesMessage(CommandError, "duplicados"):
                        self.comando()
                    crear_delegacion.assert_not_called()
                    crear_cargo.assert_not_called()
                self.assertEqual(self.estado(), original)
                Delegacion.objects.all().delete()
                Cargo.objects.all().delete()

    def test_fallo_en_segunda_creacion_revierte_primera_y_no_expone_detalles(self):
        ajena = Delegacion.objects.create(nombre="Conservar delegación")
        ajeno = Cargo.objects.create(nombre="Conservar cargo")
        original = self.estado()
        for error in (IntegrityError("SQL confidencial"), ValidationError("Dato confidencial")):
            with self.subTest(error=type(error).__name__):
                def fallar_segunda_creacion(**datos):
                    self.assertEqual(datos, {"nombre": self.cargo_demo})
                    self.assertEqual(Delegacion.objects.filter(nombre=self.delegacion_demo).count(), 1)
                    raise error

                with patch.object(Cargo.objects, "create", side_effect=fallar_segunda_creacion):
                    with self.assertRaises(CommandError) as capturado:
                        self.comando()
                self.assertNotIn("confidencial", str(capturado.exception))
                self.assertEqual(self.estado(), original)
        self.assertTrue(Delegacion.objects.filter(pk=ajena.pk).exists())
        self.assertTrue(Cargo.objects.filter(pk=ajeno.pk).exists())

    def test_esquema_no_disponible_da_ayuda_sin_detalles_sql(self):
        with patch.object(Delegacion.objects, "filter", side_effect=OperationalError("no such table: privado")):
            with self.assertRaisesMessage(CommandError, "migraciones") as capturado:
                self.comando()
        self.assertNotIn("privado", str(capturado.exception))
        self.assertEqual(self.estado(), ([], [], []))

    def test_error_de_programacion_no_se_oculta(self):
        with patch.object(Cargo.objects, "create", side_effect=TypeError("Error de programación")):
            with self.assertRaisesMessage(TypeError, "Error de programación"):
                self.comando()
        self.assertEqual(self.estado(), ([], [], []))
