"""Lectura de trabajo pendiente para la mesa, siempre limitada al delegado persistido."""
from django.core.exceptions import PermissionDenied
from django.db.models import Case, DateTimeField, Exists, F, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Coalesce, Greatest
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo
from .models import Actividad, CambioActividad, CorreccionActividad, Evidencia, Validacion, VersionCorreccion

from .selectores_revision import decision_puntaje_pendiente


def _actor(usuario):
    actor = Usuario.objects.filter(pk=getattr(usuario, 'pk', None), is_active=True, rol=Rol.DELEGADO).first()
    if not actor or not actor.delegacion_id:
        raise PermissionDenied
    return actor


def _consultas(actor, cargo_id=None):
    """Devuelve (qs, decisiones) de la delegación, opcionalmente acotadas a un cargo."""
    cambios = CambioActividad.objects.filter(actividad_id=OuterRef('pk'), accion=CambioActividad.Accion.EVIDENCIA_CORREGIDA).order_by('-registrado_en', '-pk')
    entrega = CambioActividad.objects.filter(actividad_id=OuterRef('pk'), accion=CambioActividad.Accion.EVIDENCIA_ENTREGADA)
    versiones = VersionCorreccion.objects.filter(correccion__actividad_id=OuterRef('pk')).order_by('-creada_en', '-pk')
    rechazos = Validacion.objects.filter(evidencia__actividad_id=OuterRef('pk'), resultado=Evidencia.Estado.RECHAZADA).order_by('-registrada_en', '-pk')
    correcciones = CorreccionActividad.objects.filter(actividad_id=OuterRef('pk'), estado__in=CorreccionActividad.ESTADOS_ACTIVOS).order_by('-solicitada_en', '-pk')
    abiertos = Periodo.objects.filter(abierto=True, fecha_inicio__lte=OuterRef('fecha'), fecha_fin__gte=OuterRef('fecha'))
    qs = (Actividad.objects.filter(funcionario__delegacion_id=actor.delegacion_id)
          .annotate(_tiene_correccion=Exists(correcciones), _puntaje_pendiente=decision_puntaje_pendiente())
          .filter(Q(evidencia__estado=Evidencia.Estado.PENDIENTE) | Q(_puntaje_pendiente=True) | Q(_tiene_correccion=True) | Q(asignada_por__isnull=False, evidencia__isnull=True))
          .select_related('funcionario', 'item', 'evidencia')
          .annotate(_abierto=Exists(abiertos), _entrega=Exists(entrega), _correccion=Subquery(correcciones.values('estado')[:1]),
                    _motivo=Subquery(correcciones.values('motivo')[:1]),
                    _cambio=Subquery(cambios.values('registrado_en')[:1]),
                    _version=Subquery(versiones.values('creada_en')[:1]),
                    _rechazo=Subquery(rechazos.values('registrada_en')[:1]))
          .annotate(_reenvio=Greatest(Coalesce('_cambio', '_version'), Coalesce('_version', '_cambio')))
          .annotate(_fecha_pendiente=Case(
              When(evidencia__estado=Evidencia.Estado.APROBADA, then=F('evidencia__validada_en')),
              When(_rechazo__isnull=False, _reenvio__gt=F('_rechazo'), then=F('_reenvio')),
              When(_rechazo__isnull=False, then=Value(None)),
              When(_reenvio__isnull=False, then=F('_reenvio')),
              When(_entrega=True, then=F('evidencia__subida_en')),
              default=Value(None), output_field=DateTimeField()))
          .order_by(F('_fecha_pendiente').asc(nulls_last=True), 'pk'))
    if cargo_id is not None:
        qs = qs.filter(funcionario__cargo_id=cargo_id)
    decisiones = qs.filter(_abierto=True).filter(
        Q(evidencia__estado=Evidencia.Estado.PENDIENTE) & (Q(_correccion__isnull=True) | ~Q(_correccion='solicitada')) |
        Q(_puntaje_pendiente=True) & (Q(_correccion__isnull=True) | ~Q(_correccion__in=['solicitada', 'enviada'])))
    return qs, decisiones


def pendientes_delegado(usuario, limite=8, cargo_id=None):
    """Devuelve (revisiones, alertas, cantidad); cada entrada contiene actividad y metadatos.

    La identidad se relee; las listas están acotadas y ordenadas en SQL. Una fecha
    desconocida se ordena después de las fechas fiables, nunca por fecha de actividad.
    Con ``cargo_id`` solo se consideran funcionarios de ese cargo.
    """
    qs, decisiones = _consultas(_actor(usuario), cargo_id)
    cantidad = decisiones.count()

    def entrada(a):
        estado = a._correccion
        evidencia = getattr(a, 'evidencia', None)
        if estado == 'solicitada':
            etapa, accion, dueno = 'solicitada', 'Ver seguimiento', a.funcionario.get_full_name()
        elif a._puntaje_pendiente and estado != 'enviada':
            etapa, accion, dueno = 'aprobada', 'Decidir puntaje', 'Delegación'
        elif evidencia and evidencia.estado == Evidencia.Estado.PENDIENTE:
            etapa, accion, dueno = ('enviada' if estado == 'enviada' else 'pendiente'), 'Revisar evidencia', 'Delegación'
        elif evidencia and evidencia.estado == Evidencia.Estado.APROBADA:
            etapa, accion, dueno = 'seguimiento', 'Ver seguimiento', a.funcionario.get_full_name()
        else:
            etapa, accion, dueno = 'sin_evidencia', 'Ver actividad', a.funcionario.get_full_name()
        if not a._abierto:
            url = reverse('actividades:historial_actividad', args=[a.pk])
        elif etapa == 'aprobada':
            url = reverse('actividades:revisar_puntaje', args=[a.pk])
        elif etapa in ('pendiente', 'enviada'):
            url = reverse('actividades:validar', args=[evidencia.pk])
        else:
            url = reverse('actividades:historial_actividad', args=[a.pk])
        return {'stage': etapa, 'id': a.pk, 'url': url,
                'detail_url': f"{reverse('actividades:cola_validacion')}?actividad={a.pk}", 'pending_since': a._fecha_pendiente,
                'trustworthy': a._fecha_pendiente is not None, 'closedperiod': not a._abierto,
                'motive': a._motivo, 'activity': a, 'owner': dueno, 'action': accion}

    alertas = qs.filter(Q(_correccion__in=CorreccionActividad.ESTADOS_ACTIVOS) | Q(_abierto=False) | Q(asignada_por__isnull=False, evidencia__isnull=True) | Q(_puntaje_pendiente=True))
    return [entrada(a) for a in decisiones[:limite]], [entrada(a) for a in alertas[:limite]], cantidad
