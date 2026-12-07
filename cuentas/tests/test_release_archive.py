"""Validate inert archives through the public CLI."""
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parents[2] / 'deploy/aws/validate_release.py'
REQUIRED = ['manage.py', 'requirements.txt', 'requirements-deploy.txt', 'deploy/aws/Dockerfile', 'deploy/aws/nginx.conf.example', 'config/settings_ec2.py']

class ReleaseArchiveCLI(SimpleTestCase):
    def check_archive(self, extra=(), required_dir=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'source.tar'
            with tarfile.open(path, 'w') as tar:
                for name in REQUIRED:
                    info = tarfile.TarInfo(name)
                    if required_dir and name == 'manage.py':
                        info.type = tarfile.DIRTYPE
                        tar.addfile(info)
                    else:
                        data = b'inert\n'
                        info.size = len(data)
                        tar.addfile(info, io.BytesIO(data))
                for name, kind in extra:
                    info = tarfile.TarInfo(name)
                    info.type = kind
                    if kind == tarfile.SYMTYPE:
                        info.linkname = 'manage.py'
                    tar.addfile(info, io.BytesIO(b'') if kind == tarfile.REGTYPE else None)
            before = path.read_bytes()
            p = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)
            self.assertEqual(path.read_bytes(), before)
            return p.returncode, p.stdout, p.stderr

    def test_valid(self):
        self.assertEqual(self.check_archive(), (0, 'Archivo válido.\n', ''))

    def test_rejected(self):
        for name, kind in [('manage.py', tarfile.REGTYPE), ('./manage.py', tarfile.REGTYPE), ('../x', tarfile.REGTYPE), ('/x', tarfile.REGTYPE), ('config/x.pem', tarfile.REGTYPE), ('config/x.sql', tarfile.REGTYPE), ('config/.env', tarfile.REGTYPE), ('media/a', tarfile.REGTYPE), ('config/link', tarfile.SYMTYPE), ('config/device', tarfile.CHRTYPE)]:
            with self.subTest(name=name):
                self.assertEqual(self.check_archive([(name, kind)]), (2, '', 'error: archivo no permitido\n'))
        self.assertEqual(self.check_archive(required_dir=True), (2, '', 'error: archivo no permitido\n'))
