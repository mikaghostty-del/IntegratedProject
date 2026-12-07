from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import models
from django.test import TestCase


class CatalogosIdentidadTests(TestCase):
    """Catálogos mínimos compartidos; no se presupone CRUD ni nombres únicos."""

    def obtener_modelo(self, nombre):
        try:
            return apps.get_model("organizacion", nombre)
        except LookupError:
            self.fail(
                f"Falta el modelo organizacion.{nombre} del contrato de identidad."
            )

    def comprobar_nombre(self, modelo):
        campo = modelo._meta.get_field("nombre")
        self.assertIsInstance(campo, models.CharField)
        self.assertEqual(campo.max_length, 150)
        self.assertFalse(campo.blank)
        self.assertFalse(campo.null)
        self.assertFalse(campo.unique)

    def test_delegacion_tiene_nombre_obligatorio_de_150_caracteres(self):
        delegacion = self.obtener_modelo("Delegacion")
        self.comprobar_nombre(delegacion)

    def test_cargo_tiene_nombre_obligatorio_de_150_caracteres(self):
        cargo = self.obtener_modelo("Cargo")
        self.comprobar_nombre(cargo)

    def test_delegacion_rechaza_nombre_vacio_en_validacion_y_guardado(self):
        delegacion = self.obtener_modelo("Delegacion")
        for nombre in ("", "   ", "\t\n"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ValidationError):
                    delegacion(nombre=nombre).full_clean()
                with self.assertRaises(ValidationError):
                    delegacion.objects.create(nombre=nombre)
        self.assertEqual(delegacion.objects.count(), 0)

    def test_cargo_rechaza_nombre_vacio_en_validacion_y_guardado(self):
        cargo = self.obtener_modelo("Cargo")
        for nombre in ("", "   ", "\t\n"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ValidationError):
                    cargo(nombre=nombre).full_clean()
                with self.assertRaises(ValidationError):
                    cargo.objects.create(nombre=nombre)
        self.assertEqual(cargo.objects.count(), 0)

    def test_delegacion_valida_limite_y_no_impone_unicidad(self):
        delegacion = self.obtener_modelo("Delegacion")
        delegacion(nombre="N" * 150).full_clean()
        with self.assertRaises(ValidationError):
            delegacion(nombre="N" * 151).full_clean()
        primera = delegacion.objects.create(nombre="Norte")
        segunda = delegacion.objects.create(nombre="Norte")
        self.assertNotEqual(primera.pk, segunda.pk)

    def test_cargo_valida_limite_y_no_impone_unicidad(self):
        cargo = self.obtener_modelo("Cargo")
        cargo(nombre="A" * 150).full_clean()
        with self.assertRaises(ValidationError):
            cargo(nombre="A" * 151).full_clean()
        primero = cargo.objects.create(nombre="Analista")
        segundo = cargo.objects.create(nombre="Analista")
        self.assertNotEqual(primero.pk, segundo.pk)

    def test_catalogos_sin_referencias_pueden_borrarse(self):
        delegacion = self.obtener_modelo("Delegacion")
        cargo = self.obtener_modelo("Cargo")
        for modelo in (delegacion, cargo):
            with self.subTest(modelo=modelo._meta.label):
                registro = modelo.objects.create(nombre="Sin referencias")
                identificador = registro.pk
                registro.delete()
                self.assertFalse(modelo.objects.filter(pk=identificador).exists())
