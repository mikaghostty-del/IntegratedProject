from django.core.exceptions import PermissionDenied
from cuentas.models import Usuario
from cuentas.validadores import Rol


def actor_activo(usuario, rol):
    actor = Usuario.objects.filter(pk=usuario.pk, is_active=True, rol=rol).first()
    if actor is None:
        raise PermissionDenied('No tiene permiso para gestionar esta configuración.')
    if rol == Rol.DELEGADO and (not actor.delegacion_id or not actor.delegacion.activa):
        raise PermissionDenied('La delegación debe estar activa.')
    return actor
