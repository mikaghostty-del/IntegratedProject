"""Pantallas del historial de cambios: la lista y el detalle de una actividad."""
from django.core.paginator import Paginator
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from cuentas.validadores import Rol

from .historial import CambioActividad
from .models import Actividad, Evidencia
from .permisos import exigir_roles

POR_PAGINA = 20


def _actividades_visibles(usuario):
    """Funcionario: las suyas. Delegado: las de su delegación. Nadie más (igual que las fotos)."""
    qs = Actividad.objects.select_related("funcionario", "item")
    if usuario.rol == Rol.FUNCIONARIO:
        return qs.filter(funcionario=usuario)
    return qs.filter(funcionario__delegacion_id=usuario.delegacion_id)


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_GET
def cambios(request):
    codigo = request.GET.get("codigo", "").strip().upper()[:20]
    accion = request.GET.get("accion", "")
    if accion and accion not in CambioActividad.Accion.values:
        return HttpResponseBadRequest("Filtro inválido.")
    visibles = _actividades_visibles(request.user).values("pk")
    registros = (
        CambioActividad.objects.filter(actividad__in=visibles)
        .select_related("actividad__funcionario", "actividad__item", "usuario")
    )
    if codigo:
        registros = registros.filter(actividad__codigo__icontains=codigo)
    if accion:
        registros = registros.filter(accion=accion)
    pagina = Paginator(registros, POR_PAGINA).get_page(request.GET.get("pagina"))
    return render(request, "actividades/cambios.html", {
        "pagina": pagina, "codigo": codigo, "accion": accion,
        "acciones": CambioActividad.Accion.choices, "es_delegado": request.user.rol == Rol.DELEGADO,
    })


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_GET
def historial_actividad(request, pk):
    # Una actividad fuera del alcance no existe para este usuario: 404.
    actividad = get_object_or_404(_actividades_visibles(request.user), pk=pk)
    try:
        evidencia = actividad.evidencia
    except Evidencia.DoesNotExist:
        evidencia = None
    registros = actividad.cambios.select_related("usuario")
    return render(request, "actividades/historial_actividad.html", {
        "actividad": actividad, "evidencia": evidencia, "registros": registros,
        "es_delegado": request.user.rol == Rol.DELEGADO,
    })
