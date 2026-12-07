"""Vistas de lectura; toda mutación permanece en Actividades e Indicadores."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from actividades.permisos import exigir_roles
from cuentas.validadores import Rol
from organizacion.models import Delegacion

from . import selectores, resumenes
from .presentacion import render_agenda


@exigir_roles(*Rol.values)
@require_GET
def inicio(request):
    destinos = {Rol.FUNCIONARIO: 'agenda:perfil', Rol.DELEGADO: 'cuentas:inicio',
                Rol.COORDINADOR: 'agenda:delegaciones', Rol.ADMINISTRADOR: 'agenda:panel_admin'}
    return redirect(destinos[request.user.rol])


@exigir_roles(Rol.FUNCIONARIO)
@require_GET
def perfil(request):
    periodo = selectores.periodo_consulta(request.GET)
    return render_agenda(request, 'agenda/perfil.html', periodo,
                         selectores.perfil(request.user, periodo))


@exigir_roles(Rol.DELEGADO)
@require_GET
def dashboard(request):
    # El tablero detallado ahora forma parte del inicio del delegado.
    from cuentas.views import contexto_inicio_delegado
    return render(request, 'cuentas/home_delegado.html', contexto_inicio_delegado(request))


@exigir_roles(Rol.DELEGADO)
@require_GET
def funcionario_detalle(request, pk):
    persona = selectores.funcionario_delegacion(request.user, pk)
    periodo = selectores.periodo_consulta(request.GET)
    return render_agenda(request, 'agenda/funcionario_detalle.html', periodo,
                         selectores.perfil(persona, periodo))


@exigir_roles(Rol.COORDINADOR, Rol.ADMINISTRADOR)
@require_GET
def delegaciones(request):
    periodo = selectores.periodo_consulta(request.GET)
    return render_agenda(request, 'agenda/delegaciones.html', periodo,
                         resumenes.contexto(periodo, request.GET))


@exigir_roles(Rol.COORDINADOR, Rol.ADMINISTRADOR)
@require_GET
def delegacion_detalle(request, pk):
    delegacion = get_object_or_404(Delegacion, pk=pk)
    periodo = selectores.periodo_consulta(request.GET)
    return render_agenda(request, 'agenda/delegacion_detalle.html', periodo,
                         {**resumenes.contexto(periodo, request.GET, delegacion.pk),
                          'delegacion': delegacion})


@exigir_roles(Rol.ADMINISTRADOR)
@require_GET
def panel_admin(request):
    return render_agenda(request, 'agenda/panel_admin.html', selectores.periodo_consulta(request.GET), {})


@exigir_roles(*Rol.values)
@require_GET
def tubo(request):
    periodo = selectores.periodo_consulta(request.GET)
    contexto = selectores.tubo(request.user, periodo, request.GET)
    if 'actividades' in contexto:  # lista de filas (los roles globales reciben solo agregados)
        pagina = Paginator(contexto['actividades'], 20).get_page(request.GET.get('pagina'))
        contexto['actividades'] = contexto['pagina'] = pagina
    return render_agenda(request, 'agenda/el_tubo.html', periodo, contexto)


@exigir_roles(*Rol.values)
@require_POST
def retirar_compromiso(request, pk):
    """S23d: marca el compromiso como «Retirado» del listado público del Tubo.

    POST con CSRF; fuera del alcance responde 404 y un compromiso ya realizado
    se rechaza con mensaje, sin tocar el registro ni su historial."""
    from .retiro_compromiso import retirar_del_tubo

    try:
        retirar_del_tubo(request.user, pk)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
    else:
        messages.success(request, "Compromiso retirado del Tubo. Queda visible en Mis compromisos.")
    return redirect(f"{reverse('agenda:tubo')}?seccion=compromisos")
