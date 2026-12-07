"""Clasificación de plazos y avisos calculados a partir de una instantánea global."""
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING

from django.db.models import Q
from django.utils import timezone

from organizacion.models import ReglaAlerta

if TYPE_CHECKING:
    from .solicitudes import Solicitud


def cierre_fuera_de_plazo(solicitud: 'Solicitud') -> bool:
    """Compare the recorded approval date with the deadline, never with today."""
    if solicitud.estado != solicitud.Estado.REALIZADO or solicitud.fecha_limite is None:
        return False
    actividad = solicitud.actividad
    return (actividad is not None and actividad.fecha is not None
            and actividad.fecha > solicitud.fecha_limite)


@dataclass(frozen=True)
class ReglaConfigurada:
    nombre: str
    prioridad: str
    activa: bool


@dataclass(frozen=True)
class ConfiguracionAlertas:
    dias_anticipacion: int
    por_vencer: ReglaConfigurada | None
    vencida: ReglaConfigurada | None


def cargar_configuracion():
    reglas = {r.tipo: r for r in ReglaAlerta.objects.all()}

    def metadata(tipo):
        regla = reglas.get(tipo)
        return ReglaConfigurada(regla.nombre, regla.prioridad, regla.activa) if regla else None

    proxima = reglas.get('por_vencer')
    return ConfiguracionAlertas(proxima.dias_anticipacion if proxima else 7,
                                metadata('por_vencer'), metadata('vencida'))


def clasificar(fecha_limite, estado, *, configuracion, hoy=None):
    hoy = hoy or timezone.localdate()
    if estado == 'realizado':
        return 'realizado'
    if fecha_limite < hoy:
        return 'vencida'
    if fecha_limite <= hoy + timedelta(days=configuracion.dias_anticipacion):
        return 'por_vencer'
    return 'en_plazo'


def condiciones_plazo(configuracion, hoy=None):
    hoy = hoy or timezone.localdate()
    pendiente = ~Q(estado='realizado')
    limite = hoy + timedelta(days=configuracion.dias_anticipacion)
    return {
        'realizado': Q(estado='realizado'),
        'vencida': pendiente & Q(fecha_limite__lt=hoy),
        'por_vencer': pendiente & Q(fecha_limite__gte=hoy, fecha_limite__lte=limite),
        'en_plazo': pendiente & Q(fecha_limite__gt=limite),
    }


def aviso_plazo(fecha_limite, estado, *, configuracion, hoy=None):
    hoy = hoy or timezone.localdate()
    tipo = clasificar(fecha_limite, estado, configuracion=configuracion, hoy=hoy)
    if tipo not in ('por_vencer', 'vencida'):
        return None
    regla = getattr(configuracion, tipo)
    if not regla or not regla.activa:
        return None
    dias = (fecha_limite - hoy).days
    if dias == 0:
        mensaje = 'Esta solicitud vence hoy'
    elif dias > 0:
        mensaje = f"Esta solicitud vence en {dias} {'día' if dias == 1 else 'días'}"
    else:
        dias = -dias
        mensaje = f"Está vencida hace {dias} {'día' if dias == 1 else 'días'}"
    return dict(tipo=tipo, nombre=regla.nombre, prioridad=regla.prioridad,
                mensaje=mensaje, fecha_limite=fecha_limite)
