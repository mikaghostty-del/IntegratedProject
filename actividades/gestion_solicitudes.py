"""Transactional request operations with fresh identity and revision checks."""
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone

from cuentas.models import Usuario
from cuentas.validadores import Rol
from .cierres import persistir_cierre_aprobado
from .solicitudes import Solicitud, MovimientoSolicitud

CONFLICTO = "La solicitud cambió. Recargue antes de reintentar."
MOTIVO_REPROGRAMACION_MAX = 2000
ESTADOS_REPROGRAMABLES = (
    Solicitud.Estado.INGRESADO, Solicitud.Estado.PENDIENTE, Solicitud.Estado.EN_PROCESO,
)


def admite_reprogramacion(solicitud: Solicitud) -> bool:
    """Limita el cambio de plazo al avance editable sin foto enviada."""
    return solicitud.estado in ESTADOS_REPROGRAMABLES and not solicitud.foto


@transaction.atomic
def reprogramar(usuario: Usuario, pk: int, revision: int, fecha_limite: date, motivo: str) -> Solicitud:
    """Cambia solo el plazo y registra la decisión en la misma transacción."""
    usuario = identidad(usuario)
    if usuario.rol != Rol.DELEGADO or usuario.delegacion_id is None:
        raise PermissionDenied
    solicitud = reclamar(usuario, pk, revision)
    if not admite_reprogramacion(solicitud):
        raise ValidationError("Solo se puede reprogramar un compromiso abierto sin foto enviada.")
    anterior = solicitud.fecha_limite
    if type(fecha_limite) is not date or fecha_limite < timezone.localdate():
        raise ValidationError("La nueva fecha límite debe ser hoy o posterior.")
    if fecha_limite == anterior:
        raise ValidationError("La nueva fecha límite debe ser distinta de la actual.")
    motivo = motivo.strip()
    if not motivo or len(motivo) > MOTIVO_REPROGRAMACION_MAX:
        raise ValidationError(f"Ingrese un motivo de hasta {MOTIVO_REPROGRAMACION_MAX} caracteres.")
    estado = solicitud.get_estado_display()
    solicitud.fecha_limite = fecha_limite
    solicitud.save(update_fields=["fecha_limite"])
    registrar_movimiento(solicitud, usuario, (
        f"Reprogramación · {anterior.isoformat()} → {fecha_limite.isoformat()}"
        f" · {estado} → {estado} · Motivo: {motivo}"
    ))
    return solicitud


def identidad(usuario):
    usuario = Usuario.objects.get(pk=usuario.pk)
    if not usuario.is_active or usuario.rol not in (Rol.FUNCIONARIO, Rol.DELEGADO):
        raise PermissionDenied
    return usuario


def visibles(usuario):
    consulta = Solicitud.objects.select_related("funcionario", "item", "actividad__evidencia")
    if usuario.rol == Rol.FUNCIONARIO:
        return consulta.filter(funcionario=usuario)
    if usuario.rol == Rol.DELEGADO:
        return consulta.filter(funcionario__delegacion_id=usuario.delegacion_id)
    raise PermissionDenied


def reclamar(usuario, pk, revision):
    solicitud = get_object_or_404(visibles(usuario), pk=pk)
    # First write claims this version, including on SQLite where row locks are unavailable.
    if not Solicitud.objects.filter(pk=pk, revision=revision).update(revision=F("revision") + 1):
        raise ValidationError(CONFLICTO)
    solicitud.refresh_from_db()
    return solicitud


def registrar_movimiento(solicitud, usuario, detalle):
    MovimientoSolicitud.objects.create(solicitud=solicitud, actor=usuario, detalle=detalle)


@transaction.atomic
def registrar(usuario, solicitud):
    usuario = identidad(usuario)
    if usuario.rol == Rol.FUNCIONARIO:
        solicitud.funcionario = usuario
    elif solicitud.funcionario.delegacion_id != usuario.delegacion_id:
        raise PermissionDenied
    solicitud.creador = usuario
    solicitud.estado = Solicitud.Estado.INGRESADO
    solicitud.full_clean()
    from .cupos import admitir
    with admitir(solicitud.funcionario_id):
        solicitud.save()
        registrar_movimiento(solicitud, usuario, "Ingresado · Responsable: " + solicitud.funcionario.get_full_name())
        return solicitud


