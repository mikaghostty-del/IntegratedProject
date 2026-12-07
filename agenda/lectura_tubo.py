"""Delegation-wide listing only. Never use these queries for detail, files or writes."""
from django.core.exceptions import BadRequest
from django.db.models import Q

from cuentas.validadores import Rol
from indicadores.models import Item
from organizacion.models import Cargo


def alcance_tubo(usuario, modelo):
    consulta = modelo.objects.all()
    if usuario.rol in (Rol.FUNCIONARIO, Rol.DELEGADO):
        # A missing delegation must not accidentally select unassigned people.
        if usuario.delegacion_id is None:
            return consulta.none()
        return consulta.filter(funcionario__delegacion_id=usuario.delegacion_id,
                               item__delegacion_id=usuario.delegacion_id)
    return consulta


def seleccion_cargo(usuario, parametros):
    from .selectores import identificador

    items = Item.objects.all()
    if usuario.rol in (Rol.FUNCIONARIO, Rol.DELEGADO):
        items = items.filter(delegacion_id=usuario.delegacion_id) if usuario.delegacion_id else items.none()
    permitidos = Q(pk__in=items.values('cargo_id'))
    if usuario.rol == Rol.FUNCIONARIO and usuario.cargo_id:
        # An assigned default is valid even before its first delegation item exists.
        permitidos |= Q(pk=usuario.cargo_id)
    cargos = Cargo.objects.filter(permitidos).order_by('nombre', 'pk')
    valor = parametros.get('cargo', str(usuario.cargo_id or '') if usuario.rol == Rol.FUNCIONARIO else '')
    cargo_id = identificador(valor)
    if cargo_id and not cargos.filter(pk=cargo_id).exists():
        raise BadRequest('Cargo inválido para este alcance.')
    return cargo_id, list(cargos)


def listado_tubo(usuario, modelo, cargo_id):
    consulta = alcance_tubo(usuario, modelo)
    if cargo_id:
        consulta = consulta.filter(item__cargo_id=cargo_id)
    return consulta
