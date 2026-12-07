"""Selección de SQLite sin abrir ni modificar bases locales."""
import os
import runpy
from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from config.local_database import default_database_path


class ConfiguracionBaseTests(SimpleTestCase):
    raiz = Path(__file__).resolve().parents[2]

    def configurar(self, **variables):
        with patch.dict(os.environ, {"DJANGO_DEBUG": "1", **variables}, clear=True):
            return runpy.run_path(str(self.raiz / "config/settings.py"))

    def test_configuracion_regional_chilena(self):
        configuracion = self.configurar()
        self.assertEqual(configuracion["LANGUAGE_CODE"], "es-cl")
        self.assertEqual(configuracion["TIME_ZONE"], "America/Santiago")
        self.assertIs(configuracion["USE_I18N"], True)
        self.assertIs(configuracion["USE_TZ"], True)

    def test_zona_santiago_convierte_fechas_con_zona_en_verano_e_invierno(self):
        zona = ZoneInfo(self.configurar()["TIME_ZONE"])
        for mes, hora, desfase in ((1, 9, -3), (7, 8, -4)):
            with self.subTest(mes=mes):
                utc = datetime(2025, mes, 15, 12, tzinfo=timezone.utc)
                local = utc.astimezone(zona)
                self.assertEqual(local.utcoffset(), timedelta(hours=desfase))
                self.assertEqual(local.hour, hora)
                self.assertEqual(local.astimezone(timezone.utc), utc)
                self.assertIs(local.tzinfo, zona)

    def test_base_unica_del_clon_predeterminada(self):
        base = self.configurar()["DATABASES"]["default"]
        self.assertEqual(base, {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": default_database_path(self.raiz),
            "TEST": {"NAME": ":memory:"},
        })

    def test_entorno_prevalece_y_conserva_rutas_y_memoria(self):
        for valor, esperado in (
            (" otra.sqlite3 ", self.raiz / "otra.sqlite3"),
            ("datos/otra.sqlite3", self.raiz / "datos/otra.sqlite3"),
            (str(self.raiz / "absoluta.sqlite3"), self.raiz / "absoluta.sqlite3"),
            (":memory:", ":memory:"),
        ):
            with self.subTest(valor=valor):
                base = self.configurar(DJANGO_DB_NAME=valor)["DATABASES"]["default"]
                self.assertEqual(base["NAME"], esperado)
                self.assertEqual(base["TEST"], {"NAME": ":memory:"})
                self.assertEqual(base["ENGINE"], "django.db.backends.sqlite3")

    def test_nombre_vacio_se_rechaza(self):
        for valor in ("", "   "):
            with self.subTest(valor=valor), self.assertRaisesMessage(
                ImproperlyConfigured, "DJANGO_DB_NAME no puede estar vacío."
            ):
                self.configurar(DJANGO_DB_NAME=valor)

    def test_base_anterior_sigue_protegida(self):
        for valor in ("db.sqlite3", "datos/../db.sqlite3", str(self.raiz / "db.sqlite3")):
            with self.subTest(valor=valor), self.assertRaisesMessage(
                ImproperlyConfigured,
                "La base db.sqlite3 anterior está protegida; use una base nueva.",
            ):
                self.configurar(DJANGO_DB_NAME=valor)
