"""Retiro del compromiso desde El Tubo: baja del listado público, sin borrar datos (S23d)."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from actividades.solicitudes import MovimientoSolicitud, Solicitud
from cuentas.models import Usuario
from cuentas.validadores import Rol

REALIZADO_NO_ADMITE_RETIRO = "Un compromiso ya realizado no se retira del Tubo."


def alcance_retiro(usuario: Usuario):
    """Alcance del retiro: el dueño retira lo suyo; el Delegado lo de su delegación;
    Coordinador y Administrador alcanzan todas las delegaciones (S23d)."""
    consulta = Solicitud.objects.all()
    if usuario.rol == Rol.FUNCIONARIO:
        return consulta.filter(funcionario=usuario)
    if usuario.rol == Rol.DELEGADO:
        if usuario.delegacion_id is None:
            return consulta.none()
        return consulta.filter(funcionario__delegacion_id=usuario.delegacion_id)
    return consulta


@transaction.atomic
def retirar_del_tubo(usuario, pk: int) -> Solicitud:
    """Marca el compromiso con estado «Retirado» y registra el cambio con autor y fecha.

    Regla del Tubo (S23d): el retiro saca el compromiso del listado público sin borrar
    datos; sigue visible en «Mis compromisos» para el dueño y roles superiores. Es
    idempotente: repetir el POST no crea otro movimiento ni cambia el estado. Los
    compromisos ya realizados no se retiran: su estado concreto protege también la
    restricción de base ``solicitud_realizada_con_actividad``."""
    actor = Usuario.objects.get(pk=usuario.pk)
    if not actor.is_active:
        raise PermissionDenied
    propias = alcance_retiro(actor).filter(pk=pk)
    try:
        # Claim de la fila dentro de la transacción: serializa reintentos concurrentes.
        compromiso = propias.select_for_update().get()
    except Solicitud.DoesNotExist as error:
        raise Http404 from error
    if compromiso.estado == Solicitud.Estado.RETIRADO:
        return compromiso
    if compromiso.estado == Solicitud.Estado.REALIZADO:
        raise ValidationError(REALIZADO_NO_ADMITE_RETIRO)
    estado_anterior = compromiso.get_estado_display()
    compromiso.estado = Solicitud.Estado.RETIRADO
    compromiso.save(update_fields=["estado"])
    MovimientoSolicitud.objects.create(
        solicitud=compromiso, actor=actor,
        detalle=(f"Retiro del Tubo: el estado {estado_anterior} pasó a Retirado "
                 f"el {timezone.localdate():%d-%m-%Y}."))
    return compromiso
