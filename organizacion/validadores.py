"""Reglas compartidas: catálogos activos y normalización del RUT de las personas."""
import re

from django.core.exceptions import ValidationError
from django.db import router
from django.db.models import Q


def normalizar_rut(valor):
    """Valida un RUT chileno y devuelve su forma canónica compacta (``12345678-5``).

    Un valor vacío devuelve ``''`` para que cada modelo decida si el RUT es
    obligatorio; el formato con puntos y guion también se acepta.
    """
    if not valor or not valor.strip():
        return ''
    texto = valor.strip().upper()
    if not re.fullmatch(r'(?:\d{1,3}(?:\.\d{3})+|\d+)-?[\dK]', texto):
        raise ValidationError('Ingrese un RUT válido.')
    compacto = texto.replace('.', '').replace('-', '')
    cuerpo, digito = compacto[:-1], compacto[-1]
    if not cuerpo or int(cuerpo) == 0:
        raise ValidationError('Ingrese un RUT válido.')
    suma = sum(int(numero) * (2 + posicion % 6)
               for posicion, numero in enumerate(reversed(cuerpo)))
    resto = 11 - suma % 11
    esperado = '0' if resto == 11 else 'K' if resto == 10 else str(resto)
    if digito != esperado:
        raise ValidationError('Ingrese un RUT válido.')
    return f'{int(cuerpo)}-{digito}'


def opciones_asignables(queryset, campo_activo, actual=None):
    """Opciones para un formulario: solo registros activos o el ya asignado."""
    return queryset.filter(Q(**{campo_activo: True}) | Q(pk=actual))


def validar_catalogos_activos(instancia, *, using=None, update_fields=None):
    """Impide asignar cargos o delegaciones inactivas en una nueva asignación."""
    using = using or instancia._state.db or router.db_for_write(type(instancia), instance=instancia)
    anteriores = {}
    if not instancia._state.adding:
        anteriores = (type(instancia)._base_manager.using(using).filter(pk=instancia.pk)
                      .values('cargo_id', 'delegacion_id').first() or {})
    errores = {}
    for nombre, activo, mensaje in (
        ('cargo', 'activo', 'No se puede asignar un cargo inactivo.'),
        ('delegacion', 'activa', 'No se puede asignar una delegación inactiva.'),
    ):
        campo = instancia._meta.get_field(nombre)
        if update_fields is not None and not {nombre, campo.attname}.intersection(update_fields):
            continue
        nuevo = getattr(instancia, campo.attname)
        if nuevo is None or anteriores.get(campo.attname) == nuevo:
            continue
        if campo.remote_field.model._base_manager.using(using).filter(
                pk=nuevo, **{activo: False}).exists():
            errores[nombre] = mensaje
    if errores:
        raise ValidationError(errores)
