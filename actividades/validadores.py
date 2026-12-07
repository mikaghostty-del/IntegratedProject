"""Reglas puras de archivo y teléfono para Actividades."""

import os
import re

from django.core.exceptions import ValidationError

EJECUCION = 'ejecucion'
ATENCION_NO_DELEGADA = 'otro'
# Un carácter que sobreviviría a str.strip(), también en el filtro ORM regex.
CONTACTO_NO_VACIO = '[^\t-\r\x1c-\x20\x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]'

EXTENSIONES_PERMITIDAS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_BYTES = 5 * 1024 * 1024  # 5 MB


def confirma_gestion_puntuable(tipo: str, beneficiario: str) -> bool:
    """Solo puntúa una ejecución final con atención no delegada."""
    return tipo == EJECUCION and beneficiario == ATENCION_NO_DELEGADA


def validar_archivo_evidencia(archivo):
    extension = os.path.splitext(archivo.name or "")[1].lower()
    if extension not in EXTENSIONES_PERMITIDAS:
        raise ValidationError("Formato no permitido. Use JPG, PNG o WEBP.")
    if archivo.size > MAX_BYTES:
        raise ValidationError("El archivo supera los 5 MB.")


def validar_telefono(valor):
    if valor and not re.fullmatch(r"\+?[0-9 ]{8,15}", valor):
        raise ValidationError("Ingrese un teléfono válido.")