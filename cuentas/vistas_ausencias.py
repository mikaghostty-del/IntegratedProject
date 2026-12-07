"""Vistas para la consulta y registro de ausencias."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from indicadores.models import Periodo
from organizacion.models import Delegacion
from .formularios_ausencias import AusenciaForm
from .models import Ausencia
from .validadores import Rol


def verificar_acceso_ausencias(usuario):
    if not usuario.is_authenticated or not usuario.is_active:
        raise PermissionDenied("Debe iniciar sesión para ver las ausencias.")
    return usuario


@login_required(login_url="cuentas:login")
@require_safe
def ausencias_list(request):
    usuario = verificar_acceso_ausencias(request.user)

    # Determinar alcance según rol
    if usuario.rol == Rol.DELEGADO:
        if not usuario.delegacion_id or not usuario.delegacion.activa:
            raise PermissionDenied("Su delegación no está activa.")
        ausencias = Ausencia.objects.filter(
            funcionario__delegacion_id=usuario.delegacion_id
        )
        puede_registrar = True
        es_delegado = True
    elif usuario.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        ausencias = Ausencia.objects.all()
        puede_registrar = False
        es_delegado = False
    elif usuario.rol == Rol.FUNCIONARIO:
        ausencias = Ausencia.objects.filter(funcionario=usuario)
        puede_registrar = False
        es_delegado = False
    else:
        raise PermissionDenied("No tiene permiso para ver ausencias.")

    ausencias = ausencias.select_related(
        'funcionario', 'funcionario__delegacion', 'funcionario__cargo', 'registrado_por'
    )

    # Filtros
    q = request.GET.get('q', '').strip()
    motivo = request.GET.get('motivo', '').strip()
    delegacion_id = request.GET.get('delegacion', '').strip()

    if q:
        ausencias = ausencias.filter(
            Q(funcionario__first_name__icontains=q) |
            Q(funcionario__last_name__icontains=q) |
            Q(funcionario__email__icontains=q) |
            Q(observaciones__icontains=q)
        )
    if motivo in dict(Ausencia.Motivo.choices):
        ausencias = ausencias.filter(motivo=motivo)
    if delegacion_id.isdecimal() and usuario.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        ausencias = ausencias.filter(funcionario__delegacion_id=int(delegacion_id))

    funcionario_id = request.GET.get('funcionario', '').strip()
    periodo_id = request.GET.get('periodo', '').strip()
    for valor in (funcionario_id, periodo_id):
        if valor and (not valor.isdecimal() or len(valor) > 19 or int(valor) >= 2**63):
            raise Http404('Filtro de ausencias inválido.')
    if funcionario_id:
        ausencias = ausencias.filter(funcionario_id=int(funcionario_id))
    periodo = None
    if periodo_id:
        periodo = get_object_or_404(Periodo, pk=int(periodo_id))
        ausencias = ausencias.filter(fecha_inicio__lte=periodo.fecha_fin)
        # Para las que comenzaron antes, el último día es inicio + días - 1.
        anteriores = ausencias.filter(fecha_inicio__lt=periodo.fecha_inicio)
        ids_solapados = [
            pk for pk, inicio, dias in anteriores.values_list('pk', 'fecha_inicio', 'dias').iterator()
            if dias > (periodo.fecha_inicio - inicio).days
        ]
        ausencias = ausencias.filter(Q(fecha_inicio__gte=periodo.fecha_inicio) | Q(pk__in=ids_solapados))

    total_ausencias = ausencias.count()
    pagina = Paginator(ausencias, 20).get_page(request.GET.get('page'))

    delegaciones = (
        Delegacion.objects.filter(activa=True).order_by('nombre')
        if usuario.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR)
        else []
    )

    return render(request, 'cuentas/ausencias_list.html', {
        'page_obj': pagina,
        'q': q,
        'motivo_filtro': motivo,
        'motivos': Ausencia.Motivo.choices,
        'delegacion_id': delegacion_id,
        'funcionario_id': funcionario_id,
        'periodo': periodo,
        'delegaciones': delegaciones,
        'total_ausencias': total_ausencias,
        'puede_registrar': puede_registrar,
        'es_delegado': es_delegado,
        'rol_usuario': usuario.rol,
    })


@login_required(login_url="cuentas:login")
@require_http_methods(["GET", "POST"])
def ausencia_crear(request):
    usuario = verificar_acceso_ausencias(request.user)
    if usuario.rol != Rol.DELEGADO:
        raise PermissionDenied("Solo el Delegado puede registrar ausencias de sus funcionarios.")
    if not usuario.delegacion_id or not usuario.delegacion.activa:
        raise PermissionDenied("Su delegación no está activa.")

    if request.method == "POST":
        form = AusenciaForm(request.POST, actor=usuario)
        if form.is_valid():
            ausencia = form.save(commit=False)
            ausencia.registrado_por = usuario
            ausencia.full_clean()
            ausencia.save()
            nombre = ausencia.funcionario.get_full_name() or ausencia.funcionario.email
            messages.success(request, f"Ausencia ({ausencia.get_motivo_display()}) registrada correctamente para {nombre}.")
            return redirect("cuentas:ausencias_list")
    else:
        funcionario_pre = request.GET.get("funcionario")
        initial = {}
        if funcionario_pre and funcionario_pre.isdecimal():
            initial["funcionario"] = int(funcionario_pre)
        form = AusenciaForm(initial=initial, actor=usuario)

    return render(request, "cuentas/ausencia_form.html", {
        "form": form,
        "operacion": "Registrar",
    })


@login_required(login_url="cuentas:login")
@require_http_methods(["GET", "POST"])
def ausencia_editar(request, pk):
    usuario = verificar_acceso_ausencias(request.user)
    if usuario.rol != Rol.DELEGADO:
        raise PermissionDenied("Solo el Delegado puede editar ausencias de sus funcionarios.")
    if not usuario.delegacion_id or not usuario.delegacion.activa:
        raise PermissionDenied("Su delegación no está activa.")

    ausencia = get_object_or_404(Ausencia, pk=pk)
    if ausencia.funcionario.delegacion_id != usuario.delegacion_id:
        raise PermissionDenied("No puede editar ausencias de otra delegación.")

    if request.method == "POST":
        form = AusenciaForm(request.POST, instance=ausencia, actor=usuario)
        if form.is_valid():
            ausencia = form.save(commit=False)
            ausencia.full_clean()
            ausencia.save()
            nombre = ausencia.funcionario.get_full_name() or ausencia.funcionario.email
            messages.success(request, f"Ausencia de {nombre} actualizada correctamente.")
            return redirect("cuentas:ausencias_list")
    else:
        form = AusenciaForm(instance=ausencia, actor=usuario)

    return render(request, "cuentas/ausencia_form.html", {
        "form": form,
        "operacion": "Editar",
        "ausencia": ausencia,
    })


@login_required(login_url="cuentas:login")
@require_POST
def ausencia_eliminar(request, pk):
    usuario = verificar_acceso_ausencias(request.user)
    if usuario.rol != Rol.DELEGADO:
        raise PermissionDenied("Solo el Delegado puede eliminar registros de ausencias de su delegación.")

    ausencia = get_object_or_404(Ausencia, pk=pk)
    if ausencia.funcionario.delegacion_id != usuario.delegacion_id:
        raise PermissionDenied("No puede eliminar ausencias de otra delegación.")

    funcionario_nombre = ausencia.funcionario.get_full_name() or ausencia.funcionario.email
    ausencia.delete()
    messages.success(request, f"Se eliminó el registro de ausencia de {funcionario_nombre}.")
    return redirect("cuentas:ausencias_list")
