from django import template

from actividades.alertas import ConfiguracionAlertas
from actividades.models import Solicitud
from cuentas.alertas_actuales import seleccionar_alertas

register = template.Library()


@register.inclusion_tag('includes/_campana_alertas.html', takes_context=True)
def campana_alertas(context):
    request = context.get('request')
    seguimiento = context.get('seguimiento')
    configuracion = seguimiento.get('configuracion') if isinstance(seguimiento, dict) else None
    solicitud = context.get('solicitud')
    if not isinstance(configuracion, ConfiguracionAlertas):
        configuracion = (solicitud.__dict__.get('configuracion_alertas')
                         if isinstance(solicitud, Solicitud) else None)
    if not isinstance(configuracion, ConfiguracionAlertas):
        configuracion = None
    resultado = seleccionar_alertas(getattr(request, 'user', None), configuracion)
    if isinstance(solicitud, Solicitud) and resultado['configuracion']:
        solicitud.configuracion_alertas = resultado['configuracion']
    return {'campana': resultado}
