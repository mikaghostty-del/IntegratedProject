"""Ejecuta la prueba de concurrencia con una base SQLite temporal, nunca la real."""
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
import django

django.setup()
from django.conf import settings
from django.test.runner import DiscoverRunner

with TemporaryDirectory(dir=ROOT / '.venv', prefix='score-race-') as carpeta:
    settings.DATABASES['default']['TEST']['NAME'] = str(Path(carpeta) / 'test.sqlite3')
    result = DiscoverRunner(verbosity=1, interactive=False).run_tests(
        ['actividades.tests.test_elegibilidad_puntaje.RevisionConcurrenteTests'])
raise SystemExit(result)
