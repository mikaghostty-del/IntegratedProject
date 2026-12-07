"""Safety contracts for the optional browser tool; no browser dependency required."""
import asyncio
from contextlib import closing
import importlib.util
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "browser_actividades.py"


class BrowserRunnerSafetyTests(SimpleTestCase):
    def runner(self):
        spec = importlib.util.spec_from_file_location("browser_actividades", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_callback_leaves_running_loop_and_closes_worker_connections(self):
        runner = self.runner()
        caller = threading.get_ident()
        events = []

        def callback():
            with self.assertRaises(RuntimeError):
                asyncio.get_running_loop()
            events.append(('callback', threading.get_ident()))
            return 'materialized result'

        def close_connections():
            events.append(('close', threading.get_ident()))

        async def invoke():
            self.assertIsNotNone(asyncio.get_running_loop())
            return runner.orm_call(callback)

        with patch('django.db.connections.close_all', side_effect=close_connections):
            self.assertEqual(asyncio.run(invoke()), 'materialized result')
        self.assertEqual([event[0] for event in events], ['callback', 'close'])
        self.assertNotEqual(events[0][1], caller)
        self.assertEqual(events[0][1], events[1][1])

    def test_callback_failure_closes_connections_and_propagates(self):
        runner = self.runner()
        closed = []

        def callback():
            raise ValueError('synthetic failure')

        async def invoke():
            return runner.orm_call(callback)

        with patch('django.db.connections.close_all',
                   side_effect=lambda: closed.append(threading.get_ident())):
            with self.assertRaisesRegex(ValueError, 'synthetic failure'):
                asyncio.run(invoke())
        self.assertEqual(len(closed), 1)
        self.assertNotEqual(closed[0], threading.get_ident())

    def test_readonly_backup_is_independent_and_preserves_source(self):
        runner = self.runner()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source # prueba.sqlite3"
            target = Path(folder) / "copy.sqlite3"
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("CREATE TABLE proof (value TEXT)")
                db.execute("INSERT INTO proof VALUES ('original')")
            before = runner.sha256(source)
            runner.copy_database(source, target)
            with closing(sqlite3.connect(target)) as db, db:
                db.execute("UPDATE proof SET value='copy'")
            with closing(sqlite3.connect(source)) as db:
                self.assertEqual(db.execute("SELECT value FROM proof").fetchall(), [('original',)])
            self.assertEqual(runner.sha256(source), before)
            with closing(sqlite3.connect(target)) as db:
                self.assertEqual(db.execute("SELECT value FROM proof").fetchall(), [('copy',)])

    def test_same_path_rejected_without_mutation(self):
        runner = self.runner()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.sqlite3"
            with closing(sqlite3.connect(source)) as db, db:
                db.execute("CREATE TABLE proof (value TEXT)")
            before = runner.sha256(source)
            with self.assertRaises(ValueError):
                runner.copy_database(source, source)
            self.assertEqual(runner.sha256(source), before)

    def test_missing_source_never_created(self):
        runner = self.runner()
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "missing.sqlite3"
            target = Path(folder) / "copy.sqlite3"
            with self.assertRaises(FileNotFoundError):
                runner.copy_database(source, target)
            self.assertFalse(source.exists())
            self.assertFalse(target.exists())

    def test_help_has_no_runtime_side_effects(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                                capture_output=True, text=True, cwd=SCRIPT.parent)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        for text in ("--headed", "db_equipo_demo.sqlite3", "odd/browser-runs", "copy"):
            self.assertIn(text, result.stdout)
