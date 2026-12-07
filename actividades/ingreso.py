"""Comandos de registro para entidades armadas y aún no guardadas."""
from django.core.files import File
from django.db import transaction

from cuentas.models import Usuario

from . import gestion_solicitudes as gestion
from .calendario import validar_carga_original
from .cupos import admitir
from .models import Actividad, Evidencia
from .solicitudes import Solicitud


@transaction.atomic
def registrar_actividad(actividad: Actividad, foto: File | None = None) -> Actividad:
    """Revalida el plazo y registra la actividad y su evidencia bajo el mismo cupo."""
    validar_carga_original(actividad.fecha)
    with admitir(actividad.funcionario_id):
        actividad.save()
        if foto:
            Evidencia.objects.create(actividad=actividad, archivo=foto)
    return actividad


@transaction.atomic
def registrar_compromiso(
    usuario: Usuario, solicitud: Solicitud, foto: File | None = None,
) -> Solicitud:
    """Registra la solicitud y, si hay foto, la envía a verificar en la misma transacción."""
    solicitud = gestion.registrar(usuario, solicitud)
    if foto:
        solicitud = gestion.enviar_foto(usuario, solicitud.pk, solicitud.revision, foto)
    return solicitud
