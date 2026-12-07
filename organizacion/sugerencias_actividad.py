"""Consultas del catálogo para el ingreso de actividades y solicitudes."""
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F, Q
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from cuentas.validadores import Rol
from .comunitarias import actor_vigente
from .models import AsignacionDirectiva, OrganizacionComunitaria, Persona


def organizaciones_activas(delegacion_id):
    return OrganizacionComunitaria.objects.filter(delegacion_id=delegacion_id, activa=True)


def contactos_vigentes(organizacion_id):
    hoy = timezone.localdate()
    asignaciones = AsignacionDirectiva.objects.filter(organizacion_id=organizacion_id).filter(
        Q(fecha_inicio__isnull=True) | Q(fecha_inicio__lte=hoy)
    ).alias(fin=Coalesce(F("fecha_termino_efectiva"), F("fecha_termino_prevista"))).filter(
        Q(fin__isnull=True) | Q(fin__gte=hoy)
    )
    return Persona.objects.filter(pk__in=asignaciones.values("persona_id"))


def _organizaciones(request):
    actor = actor_vigente(request.user)
    if actor.rol not in (Rol.FUNCIONARIO, Rol.DELEGADO):
        raise PermissionDenied
    return organizaciones_activas(actor.delegacion_id)


def _resultados(request, consulta, *campos):
    termino = request.GET.get("q", "").strip()
    filas = []
    if 2 <= len(termino) <= 150:
        filas = list(consulta.filter(nombre__icontains=termino).order_by("nombre", "pk").values(
            "id", "nombre", *campos
        )[:20])
    return JsonResponse({"resultados": filas})


@never_cache
@login_required(login_url="cuentas:login")
@require_GET
def organizaciones(request):
    # T8, S9: la respuesta incluye el territorio canónico de cada organización
    # (el nombre de su delegación). Solo alcance local: ``_organizaciones`` ya
    # acota el catálogo a la delegación del actor, así que el territorio del
    # exterior nunca sale por esta vía. La respuesta de contactos no cambia.
    return _resultados(request, _organizaciones(request).annotate(territorio=F("delegacion__nombre")),
                       "territorio")


@never_cache
@login_required(login_url="cuentas:login")
@require_GET
def contactos(request, pk):
    organizacion = get_object_or_404(_organizaciones(request), pk=pk)
    return _resultados(request, contactos_vigentes(organizacion.pk), "telefono")
