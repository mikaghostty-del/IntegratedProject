"""Período real para la cabecera compartida de delegación; solo lectura."""
from django import template

from indicadores.models import Periodo

register = template.Library()


@register.simple_tag(takes_context=True)
def periodo_cabecera(context):
    """Período para la píldora de la cabecera (S5), sin escrituras.

    Prefiere el período explícito que la vista puso en el contexto —la
    selección de revisión o el filtro de agenda, cerrado incluido—; sin él,
    el único período abierto real. Con varios abiertos o ninguno devuelve
    (None, varios) para que la cabecera lo diga explícitamente, sin volver a
    un rótulo fijo.
    """
    explicito = context.get('periodo')
    if explicito is not None:
        return explicito, False
    abiertos = list(Periodo.objects.filter(abierto=True).order_by('fecha_inicio', 'pk')[:2])
    return (abiertos[0] if len(abiertos) == 1 else None), len(abiertos) > 1
