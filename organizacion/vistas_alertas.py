from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from cuentas.models import Usuario
from cuentas.permisos import es_administrador
from cuentas.servicios import _identidad_serializada
from .formularios_alertas import ReglaAlertaForm
from .models import ReglaAlerta


def administrador(view):
    @login_required
    @wraps(view)
    def autorizada(request, *args, **kwargs):
        vigente = Usuario.objects.filter(pk=request.user.pk).first()
        if not vigente or not es_administrador(vigente):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return autorizada


@administrador
@require_GET
def lista(request):
    q = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', '')
    reglas = ReglaAlerta.objects.select_related('actualizado_por').order_by('nombre', 'pk')
    if q:
        reglas = reglas.filter(nombre__icontains=q)
    if estado in ('activo', 'inactivo'):
        reglas = reglas.filter(activa=estado == 'activo')
    return render(request, 'organizacion/regla_alerta_list.html',
                  {'reglas': reglas, 'q': q, 'estado': estado})


@administrador
@require_http_methods(['GET', 'POST'])
def formulario(request, pk=None):
    if request.method == 'GET':
        regla = get_object_or_404(ReglaAlerta, pk=pk) if pk else None
        return render(request, 'organizacion/regla_alerta_form.html',
                      {'form': ReglaAlertaForm(instance=regla), 'regla': regla})
    with _identidad_serializada(request.user) as actor:
        if not es_administrador(actor):
            raise PermissionDenied
        regla = get_object_or_404(ReglaAlerta.objects.select_for_update(), pk=pk) if pk else None
        form = ReglaAlertaForm(request.POST, instance=regla)
        if form.is_valid():
            regla = form.save(commit=False)
            regla.actualizado_por = actor
            regla.save()
            return redirect('organizacion:regla_alerta_list')
        return render(request, 'organizacion/regla_alerta_form.html', {'form': form, 'regla': regla})


@administrador
@require_POST
def estado(request, pk, activa):
    with _identidad_serializada(request.user) as actor:
        if not es_administrador(actor):
            raise PermissionDenied
        if set(request.POST) - {'csrfmiddlewaretoken'} or request.FILES:
            return HttpResponseBadRequest('No se permiten campos adicionales.')
        regla = get_object_or_404(ReglaAlerta.objects.select_for_update(), pk=pk)
        regla.activa = activa
        regla.actualizado_por = actor
        regla.save()
    return redirect('organizacion:regla_alerta_list')
