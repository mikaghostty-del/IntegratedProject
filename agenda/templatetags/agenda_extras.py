"""Formato de la agenda; porcentajes CSS/SVG siempre sin separador local."""
from decimal import Decimal

from django import template

from agenda.cumplimiento import CIEN, TOPE_ITEM, nivel, redondear

register = template.Library()


@register.filter
def entero(valor):
    return redondear(valor)


@register.filter
def sem(valor):
    return {'verde': 'v', 'ambar': 'a', 'rojo': 'r'}[nivel(valor)]


def fraccion_visual(valor):
    """Escala 0–120; limita solo la geometría, nunca el resultado mostrado."""
    return max(Decimal('0'), min(TOPE_ITEM, Decimal(valor))) / TOPE_ITEM


@register.filter
def ancho_cumplimiento(valor):
    return format(fraccion_visual(valor) * CIEN, '.2f')


@register.filter
def trazo(valor):
    return format(fraccion_visual(valor) * Decimal('263.9'), '.2f')


@register.filter
def meta(valor):
    numero = Decimal(valor)
    if numero % 1 == 0:
        return str(int(numero))
    return format(numero.quantize(Decimal('.01')), 'f').rstrip('0').rstrip('.')


@register.filter
def iniciales(usuario):
    return ''.join(parte[:1] for parte in (usuario.first_name, usuario.last_name)).upper()