@transaction.atomic
def enviar_foto(usuario, pk, revision, foto, tipo_declarado='', beneficiario_declarado=''):
    """Envía la foto de una solicitud para verificar.

    ``tipo_declarado``/``beneficiario_declarado`` siguen aceptándose por
    compatibilidad con llamadores anteriores, pero ya no se capturan ni se
    exigen (S3/T3): si llegan valores, solo quedan como historial.
    """
    usuario = identidad(usuario)
    if usuario.rol != Rol.FUNCIONARIO:
        raise PermissionDenied
    solicitud = reclamar(usuario, pk, revision)
    if solicitud.estado in (Solicitud.Estado.POR_VERIFICAR, Solicitud.Estado.REALIZADO):
        raise ValidationError("La foto ya fue enviada para verificar.")
    if tipo_declarado or beneficiario_declarado:
        solicitud.tipo_declarado = tipo_declarado or solicitud.tipo_declarado
        solicitud.beneficiario_declarado = beneficiario_declarado or solicitud.beneficiario_declarado
    solicitud.foto = foto
    solicitud.estado = Solicitud.Estado.POR_VERIFICAR
    solicitud.full_clean()
    # Claim and validate before ImageField writes to storage.
    solicitud.save(update_fields=["foto", "estado", "tipo_declarado", "beneficiario_declarado"])
    detalle = "Foto enviada · Por verificar"
    if solicitud.tipo_declarado or solicitud.beneficiario_declarado:
        detalle += (" · Tipo: " + solicitud.get_tipo_declarado_display()
                    + " · Beneficiario: " + solicitud.get_beneficiario_declarado_display())
    registrar_movimiento(solicitud, usuario, detalle)
    return solicitud


@transaction.atomic
def revisar(usuario: Usuario, pk: int, revision: int, accion: str, motivo: str = "") -> Solicitud:
    """Autoriza y reclama la revisión antes de decidir sobre la foto."""
    usuario = identidad(usuario)
    if usuario.rol != Rol.DELEGADO:
        raise PermissionDenied
    solicitud = reclamar(usuario, pk, revision)
    if solicitud.estado != Solicitud.Estado.POR_VERIFICAR:
        raise ValidationError("Solo se puede revisar una solicitud por verificar.")
    if accion == "rechazar":
        if not motivo.strip():
            raise ValidationError("El motivo del rechazo es obligatorio.")
        solicitud.estado = Solicitud.Estado.EN_PROCESO
        solicitud.save(update_fields=["estado"])
        registrar_movimiento(solicitud, usuario, "Foto rechazada · " + motivo)
        return solicitud
    if accion != "aprobar":
        raise ValidationError("Acción desconocida.")
    actividad = persistir_cierre_aprobado(solicitud, usuario)
    registrar_movimiento(solicitud, usuario, "Realizado · Foto aprobada · " + actividad.codigo)
    return solicitud


@transaction.atomic
def cambiar_estado(usuario, pk, revision, estado, nota):
    usuario = identidad(usuario)
    solicitud = reclamar(usuario, pk, revision)
    permitidos = (Solicitud.Estado.INGRESADO, Solicitud.Estado.PENDIENTE, Solicitud.Estado.EN_PROCESO)
    if solicitud.estado not in permitidos or estado not in permitidos:
        raise ValidationError("Solo se puede cambiar el avance antes de enviar la foto para verificar.")
    solicitud.estado = estado
    if nota:
        solicitud.dependencia = nota
    solicitud.save(update_fields=["estado", "dependencia"])
    registrar_movimiento(solicitud, usuario, solicitud.get_estado_display() + (" · " + nota if nota else ""))
    return solicitud


@transaction.atomic
def reasignar(usuario, pk, revision, funcionario, item, nota):
    usuario = identidad(usuario)
    if usuario.rol != Rol.DELEGADO:
        raise PermissionDenied
    solicitud = reclamar(usuario, pk, revision)
    if solicitud.estado in (Solicitud.Estado.POR_VERIFICAR, Solicitud.Estado.REALIZADO):
        raise ValidationError("No se puede reasignar una solicitud por verificar o realizada.")
    funcionario = Usuario.objects.get(pk=funcionario.pk)
    if funcionario.delegacion_id != usuario.delegacion_id:
        raise PermissionDenied
    anterior = solicitud.funcionario.get_full_name()
    solicitud.funcionario, solicitud.item = funcionario, item
    solicitud.full_clean()
    solicitud.save(update_fields=["funcionario", "item"])
    registrar_movimiento(solicitud, usuario, f"Reasignación: {anterior} → {funcionario.get_full_name()} · {nota}")
    return solicitud
