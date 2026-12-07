"""Deterministic path/settings checks; never open a database."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from config.local_database import default_database_path


class LocalDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.root = Path(self.scratch.name)
        self.main = self.root / 'main'
        self.main.mkdir()

    def test_standalone_and_normal_clone(self):
        self.assertEqual(default_database_path(self.main), self.main / 'db_agenda.sqlite3')
        (self.main / '.git').mkdir()
        self.assertEqual(default_database_path(self.main), self.main / 'db_agenda.sqlite3')

    def worktree(self, absolute=False):
        git = self.main / '.git'
        gitdir = git / 'worktrees' / 'preview'
        gitdir.mkdir(parents=True)
        preview = self.root / 'preview'
        preview.mkdir()
        pointer = str(gitdir) if absolute else '../main/.git/worktrees/preview'
        (preview / '.git').write_text('gitdir: ' + pointer + '\n', encoding='utf-8')
        (gitdir / 'commondir').write_text('../..\n', encoding='utf-8')
        return preview, gitdir

    def test_linked_worktrees_share_main_database(self):
        preview, _ = self.worktree()
        self.assertEqual(default_database_path(preview), self.main / 'db_agenda.sqlite3')

    def test_absolute_pointers(self):
        preview, gitdir = self.worktree(absolute=True)
        (gitdir / 'commondir').write_text(str(self.main / '.git'), encoding='utf-8')
        self.assertEqual(default_database_path(preview), self.main / 'db_agenda.sqlite3')

    def test_malformed_marker_rejected(self):
        for content in ('', 'not git', 'gitdir: ', 'gitdir: missing'):
            with self.subTest(content=content):
                (self.main / '.git').write_text(content, encoding='utf-8')
                with self.assertRaisesRegex(ValueError, 'marcador .git'):
                    default_database_path(self.main)

    def test_missing_or_invalid_commondir_rejected(self):
        preview, gitdir = self.worktree()
        for content in ('', 'missing', '../../not-git'):
            (gitdir / 'commondir').write_text(content, encoding='utf-8')
            with self.subTest(content=content), self.assertRaisesRegex(ValueError, 'marcador .git'):
                default_database_path(preview)
        # A different gitdir without commondir must also fail closed.
        other = self.root / 'other'
        other.mkdir()
        (preview / '.git').write_text('gitdir: ' + str(other), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'marcador .git'):
            default_database_path(preview)

    def settings(self, value=None):
        env = os.environ.copy()
        env['DJANGO_DEBUG'] = '1'
        env['DJANGO_MAIL_MODE'] = 'console'
        env.pop('DJANGO_DB_NAME', None)
        if value is not None:
            env['DJANGO_DB_NAME'] = value
        return subprocess.run(
            [sys.executable, '-c',
             'import json; from config import settings as s; '
             'print(json.dumps([str(s.DATABASES["default"]["NAME"]), '
             's.DATABASES["default"]["TEST"]["NAME"]]))'],
            env=env, capture_output=True, text=True, timeout=5,
        )

    def test_settings_default(self):
        result = self.settings()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        base = Path(__file__).resolve().parent.parent
        self.assertEqual(json.loads(result.stdout), [str(default_database_path(base)), ':memory:'])

    def test_explicit_overrides_preserved(self):
        base = Path(__file__).resolve().parent.parent
        for value, expected in (
            (':memory:', ':memory:'),
            (' custom.sqlite3 ', str(base / 'custom.sqlite3')),
            (str(self.root / 'explicit.sqlite3'), str(self.root / 'explicit.sqlite3')),
        ):
            with self.subTest(value=value):
                result = self.settings(value)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, '')
                self.assertEqual(json.loads(result.stdout), [expected, ':memory:'])

    def test_empty_and_legacy_rejected(self):
        base = Path(__file__).resolve().parent.parent
        for value, message in (
            ('  ', 'DJANGO_DB_NAME no puede estar vacío.'),
            ('db.sqlite3', 'La base db.sqlite3 anterior está protegida; use una base nueva.'),
            (str(base / 'db.sqlite3'), 'La base db.sqlite3 anterior está protegida; use una base nueva.'),
        ):
            with self.subTest(value=value):
                result = self.settings(value)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')
                self.assertIn(message, result.stderr)


if __name__ == '__main__':
    unittest.main()
