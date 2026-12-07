"""Plazo de carga original; no restringe evidencia ni conversiones."""
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.exceptions import ValidationError
from django.utils import timezone


CIERRE = "La semana de realización cerró el lunes siguiente inclusive."


def hoy_local():
    return timezone.localdate(timezone=ZoneInfo("America/Santiago"))


def fecha_minima(hoy=None):
    hoy = hoy if hoy is not None else hoy_local()
    lunes = hoy - timedelta(days=hoy.weekday())
    return lunes - timedelta(days=7) if hoy.weekday() == 0 else lunes


def validar_carga_original(fecha, hoy=None):
    if fecha < fecha_minima(hoy):
        raise ValidationError(CIERRE)
