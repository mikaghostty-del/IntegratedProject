"""Política pura: las banderas técnicas nunca conceden autoridad del producto."""

from django.core.exceptions import PermissionDenied

from .validadores import Rol


def es_administrador(usuario):
    return bool(usuario.is_authenticated and usuario.is_active and usuario.rol == Rol.ADMINISTRADOR)


def exigir_administrador(usuario):
    if not es_administrador(usuario):
        raise PermissionDenied("Solo un Administrador activo puede administrar usuarios.")
