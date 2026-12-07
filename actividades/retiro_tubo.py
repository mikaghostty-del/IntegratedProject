"""Retiro de listado, no edición de actividad ni de evidencia."""
from django.core.exceptions import PermissionDenied
from django.db import models, transaction
from django.http import Http404

from cuentas.models import Usuario
from cuentas.validadores import Rol
from .models import Actividad


@transaction.atomic
def retirar_del_tubo(usuario, pk):
    actor = Usuario.objects.get(pk=usuario.pk)
    if not actor.is_active or actor.rol != Rol.FUNCIONARIO:
        raise PermissionDenied
    propias = Actividad.objects.filter(pk=pk, funcionario=actor)
    # Reclamar la escritura antes de leer también serializa reintentos en SQLite.
    if not propias.update(ingresa_agenda=models.F("ingresa_agenda")):
        raise Http404
    actividad = propias.get()
    if not actividad.ingresa_agenda:
        return
    actividad.ingresa_agenda = False
    actividad._actor_cambio = actor
    # Solo este flag: no revalidar fecha/item históricos como si fuera una edición.
    # Model.save conserva pre/post_save y el historial canónico, sin debilitar
    # Actividad.save para ningún otro flujo. Nunca toca evidencia ni cupos.
    models.Model.save(actividad, update_fields=["ingresa_agenda"])
