"""Operaciones de dominio para la revisión de puntaje."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Exists, F, OuterRef

from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo

from .models import Actividad, CorreccionActividad, Evidencia
from .validadores import confirma_gestion_puntuable

CORRECCIONES_PENDIENTES = (
    CorreccionActividad.Estado.SOLICITADA,
    CorreccionActividad.Estado.ENVIADA,
)


class RevisionPuntajeInvalida(ValidationError):
    """La decisión no cumple las reglas de revisión de puntaje."""


@transaction.atomic
def revisar_puntaje(
    actividad: Actividad, usuario: Usuario, *, revision: int, puntuar: bool,
    tipo: str = '', beneficiario: str = '',
) -> None:
    """Registra la decisión, confirmaciones y bitácora si la revisión sigue vigente."""
    from .gestion_solicitudes import identidad
    from .senales import registrar
    from .historial import CambioActividad

    actor = identidad(usuario)
    actual = Actividad.objects.select_related('funcionario').get(pk=actividad.pk)
    if actor.rol != Rol.DELEGADO or actor.delegacion_id != actual.funcionario.delegacion_id:
        raise PermissionDenied('Solo el Delegado activo de la delegación puede revisar.')
    periodo = Periodo.objects.select_for_update().filter(
        abierto=True, fecha_inicio__lte=actual.fecha, fecha_fin__gte=actual.fecha).first()
    if not periodo:
        raise ValidationError('El período de esta actividad está cerrado.')
    if CorreccionActividad.objects.filter(actividad=actual, estado__in=CORRECCIONES_PENDIENTES).exists():
        raise ValidationError('La corrección solicitada está pendiente.')
    if not Evidencia.objects.filter(actividad=actual, estado=Evidencia.Estado.APROBADA).exists():
        raise ValidationError('La evidencia debe estar aprobada.')
    if (not isinstance(puntuar, bool) or tipo not in dict(Actividad.TIPO_CHOICES)
            or beneficiario not in dict(Actividad.BENEFICIARIO_CHOICES)):
        raise RevisionPuntajeInvalida('Confirme el tipo, beneficiario y decisión de puntaje.')
    if puntuar:
        if not confirma_gestion_puntuable(tipo, beneficiario):
            if not tipo or not beneficiario:
                raise RevisionPuntajeInvalida('Para puntuar, confirme ejecución final y atención no delegada.')
            raise RevisionPuntajeInvalida('Esta gestión está excluida del puntaje.')
        if not (actual.contacto.strip() and actual.telefono.strip()) and not actual.es_constancia_de_cierre():
            raise RevisionPuntajeInvalida('Esta gestión está excluida del puntaje.')

    confirmaciones = {}
    detalle = {'puntuar': puntuar}
    if tipo:
        confirmaciones['tipo_confirmado'] = detalle['tipo'] = tipo
    if beneficiario:
        confirmaciones['beneficiario_confirmado'] = detalle['beneficiario'] = beneficiario

    # La escritura condicional protege también en SQLite, sin bloqueo de fila.
    activas = CorreccionActividad.objects.filter(
        actividad_id=OuterRef('pk'), estado__in=CORRECCIONES_PENDIENTES)
    actualizadas = (Actividad.objects.filter(
        pk=actividad.pk, revision_puntaje=revision, evidencia__estado=Evidencia.Estado.APROBADA)
        .alias(_correccion_activa=Exists(activas)).filter(_correccion_activa=False)
        .update(puntuar=puntuar, revision_puntaje=F('revision_puntaje') + 1, **confirmaciones))
    if not actualizadas:
        raise ValidationError('La decisión cambió. Recargue antes de reintentar.')
    CorreccionActividad.objects.filter(actividad=actual, estado=CorreccionActividad.Estado.APROBADA).update(
        estado=CorreccionActividad.Estado.RESUELTA)
    registrar(actual, CambioActividad.Accion.PUNTAJE, actor, detalle)
    actividad.refresh_from_db()
