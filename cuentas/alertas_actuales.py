"""Lectura efímera de alertas, acotada por la identidad persistida."""
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from actividades.alertas import aviso_plazo, cargar_configuracion, condiciones_plazo
from actividades.models import Solicitud
from agenda.lectura_tubo import alcance_tubo
from agenda.reconocimientos_selectores import alertas_reclamos
from cuentas.models import Usuario
from cuentas.validadores import Rol


def seleccionar_alertas(usuario, configuracion=None):
    vacio = {'total': 0, 'avisos': [], 'configuracion': None}
    if not getattr(usuario, 'is_authenticated', False) or not getattr(usuario, 'pk', None):
        return vacio
    actor = Usuario.objects.select_related('delegacion').filter(pk=usuario.pk, is_active=True).first()
    if not actor or actor.rol not in Rol.values:
        return vacio
    if actor.rol in (Rol.FUNCIONARIO, Rol.DELEGADO) and (
            not actor.delegacion_id or not actor.delegacion or not actor.delegacion.activa):
        return vacio
    configuracion = configuracion or cargar_configuracion()
    hoy = timezone.localdate()
    condiciones = condiciones_plazo(configuracion, hoy=hoy)
    tipos = [tipo for tipo in ('vencida', 'por_vencer')
             if getattr(configuracion, tipo) and getattr(configuracion, tipo).activa]
    base = alcance_tubo(actor, Solicitud)
    if actor.rol == Rol.FUNCIONARIO:
        base = base.filter(funcionario_id=actor.pk)
    filtro = Q(pk__in=[])
    for tipo in tipos:
        filtro |= condiciones[tipo]
    base = base.filter(filtro)
    globales = actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR)
    if globales:
        conteos = base.aggregate(**{tipo: Count('pk', filter=condiciones[tipo]) for tipo in tipos}) if tipos else {}
        avisos = [{'nombre': getattr(configuracion, tipo).nombre,
                   'prioridad': getattr(configuracion, tipo).prioridad,
                   'cantidad': conteos[tipo],
                   'url': f"{reverse('agenda:tubo')}?solicitud_urgencia={tipo}"}
                  for tipo in tipos if conteos[tipo]]
        total = sum(conteos.values())
    else:
        total = base.count()
        avisos = []
        for fila in base.order_by('fecha_limite', 'pk').values('pk', 'fecha_limite', 'estado')[:5]:
            aviso = aviso_plazo(fila['fecha_limite'], fila['estado'], configuracion=configuracion, hoy=hoy)
            aviso['url'] = reverse('actividades:solicitud_detalle', args=[fila['pk']])
            avisos.append(aviso)
    if actor.rol == Rol.DELEGADO:
        # Alerta de reclamos del trimestre calendario; convive con los avisos de plazo.
        reclamos = alertas_reclamos(actor, hoy=hoy)
        avisos.extend(reclamos)
        total += len(reclamos)
    return {'total': total, 'avisos': avisos, 'configuracion': configuracion, 'globales': globales}
