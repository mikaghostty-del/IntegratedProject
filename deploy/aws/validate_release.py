#!/usr/bin/env python3
"""Validate a reviewed source tar without extracting or executing it (Python 3.9+)."""
import os
from pathlib import PurePosixPath
import sys
import tarfile

ROOTS = {'manage.py', 'requirements.txt', 'requirements-deploy.txt', '.dockerignore',
         'config', 'cuentas', 'actividades', 'agenda', 'indicadores', 'organizacion',
         'templates', 'deploy'}
REQUIRED = {'manage.py', 'requirements.txt', 'requirements-deploy.txt',
            'deploy/aws/Dockerfile', 'deploy/aws/nginx.conf.example', 'config/settings_ec2.py'}
DEPLOY = {'deploy', 'deploy/aws', 'deploy/aws/Dockerfile', 'deploy/aws/nginx.conf.example'}
SUFFIXES = {'.db', '.sqlite', '.sqlite3', '.pem', '.key', '.p12', '.pfx', '.sql', '.dump', '.pyc'}


def validate(filename):
    if not filename.endswith('.tar') or os.path.islink(filename) or not os.path.isfile(filename):
        raise ValueError()
    seen = set()
    regular = set()
    with tarfile.open(filename, 'r:') as archive:
        for member in archive:
            raw = member.name
            path = PurePosixPath(raw)
            parts = path.parts
            name = str(path)
            if (not raw or not parts or path.is_absolute() or '..' in parts or '\\' in raw
                    or parts[0] not in ROOTS or name in seen
                    or not (member.isfile() or member.isdir())
                    or any(p.startswith('.env') or p in {'.git', '.venv', 'venv', '__pycache__', 'media'} for p in parts)
                    or path.suffix.lower() in SUFFIXES
                    or (parts[0] == 'deploy' and name not in DEPLOY)):
                raise ValueError()
            seen.add(name)
            if member.isfile():
                regular.add(name)
        if not REQUIRED <= regular:
            raise ValueError()


def main():
    if len(sys.argv) != 2:
        print('Usage: validate_release.py SOURCE.tar', file=sys.stderr)
        return 2
    try:
        validate(sys.argv[1])
    except (OSError, ValueError, tarfile.TarError):
        print('error: archivo no permitido', file=sys.stderr)
        return 2
    print('Archivo válido.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
