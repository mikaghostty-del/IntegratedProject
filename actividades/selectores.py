"""Consultas acotadas para la asignación, sin ampliar acceso a evidencias."""
from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import Item


def funcionarios_asignables(delegado):
    return Usuario.objects.filter(
        is_active=True, rol=Rol.FUNCIONARIO,
        delegacion_id=delegado.delegacion_id).order_by("first_name", "pk")


def items_asignables(delegado):
    return Item.objects.filter(
        activo=True, delegacion_id=delegado.delegacion_id).order_by("nombre", "pk")
