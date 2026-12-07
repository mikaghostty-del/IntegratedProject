"""Request pages; existing activity/evidence routes retain their contracts."""
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST

from cuentas.validadores import Rol
from . import gestion_solicitudes as gestion
from .alertas import cierre_fuera_de_plazo
from .cupos import resumen_cupo_diario
from .models import Solicitud
from .formularios_solicitudes import (
    FormularioCompromisoPropio, FormularioSolicitud, FormularioEstado, FormularioReasignacion,
    FormularioFoto, FormularioReprogramacion, FormularioRevision,
)
from .permisos import exigir_roles
from .ingreso import registrar_compromiso


def contexto_detalle(request: HttpRequest, solicitud: Solicitud) -> dict[str, object]:
    """Build the detail context after the request has passed its visibility checks."""
    inicial = {"revision": solicitud.revision, "estado": solicitud.estado,
               "funcionario": solicitud.funcionario_id, "item": solicitud.item_id}
    editable = solicitud.estado not in ("por_verificar", "realizado")
    puntuable = revision_historica = False
    if solicitud.actividad_id:
        from .models import Actividad
        from .selectores_revision import revision_historica_pendiente

        actividad = Actividad.objects.filter(pk=solicitud.actividad_id)
        puntuable = Actividad.puntuables(actividad).exists()
        if solicitud.actividad.puntuar is True and not puntuable:
            revision_historica = actividad.filter(revision_historica_pendiente()).exists()
    return {"solicitud": solicitud, "puntuable": puntuable, "revision_historica": revision_historica,
            "cierre_fuera_de_plazo": cierre_fuera_de_plazo(solicitud),
            "movimientos": solicitud.movimientos.select_related("actor"),
            "editable": editable, "es_delegado": request.user.rol == Rol.DELEGADO,
            "form_foto": FormularioFoto(solicitud=solicitud, initial=inicial),
            "form_revision": FormularioRevision(initial=inicial),
            "form_estado": FormularioEstado(initial=inicial),
            "form_reprogramar": FormularioReprogramacion(initial=inicial)
            if (request.user.rol == Rol.DELEGADO and request.user.is_active
                and request.user.delegacion_id is not None and gestion.admite_reprogramacion(solicitud)) else None,
            "form_reasignar": FormularioReasignacion(usuario=request.user, initial=inicial)
            if request.user.rol == Rol.DELEGADO else None}


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def nueva(request):
    if request.user.rol == Rol.FUNCIONARIO:
        if request.method == "GET":
            return redirect("actividades:registrar")
        from .views import registrar
        return registrar(request)
    return _alta_compromiso(request, separado=False)


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def compromiso_nuevo(request: HttpRequest) -> HttpResponse:
    """Abre el alta de Solicitud sin despachar por la fecha de actividad."""
    return _alta_compromiso(request, separado=True)


def _alta_compromiso(request: HttpRequest, *, separado: bool) -> HttpResponse:
    """Usa el formulario delegado intacto y permite foto solo en el alta propia."""
    propio = request.user.rol == Rol.FUNCIONARIO
    datos = request.POST if request.method == "POST" else None
    if propio:
        form = FormularioCompromisoPropio(datos, request.FILES, usuario=request.user)
    else:
        form = FormularioSolicitud(datos, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            destino = form.save(commit=False)
            if propio:
                solicitud = registrar_compromiso(request.user, destino, form.cleaned_data.get("foto"))
            else:
                solicitud = gestion.registrar(request.user, destino)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(request, "Solicitud ingresada. Todavía no suma a las metas.")
            return redirect("actividades:solicitud_detalle", pk=solicitud.pk)
    return render(request, "actividades/solicitud_form.html",
                  {"form": form, "compromiso_separado": separado, "compromiso_propio": propio,
                   # T2/S5: la pantalla guiada del compromiso comparte la píldora
                   # de cupo real con el ingreso de actividad.
                   "cupo": resumen_cupo_diario(request.user.pk) if separado else None})


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(["GET"])
def detalle(request, pk):
    solicitud = get_object_or_404(gestion.visibles(request.user), pk=pk)
    return render(request, "actividades/solicitud_detalle.html", contexto_detalle(request, solicitud))


def ejecutar(request, pk, formulario, operacion):
    solicitud = get_object_or_404(gestion.visibles(request.user), pk=pk)
    if not formulario.is_valid():
        if isinstance(formulario, (FormularioRevision, FormularioFoto)):
            contexto = contexto_detalle(request, solicitud)
            contexto["form_revision" if isinstance(formulario, FormularioRevision) else "form_foto"] = formulario
            return render(request, "actividades/solicitud_detalle.html", contexto, status=400)
        return HttpResponseBadRequest(formulario.errors.as_text())
    try:
        operacion(**formulario.cleaned_data)
    except (ValidationError, IntegrityError, OperationalError) as error:
        if isinstance(error, OperationalError) and not any(
                marca in str(error).lower() for marca in ("locked", "deadlock", "serialization")):
            raise
        solicitud = get_object_or_404(gestion.visibles(request.user), pk=pk)
        contexto = contexto_detalle(request, solicitud)
        contexto["error"] = " ".join(error.messages) if isinstance(error, ValidationError) else gestion.CONFLICTO
        if isinstance(formulario, FormularioFoto):
            contexto["form_foto"] = formulario
        return render(request, "actividades/solicitud_detalle.html", contexto, status=409)
    return redirect("actividades:solicitud_detalle", pk=pk)


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def foto(request, pk):
    usuario = gestion.identidad(request.user)
    solicitud = get_object_or_404(gestion.visibles(usuario), pk=pk)
    if request.method == "GET":
        if not solicitud.foto:
            raise Http404
        respuesta = FileResponse(solicitud.foto.open("rb"))
        respuesta["Cache-Control"] = "private, no-store"
        return respuesta
    if usuario.rol != Rol.FUNCIONARIO:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    return ejecutar(request, pk, FormularioFoto(request.POST, request.FILES, solicitud=solicitud),
                    lambda **datos: gestion.enviar_foto(request.user, pk, **datos))


@exigir_roles(Rol.DELEGADO)
@require_POST
def revisar(request, pk):
    return ejecutar(request, pk, FormularioRevision(request.POST),
                    lambda **datos: gestion.revisar(request.user, pk, **datos))


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_POST
def estado(request, pk):
    return ejecutar(request, pk, FormularioEstado(request.POST),
                    lambda **datos: gestion.cambiar_estado(request.user, pk, **datos))


@exigir_roles(Rol.DELEGADO)
@require_POST
def reprogramar(request: HttpRequest, pk: int) -> HttpResponse:
    """Procesa el cambio de plazo desde la ficha protegida."""
    formulario = FormularioReprogramacion(request.POST)
    if not formulario.is_valid():
        solicitud = get_object_or_404(gestion.visibles(request.user), pk=pk)
        contexto = contexto_detalle(request, solicitud)
        if contexto["form_reprogramar"] is not None:
            contexto["form_reprogramar"] = formulario
        else:
            contexto["error"] = "No se puede reprogramar este compromiso."
        return render(request, "actividades/solicitud_detalle.html", contexto, status=400)
    return ejecutar(request, pk, formulario,
                    lambda **datos: gestion.reprogramar(request.user, pk, **datos))


@exigir_roles(Rol.DELEGADO)
@require_POST
def reasignar(request, pk):
    return ejecutar(request, pk, FormularioReasignacion(request.POST, usuario=request.user),
                    lambda **datos: gestion.reasignar(request.user, pk, **datos))
