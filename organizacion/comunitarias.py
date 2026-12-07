"""Autorización del catálogo, independiente de los demás mantenedores."""
from django.core.exceptions import PermissionDenied
from cuentas.models import Usuario
from cuentas.validadores import Rol
from .models import Delegacion, OrganizacionComunitaria


def actor_vigente(actor, *, escritura=False, bloqueo=False):
    if not actor.is_authenticated or not actor.pk:
        raise PermissionDenied('La cuenta no está autorizada.')
    vigente = Usuario.objects.filter(pk=actor.pk).first()
    roles = (Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO)
    if not vigente or not vigente.is_active or vigente.rol not in roles:
        raise PermissionDenied('La cuenta no está autorizada.')
    if vigente.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
        consulta = Delegacion.objects.select_for_update() if bloqueo else Delegacion.objects
        if not consulta.filter(pk=vigente.delegacion_id, activa=True).exists():
            raise PermissionDenied('La delegación no está activa.')
    return vigente


def objetivo_autorizado(actor, pk):
    objetivo = OrganizacionComunitaria.objects.select_for_update().filter(pk=pk).first()
    if objetivo is None:
        from django.http import Http404
        raise Http404
    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO) and objetivo.delegacion_id != actor.delegacion_id:
        raise PermissionDenied('La organización pertenece a otra delegación.')
    return objetivo
