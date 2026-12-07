"""Reglas puras de archivo y teléfono, sin base de datos."""

from types import SimpleNamespace

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from actividades.validadores import MAX_BYTES, validar_archivo_evidencia, validar_telefono


class ValidarArchivoEvidencia(SimpleTestCase):
    def test_acepta_formatos_permitidos(self):
        for nombre in ("a.jpg", "a.JPEG", "a.png", "a.webp"):
            with self.subTest(nombre=nombre):
                validar_archivo_evidencia(SimpleNamespace(name=nombre, size=100))

    def test_rechaza_formatos_no_permitidos(self):
        for nombre in ("a.gif", "a.exe", "a.pdf", "a", "a.png.exe"):
            with self.subTest(nombre=nombre):
                with self.assertRaises(ValidationError):
                    validar_archivo_evidencia(SimpleNamespace(name=nombre, size=100))

    def test_limite_de_tamano_es_5_mb(self):
        self.assertEqual(MAX_BYTES, 5 * 1024 * 1024)
        validar_archivo_evidencia(SimpleNamespace(name="a.png", size=MAX_BYTES))
        with self.assertRaises(ValidationError):
            validar_archivo_evidencia(SimpleNamespace(name="a.png", size=MAX_BYTES + 1))


class ValidarTelefono(SimpleTestCase):
    def test_acepta_vacio_y_formatos_razonables(self):
        for valor in ("", "+56912345678", "912345678", "+56 9 1234 5678"):
            with self.subTest(valor=valor):
                validar_telefono(valor)

    def test_rechaza_letras_y_largos_invalidos(self):
        for valor in ("abc", "123", "+56-912-345", "9" * 16):
            with self.subTest(valor=valor):
                with self.assertRaises(ValidationError):
                    validar_telefono(valor)
