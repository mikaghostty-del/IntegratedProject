"""Resolve the shared local SQLite path without invoking Git or opening SQLite."""
from pathlib import Path


def default_database_path(base_dir):
    base_dir = Path(base_dir).resolve()
    marker = base_dir / '.git'
    if marker.is_dir():
        return base_dir / 'db_agenda.sqlite3'
    if not marker.exists() and not marker.is_symlink():
        return base_dir / 'db_agenda.sqlite3'
    try:
        pointer = marker.read_text(encoding='utf-8').strip()
        if not pointer.startswith('gitdir: ') or '\n' in pointer:
            raise ValueError('gitdir inválido')
        target = pointer[len('gitdir: '):].strip()
        if not target:
            raise ValueError('gitdir vacío')
        gitdir = (base_dir / target).resolve()
        common = (gitdir / 'commondir').read_text(encoding='utf-8').strip()
        if not common or '\n' in common:
            raise ValueError('commondir inválido')
        common_dir = (gitdir / common).resolve()
        if common_dir.name != '.git' or not common_dir.is_dir():
            raise ValueError('commondir no apunta al directorio .git principal')
        return common_dir.parent / 'db_agenda.sqlite3'
    except (OSError, ValueError) as exc:
        raise ValueError(
            f'No se puede resolver el marcador .git de {base_dir}; '
            'corrija gitdir/commondir o defina DJANGO_DB_NAME explícitamente.'
        ) from exc
