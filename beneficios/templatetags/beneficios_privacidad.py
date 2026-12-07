"""Filtros de plantilla de Beneficios: el RUT se enmascara en el listado.

La regla vive en :mod:`beneficios.privacidad`; el filtro solo la expone al
listado, que siempre muestra el RUT enmascarado (sección 3, datos de menores).
"""

from django import template

from ..privacidad import enmascarar_rut

register = template.Library()


@register.filter(name='rut_enmascarado')
def rut_enmascarado(valor):
    """``12345678-5`` se muestra como ``12.***.***-5``."""
    return enmascarar_rut(valor)
