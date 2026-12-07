"""Reglas puras de la inscripción de beneficios (RN-05)."""

import re

from django.core.exceptions import ValidationError

TELEFONO_CELULAR = re.compile(r'9\d{8}')


def validar_telefono(valor):
    """El contacto del formulario original tiene nueve dígitos y empieza en 9."""
    if not valor or not TELEFONO_CELULAR.fullmatch(str(valor)):
        raise ValidationError('Ingrese un teléfono de nueve dígitos que comience con 9.')
