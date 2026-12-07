"""Configuración aislada: no carga credenciales ni abre conexiones externas."""
import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


class ConfiguracionCorreoTests(SimpleTestCase):
    def configurar(self, **variables):
        with patch.dict(os.environ, {"DJANGO_DEBUG": "1", **variables}, clear=True):
            return runpy.run_path(str(Path(__file__).resolve().parents[2] / "config/settings.py"))

    def test_consola_sigue_siendo_el_valor_predeterminado(self):
        config = self.configurar()
        self.assertEqual(config["MAILERS"]["default"], {
            "BACKEND": "django.core.mail.backends.console.EmailBackend",
        })
        self.assertEqual(config["PASSWORD_RESET_TIMEOUT"], 3600)

    def test_smtp_gmail_y_cambio_de_cuenta_por_entorno(self):
        for cuenta in ("primera@example.com", "otra@example.com"):
            config = self.configurar(DJANGO_MAIL_MODE="smtp", DJANGO_SMTP_USER=cuenta,
                                     DJANGO_SMTP_PASSWORD="fixture-no-real")
            self.assertEqual(config["DEFAULT_FROM_EMAIL"], cuenta)
            self.assertEqual(config["MAILERS"]["default"]["OPTIONS"], {
                "host": "smtp.gmail.com", "port": 587, "username": cuenta,
                "password": "fixture-no-real", "use_tls": True, "timeout": 10,
            })

    def test_smtp_sin_credenciales_o_modo_invalido_no_inicia(self):
        for variables in ({"DJANGO_MAIL_MODE": "smtp"}, {"DJANGO_MAIL_MODE": "otro"}):
            with self.assertRaises(ImproperlyConfigured):
                self.configurar(**variables)
