"""Un único flujo HTTP para delegados y funcionarios con ámbito de ruta."""
from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods
from .gestion_formularios import FormularioGestionUsuario
from .gestion_permisos import actor_vigente, objetivo_en_ambito, objetivos
from .gestion_servicios import cambiar_estado, guardar_usuario
from .views import ERRORES_ESCRITURA, error_de_escritura, limpiar_sesion_invalida


def autorizada(vista):
    @limpiar_sesion_invalida
    @login_required(login_url="cuentas:login")
    @wraps(vista)
    def resolver(request, ambito, **kwargs):
        request.actor_gestion = actor_vigente(request.user, ambito)
        return vista(request, ambito, **kwargs)
    return resolver


def contexto(ambito):
    return {"ambito": ambito, "titulo": ambito.capitalize(),
            "url_lista": reverse(f"cuentas:{ambito}_list"),
            "url_crear": reverse(f"cuentas:{ambito}_crear")}


@autorizada
@require_http_methods(["GET"])
def listado(request, ambito):
    consulta = request.GET.get("q", "").strip()[:100]
    usuarios = objetivos(request.actor_gestion, ambito).select_related("delegacion", "cargo").order_by("email", "pk")
    if consulta:
        usuarios = usuarios.filter(Q(email__icontains=consulta) | Q(first_name__icontains=consulta)
                                   | Q(last_name__icontains=consulta))
    pagina = Paginator(usuarios, 20).get_page(request.GET.get("page"))
    for usuario in pagina:
        usuario.url_editar = reverse(f"cuentas:{ambito}_editar", args=[usuario.pk])
        accion = "desactivar" if usuario.is_active else "activar"
        usuario.accion = accion
        usuario.url_estado = reverse(f"cuentas:{ambito}_{accion}", args=[usuario.pk])
    return render(request, "cuentas/gestion_usuarios_list.html",
                  dict(contexto(ambito), page_obj=pagina, q=consulta))


@autorizada
@require_http_methods(["GET", "POST"])
def formulario(request, ambito, pk=None):
    usuario = objetivo_en_ambito(request.actor_gestion, ambito, pk) if pk is not None else None
    form = FormularioGestionUsuario(data=request.POST if request.method == "POST" else None,
        instance=usuario, actor=request.actor_gestion, ambito=ambito)
    estado = 200
    if request.method == "POST" and form.is_valid():
        try:
            guardar_usuario(request.user, ambito, form.cleaned_data, pk, form.estado_original)
        except ERRORES_ESCRITURA as error:
            _, estado = error_de_escritura(error, form)
        else:
            messages.success(request, "La cuenta se actualizó correctamente." if pk else "La cuenta se creó correctamente.")
            return redirect(f"cuentas:{ambito}_list")
    return render(request, "cuentas/gestion_usuario_form.html",
        dict(contexto(ambito), form=form, operacion="Editar" if pk else "Crear"), status=estado)


@autorizada
@require_http_methods(["POST"])
def estado(request, ambito, pk, activo):
    objetivo_en_ambito(request.actor_gestion, ambito, pk)
    if set(request.POST) - {"csrfmiddlewaretoken"}:
        return HttpResponseBadRequest("Se enviaron campos no permitidos.")
    try:
        cambiar_estado(request.user, ambito, pk, activo)
    except ERRORES_ESCRITURA as error:
        mensaje, codigo = error_de_escritura(error)
        if codigo == 409:
            return render(request, "cuentas/gestion_usuario_form.html",
                          dict(contexto(ambito), error=mensaje), status=codigo)
        messages.error(request, mensaje)
    else:
        messages.success(request, "La cuenta se activó correctamente." if activo else "La cuenta se desactivó correctamente.")
    return redirect(f"cuentas:{ambito}_list")
