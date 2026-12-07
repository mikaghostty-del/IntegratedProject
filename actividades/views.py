"""Vistas de Actividades."""

from django.conf import settings
from django.contrib import messages
from django.core.paginator import Paginator
from django.core.exceptions import PermissionDenied, ValidationError
import sqlite3

from django.db import IntegrityError, OperationalError, connection
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseBadRequest
from django.core.files.storage import default_storage
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from cuentas.validadores import Rol

from .cupos import resumen_cupo_diario
from .formularios import FormularioCorregir
from .formularios_ingreso import FormularioActividadRealizada, FormularioIngreso
from .ingreso import registrar_actividad, registrar_compromiso
from .filtros_historial import FiltrosHistorialValidaciones
from .models import (
    EVIDENCIA_COMPLEMENTARIA_SIN_DUENO, Actividad, Evidencia,
    EvidenciaComplementaria, Validacion)
from .permisos import exigir_roles


def _evidencia_complementaria_habilitada(actividad):
    """S4/T5: solo con el flujo nuevo y una constancia de cierre auténtica.

    ``es_constancia_de_cierre`` comprueba el vínculo real con un cierre
    registrado —la asignación cerrada o el cierre por cobertura—: una actividad
    común o una histórica marcada como beneficio no habilita el adjunto. El
    interruptor deja la ruta inerte en las instalaciones que todavía no activan
    el flujo por delegación.
    """
    return (bool(getattr(settings, 'BENEFICIOS_FLUJO_DELEGACION', False))
            and actividad.es_constancia_de_cierre())


def _contexto_evidencia_complementaria(actividad):
    """Contexto para la pantalla del dueño y para la revisión del Delegado."""
    habilitada = _evidencia_complementaria_habilitada(actividad)
    return {
        'evidencia_complementaria_habilitada': habilitada,
        'evidencias_complementarias': (
            actividad.evidencias_complementarias.select_related('subida_por')
            if habilitada else ()),
    }


def _vinculo_presentable(actividad):
    """Nombres del vínculo guardado para re-mostrar la elección en pantalla (T2)."""
    return {"nombre_organizacion": actividad.organizacion_nombre or "",
            "nombre_contacto": (actividad.contacto_persona.nombre
                                if actividad.contacto_persona_id else "")}


def _actividad_con_evidencia_complementaria(request, pk):
    """La constancia habilitada que este usuario puede consultar; si no, 404."""
    actividad = get_object_or_404(
        Actividad.objects.select_related('funcionario', 'evidencia'), pk=pk)
    if not _evidencia_complementaria_habilitada(actividad):
        raise Http404
    if request.user.rol == Rol.FUNCIONARIO:
        permitido = actividad.funcionario_id == request.user.pk
    else:
        permitido = (actividad.funcionario.delegacion_id
                     == request.user.delegacion_id)
    if not permitido:
        raise Http404
    return actividad


@exigir_roles(Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def asignar(request):
    from .formularios import FormularioAsignacion
    from .servicios import asignar_actividad

    form = FormularioAsignacion(
        request.POST if request.method == "POST" else None, delegado=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            actividad = asignar_actividad(request.user, form.save(commit=False))
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            messages.success(request, f"Actividad {actividad.codigo} asignada.")
            return redirect("actividades:asignar")
    return render(request, "actividades/asignar.html", {"form": form})


@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["GET", "POST"])
def entregar(request, pk):
    from cuentas.models import ausencia_activa
    ausencia = ausencia_activa(request.user)
    if ausencia:
        dias_faltan = ausencia.dias_restantes
        texto_tiempo = f"en {dias_faltan + 1} día(s)" if dias_faltan >= 0 else "mañana"
        return render(request, "actividades/actividad_bloqueada_ausencia.html", {
            "ausencia": ausencia,
            "texto_tiempo": texto_tiempo,
        })

    from .formularios import FormularioEntrega
    from .servicios import entregar_evidencia

    actividad = get_object_or_404(
        Actividad, pk=pk, funcionario=request.user,
        evidencia__isnull=True)
    form = FormularioEntrega(
        request.POST if request.method == "POST" else None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            entregar_evidencia(request.user, actividad, form.cleaned_data["foto"],
                organizacion_id=form.cleaned_data['organizacion_id'],
                contacto_persona_id=form.cleaned_data['contacto_persona_id'])
        except (IntegrityError, OperationalError) as error:
            if isinstance(error, OperationalError) and not any(
                    marca in str(error).lower()
                    for marca in ("locked", "deadlock", "serialization")):
                raise
            form.add_error(None, "La entrega cambió. Recargue antes de reintentar.")
            return render(request, "actividades/entregar.html", {
                "form": form, "actividad": actividad, **_vinculo_presentable(actividad)}, status=409)
        except ValidationError as error:
            entradas = (error.message_dict.items() if hasattr(error, "error_dict")
                        else ((None, error.messages),))
            for campo, mensajes in entradas:
                form.add_error(campo if campo in form.fields else None, mensajes)
            if Evidencia.objects.filter(actividad=actividad).exists():
                return render(request, "actividades/entregar.html", {
                    "form": form, "actividad": actividad, **_vinculo_presentable(actividad)}, status=409)
        else:
            messages.success(request, "Evidencia enviada para revisión.")
            return redirect("actividades:mis_actividades")
    return render(request, "actividades/entregar.html", {
        "form": form, "actividad": actividad, **_vinculo_presentable(actividad)})


def _pagina(request, consulta, parametro="pagina", por_pagina=20):
    """Página pedida en la URL; un número inválido muestra la primera o la última."""
    return Paginator(consulta, por_pagina).get_page(request.GET.get(parametro))


def _denegar_sesion_invalida(vista):
    from functools import wraps
    from django.contrib.auth import SESSION_KEY
    from django.http import HttpResponseForbidden
    from cuentas.views import limpiar_sesion_invalida

    @wraps(vista)
    def protegida(request, *args, **kwargs):
        if not request.user.is_authenticated and SESSION_KEY in request.session:
            return limpiar_sesion_invalida(lambda req: HttpResponseForbidden('La sesión no está activa.'))(request)
        return vista(request, *args, **kwargs)
    return protegida


@_denegar_sesion_invalida
@exigir_roles(Rol.DELEGADO)
@require_http_methods(['GET', 'POST'])
def solicitar_correccion(request, pk):
    from .servicios import solicitar_correccion as solicitar
    actividad = get_object_or_404(Actividad.objects.select_related('funcionario', 'evidencia'),
        pk=pk, funcionario__delegacion_id=request.user.delegacion_id)
    contexto = {'actividad': actividad}
    if request.method == 'POST':
        motivo = request.POST.get('motivo', '').strip()
        try:
            revision = int(request.POST.get('revision', ''))
        except ValueError:
            return HttpResponseBadRequest('Revisión inválida.')
        if not motivo or revision < 1:
            return HttpResponseBadRequest('El motivo y la revisión son obligatorios.')
        try:
            solicitar(request.user, pk, revision=revision, motivo=motivo)
        except OperationalError as error:
            codigo = getattr(error.__cause__, 'sqlite_errorcode', None)
            if connection.vendor != 'sqlite' or codigo is None or (codigo & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            contexto['error'] = 'La actividad cambió. Recargue antes de reintentar.'
            return render(request, 'actividades/solicitar_correccion.html', contexto, status=409)
        except ValidationError as error:
            contexto['error'] = ' '.join(error.messages)
            return render(request, 'actividades/solicitar_correccion.html', contexto, status=409)
        messages.success(request, 'Corrección solicitada. El puntaje queda suspendido.')
        return redirect('actividades:historial_actividad', pk=pk)
    return render(request, 'actividades/solicitar_correccion.html', contexto)


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(['GET'])
def foto_correccion(request, pk):
    from .models import CorreccionActividad
    correccion = get_object_or_404(CorreccionActividad.objects.select_related('actividad__funcionario'), pk=pk)
    actividad = correccion.actividad
    if ((request.user.rol == Rol.FUNCIONARIO and actividad.funcionario_id != request.user.pk) or
            (request.user.rol == Rol.DELEGADO and actividad.funcionario.delegacion_id != request.user.delegacion_id)):
        raise Http404
    return FileResponse(default_storage.open(correccion.foto_original, 'rb'))


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(['GET'])
def foto_version_correccion(request, pk):
    from .models import VersionCorreccion
    version = get_object_or_404(VersionCorreccion.objects.select_related('correccion__actividad__funcionario'), pk=pk)
    actividad = version.correccion.actividad
    if ((request.user.rol == Rol.FUNCIONARIO and actividad.funcionario_id != request.user.pk) or
            (request.user.rol == Rol.DELEGADO and actividad.funcionario.delegacion_id != request.user.delegacion_id)):
        raise Http404
    return FileResponse(default_storage.open(version.foto, 'rb'))


@_denegar_sesion_invalida
@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(['GET', 'POST'])
def reenviar_correccion(request, pk):
    from .formularios import FormularioCorreccionSolicitada
    from .servicios import reenviar_correccion as reenviar
    actividad = get_object_or_404(Actividad.objects.select_related('evidencia'), pk=pk, funcionario=request.user)
    if request.method == 'POST' and any(k in request.POST or k in request.FILES for k in ('fecha', 'item', 'funcionario', 'codigo')):
        return HttpResponseBadRequest('No se pueden modificar fecha, ítem, responsable ni código.')
    form = FormularioCorreccionSolicitada(request.POST if request.method == 'POST' else None,
        request.FILES or None, instance=actividad, initial={'revision': actividad.revision_puntaje})
    contexto = {'form': form, 'actividad': actividad, **_vinculo_presentable(actividad)}
    if request.method == 'POST':
        from indicadores.models import Periodo
        if not Periodo.objects.filter(abierto=True, fecha_inicio__lte=actividad.fecha, fecha_fin__gte=actividad.fecha).exists():
            form.add_error(None, 'El período de esta actividad está cerrado.')
            return render(request, 'actividades/reenviar_correccion.html', contexto, status=409)
        if not form.is_valid():
            return render(request, 'actividades/reenviar_correccion.html', contexto, status=400)
        try:
            reenviar(request.user, pk, revision=form.cleaned_data['revision'], datos=form.cleaned_data,
                     foto=form.cleaned_data.get('foto'))
        except ValidationError as error:
            entradas = (error.message_dict.items() if hasattr(error, "error_dict")
                        else ((None, error.messages),))
            for campo, mensajes in entradas:
                form.add_error(campo if campo in form.fields else None, mensajes)
            return render(request, 'actividades/reenviar_correccion.html', contexto, status=409)
        except OperationalError as error:
            codigo = getattr(error.__cause__, 'sqlite_errorcode', None)
            if connection.vendor != 'sqlite' or codigo is None or (codigo & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            form.add_error(None, 'La corrección cambió. Recargue antes de reintentar.')
            return render(request, 'actividades/reenviar_correccion.html', contexto, status=409)
        messages.success(request, 'Corrección enviada para nueva revisión.')
        return redirect('actividades:mis_actividades')
    return render(request, 'actividades/reenviar_correccion.html', contexto)


# ---------------------------------------------------------------- Funcionario

@exigir_roles(Rol.FUNCIONARIO)
def mis_actividades(request):
    flujo = bool(getattr(settings, 'BENEFICIOS_FLUJO_DELEGACION', False))
    actividades = (
        Actividad.objects.filter(funcionario=request.user)
        # T2b: la ficha completa de cada fila muestra el vínculo comunal sin
        # consultar la base de datos por cada renglón.
        .select_related("item", "evidencia", "contacto_persona", "organizacion")
        .prefetch_related('correcciones')
        .order_by("-fecha", "-pk")
    )
    if flujo:
        # La constancia de un cierre real habilita su adjunto privado (T5). El
        # enlace usa la misma condición que la revisión y el puntaje, y queda
        # inerte mientras el flujo por delegación siga apagado.
        actividades = Actividad.con_vinculo_cierre(actividades)
    codigo = request.GET.get("codigo", "").strip().upper()
    if codigo:
        actividades = actividades.filter(codigo__icontains=codigo)
    pagina = _pagina(request, actividades)
    constancias = (
        {actividad.pk for actividad in pagina
         if actividad._cierre_vinculado} if flujo else set())
    return render(
        request, "actividades/mis_actividades.html",
        {"actividades": pagina, "pagina": pagina, "codigo": codigo,
         "constancias": constancias})


@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["GET", "POST"])
@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["GET", "POST"])
def registrar(request: HttpRequest) -> HttpResponse:
    """Mantiene el despacho histórico según la fecha ISO del POST."""
    return _registrar_ingreso(request, FormularioIngreso)


@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["GET", "POST"])
def actividad_realizada(request: HttpRequest) -> HttpResponse:
    """Registra solo actividades realizadas, con publicación opcional."""
    return _registrar_ingreso(request, FormularioActividadRealizada)


def _registrar_ingreso(request: HttpRequest, formulario: type[FormularioIngreso]) -> HttpResponse:
    """Comparte el registro, el cupo y las redirecciones de actividad."""
    from cuentas.models import ausencia_activa
    # Ausencias justificadas bloquean el ingreso de actividades (T7/S9);
    # la regla cubre las dos entradas separadas del Tubo.
    ausencia = ausencia_activa(request.user)
    if ausencia:
        dias_faltan = ausencia.dias_restantes
        texto_tiempo = f"en {dias_faltan + 1} día(s)" if dias_faltan >= 0 else "mañana"
        return render(request, "actividades/actividad_bloqueada_ausencia.html", {
            "ausencia": ausencia,
            "texto_tiempo": texto_tiempo,
        })
    datos = request.POST.copy() if request.method == "POST" else None
    datos = request.POST.copy() if request.method == "POST" else None
    if formulario.solo_realizada and datos is not None and "accion_guardado" in datos:
        # T2b: la entrada separada ya no publica en El Tubo. Un POST que
        # todavía trae el botón retirado se guarda sin el comportamiento
        # antiguo: sin publicación y de vuelta en Mis actividades.
        del datos["accion_guardado"]
    if not formulario.solo_realizada and datos is not None and "fecha" not in datos and "fecha_limite" in datos:
        # Compatibilidad del POST antiguo sin redirección que pierda el cuerpo.
        datos["fecha"] = datos["fecha_limite"]
    form = formulario(datos, request.FILES or None, funcionario=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            # Los destinos no tienen campos many-to-many que guardar después.
            destino = form.destino.save(commit=False)
            foto = form.cleaned_data.get("foto")
            if form.es_futura:
                solicitud = registrar_compromiso(request.user, destino, foto)
            else:
                actividad = registrar_actividad(destino, foto)
        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))
        else:
            if form.es_futura:
                messages.success(request, "Solicitud ingresada en el Tubo. Todavía no suma a las metas.")
                return redirect("actividades:solicitud_detalle", pk=solicitud.pk)
            messages.success(request, f"Actividad {actividad.codigo} registrada.")
            if not formulario.solo_realizada and request.POST.get("accion_guardado") == "tubo":
                # T7/S8: guardó con el botón del Tubo; que la encuentre directo en
                # la pestaña publicada del Tubo. El resto conserva su destino.
                return redirect(f"{reverse('agenda:tubo')}?seccion=realizadas")
            return redirect("actividades:mis_actividades")
    return render(request, "actividades/actividad_form.html",
                  {"form": form, "cupo": resumen_cupo_diario(request.user.pk)})


@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["POST"])
def retirar_tubo(request, pk):
    from .retiro_tubo import retirar_del_tubo

    retirar_del_tubo(request.user, pk)
    messages.success(request, "Actividad retirada del listado del Tubo.")
    return redirect("agenda:tubo")


@exigir_roles(Rol.FUNCIONARIO)
@require_http_methods(["GET", "POST"])
def corregir(request, pk):
    # Solo existe para su dueño y solo si fue rechazada; en otro caso, 404.
    evidencia = get_object_or_404(
        Evidencia.objects.select_related("actividad"),
        pk=pk,
        actividad__funcionario=request.user,
        estado=Evidencia.Estado.RECHAZADA,
    )
    if evidencia.actividad.correccion_activa:
        return render(request, 'actividades/corregir_evidencia.html',
                      {'form': FormularioCorregir(), 'evidencia': evidencia, 'error': 'Use la corrección solicitada.'}, status=409)
    if request.method == "POST":
        form = FormularioCorregir(request.POST, request.FILES)
        if form.is_valid():
            try:
                evidencia.corregir(request.user, form.cleaned_data["foto"])
            except OperationalError as error:
                codigo = getattr(error.__cause__, 'sqlite_errorcode', None)
                if connection.vendor != 'sqlite' or codigo is None or (codigo & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                form.add_error(None, 'La evidencia cambió. Recargue antes de reintentar.')
                return render(request, 'actividades/corregir_evidencia.html', {'form': form, 'evidencia': evidencia}, status=409)
            except ValidationError as error:
                evidencia.refresh_from_db()
                form.add_error(None, " ".join(error.messages))
                return render(
                    request, "actividades/corregir_evidencia.html",
                    {"form": form, "evidencia": evidencia}, status=409)
            messages.success(request, "Evidencia reenviada para revisión.")
            return redirect("actividades:mis_actividades")
    else:
        form = FormularioCorregir()
    return render(
        request, "actividades/corregir_evidencia.html",
        {"form": form, "evidencia": evidencia})



# --------------------------------------- Evidencia complementaria del cierre

@_denegar_sesion_invalida
@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(['GET', 'POST'])
def evidencia_complementaria(request, pk):
    """Adjunto privado y opcional de la constancia de un cierre (T5, S4).

    El dueño Funcionario lo sube; el Delegado de su delegación lo consulta en la
    revisión normal. No reemplaza la evidencia principal: no la crea, no la
    aprueba ni cambia el puntaje, así que el contrato de las actividades comunes
    queda intacto. Un POST de quien no es el dueño no escribe nada.
    """
    from .forms import FormularioEvidenciaComplementaria

    actividad = _actividad_con_evidencia_complementaria(request, pk)
    dueno = (request.user.rol == Rol.FUNCIONARIO
             and request.user.pk == actividad.funcionario_id)
    if request.method == 'POST' and not dueno:
        raise PermissionDenied(EVIDENCIA_COMPLEMENTARIA_SIN_DUENO)
    contexto = {'actividad': actividad, 'es_dueno': dueno,
                'form': FormularioEvidenciaComplementaria()}
    contexto.update(_contexto_evidencia_complementaria(actividad))
    if request.method == 'POST':
        form = FormularioEvidenciaComplementaria(request.POST, request.FILES)
        contexto['form'] = form
        if form.is_valid():
            try:
                EvidenciaComplementaria.registrar(
                    request.user, actividad, form.cleaned_data['archivo'],
                    form.cleaned_data['descripcion'])
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                messages.success(request, 'Adjunto agregado a la constancia del cierre.')
                return redirect(
                    'actividades:evidencia_complementaria', pk=actividad.pk)
    return render(
        request, 'actividades/evidencia_complementaria.html', contexto)


@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
@require_http_methods(['GET'])
def archivo_evidencia_complementaria(request, pk):
    """Entrega el adjunto solo a su dueño o al Delegado de la misma delegación."""
    extra = get_object_or_404(
        EvidenciaComplementaria.objects.select_related('actividad__funcionario'),
        pk=pk)
    if not _evidencia_complementaria_habilitada(extra.actividad):
        raise Http404
    if not extra.puede_ver(request.user):
        raise Http404
    return FileResponse(extra.archivo.open('rb'))


# ------------------------------------------------------------------- Delegado

def _evidencias_de_mi_delegacion(request):
    """Evidencias de los funcionarios de la delegación del usuario actual."""
    return Evidencia.objects.filter(
        actividad__funcionario__delegacion_id=request.user.delegacion_id
    ).select_related("actividad__funcionario", "actividad__item")


def _embudo_revision(request, consulta, estado, estados):
    """Filtro en embudo de la revisión: estado → cargo → texto libre.

    Cada nivel cuenta sobre el resultado del nivel anterior. Un valor ajeno al
    alcance se ignora. El texto busca por nombre del funcionario, código,
    título (descripción), ítem o número de actividad (con o sin «#»).
    """
    from django.db.models import Count, Q
    from urllib.parse import urlencode

    def enlace(**cambios):
        datos = {k: request.GET.get(k, '') for k in ('estado', 'cargo', 'q')}
        datos.update(cambios)
        return '?' + urlencode({k: v for k, v in datos.items() if v})

    niveles_estado = [{'valor': v, 'nombre': n, 'activo': v == estado,
                       'url': enlace(estado=v, cargo='')} for v, n in estados]

    filas = (consulta.order_by().values('funcionario__cargo_id', 'funcionario__cargo__nombre')
             .annotate(cantidad=Count('pk', distinct=True)))
    cargos = sorted(({'pk': str(f['funcionario__cargo_id']), 'nombre': f['funcionario__cargo__nombre'],
                      'cantidad': f['cantidad']} for f in filas if f['funcionario__cargo_id'] is not None),
                    key=lambda c: (c['nombre'], c['pk']))
    cargo = request.GET.get('cargo', '')
    if cargo not in {c['pk'] for c in cargos}:
        cargo = ''
    for c in cargos:
        c['activo'] = c['pk'] == cargo
        c['url'] = enlace(cargo=c['pk'])
    if cargo:
        consulta = consulta.filter(funcionario__cargo_id=int(cargo))

    texto = request.GET.get('q', '').strip()[:100]
    for palabra in texto.split():
        condicion = (Q(funcionario__first_name__icontains=palabra) | Q(funcionario__last_name__icontains=palabra)
                     | Q(codigo__icontains=palabra) | Q(descripcion__icontains=palabra)
                     | Q(item__nombre__icontains=palabra))
        numero = palabra.lstrip('#')
        if numero.isascii() and numero.isdecimal() and len(numero) <= 18:
            condicion |= Q(pk=int(numero))
        consulta = consulta.filter(condicion)

    return {'consulta': consulta, 'niveles_estado': niveles_estado, 'cargos_filtro': cargos,
            'cargo_filtro': cargo, 'texto_filtro': texto,
            'limpiar_url': enlace(cargo='', q=''),
            'consulta_extra': urlencode({k: v for k, v in (('cargo', cargo), ('q', texto)) if v}),
            'hay_filtros': bool(cargo or texto),
            'filtros_activos': sum(1 for v in (estado, cargo, texto) if v)}


@exigir_roles(Rol.DELEGADO)
def cola_validacion(request):
    from indicadores.models import Periodo
    from .forms import RevisionPuntaje
    from .selectores_revision import ESTADOS_REVISION, bandeja_revision, decision_puntaje_pendiente

    estado = request.GET.get('estado', '')
    if estado not in dict(ESTADOS_REVISION):
        estado = ''
    embudo = _embudo_revision(request, bandeja_revision(request.user, estado), estado, ESTADOS_REVISION)
    pagina = _pagina(request, embudo.pop('consulta'))
    seleccion = request.GET.get('actividad')
    actividad = None
    form = None
    correccion = None
    abierto = False
    complementaria = {}
    if seleccion is not None:
        if not seleccion.isascii() or not seleccion.isdecimal() or len(seleccion) > 18:
            raise Http404
        actividad = get_object_or_404(
            Actividad.objects.select_related(
                "funcionario", "item", "evidencia", "contacto_persona",
                "organizacion", "asignada_por").annotate(
                puntaje_pendiente=decision_puntaje_pendiente()),
            pk=int(seleccion), funcionario__delegacion_id=request.user.delegacion_id)
        correccion = actividad.correccion_activa
        abierto = Periodo.objects.filter(abierto=True, fecha_inicio__lte=actividad.fecha, fecha_fin__gte=actividad.fecha).exists()
        complementaria = _contexto_evidencia_complementaria(actividad)
        if (abierto and actividad.puntaje_pendiente
                and not (correccion and correccion.estado in ('solicitada', 'enviada'))):
            form = RevisionPuntaje(initial={'revision': actividad.revision_puntaje})
    return render(request, "actividades/cola_validacion.html", {
        **embudo,
        "pagina": pagina, "estado": estado, "estados_revision": ESTADOS_REVISION,
        "actividad": actividad, "correccion": correccion, "abierto": abierto, "form": form,
        "registros_historial": actividad.cambios.select_related('usuario') if actividad else (),
        **complementaria,
    })


@exigir_roles(Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def revisar_puntaje(request, pk):
    from .forms import RevisionPuntaje

    actividad = get_object_or_404(Actividad.objects.select_related('funcionario', 'evidencia'),
        pk=pk, funcionario__delegacion_id=request.user.delegacion_id)
    if not hasattr(actividad, 'evidencia') or actividad.evidencia.estado != Evidencia.Estado.APROBADA:
        if request.method == 'POST' and actividad.correccion_activa:
            from django.http import HttpResponse
            return HttpResponse('La corrección está pendiente.', status=409)
        raise Http404

    form = RevisionPuntaje(request.POST or None, initial={'revision': actividad.revision_puntaje})
    contexto = {'actividad': actividad, 'modo': 'puntaje',
                **_contexto_evidencia_complementaria(actividad)}
    if request.method == 'POST' and form.is_valid():
        try:
            actividad.revisar_puntaje(request.user, revision=form.cleaned_data['revision'],
                puntuar=form.cleaned_data['puntuar'] == 'si', tipo=form.cleaned_data['tipo'],
                beneficiario=form.cleaned_data['beneficiario'])
        except OperationalError as error:
            causa = error.__cause__
            codigo = getattr(causa, 'sqlite_errorcode', None)
            if connection.vendor != 'sqlite' or codigo is None or (codigo & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            form.add_error(None, 'La decisión cambió. Recargue antes de reintentar.')
            return render(request, 'actividades/revision_individual.html', {'form': form, **contexto}, status=409)
        except ValidationError as error:
            form.add_error(None, error)
            return render(request, 'actividades/revision_individual.html', {'form': form, **contexto}, status=409)
        messages.success(request, 'Decisión de puntaje registrada.')
        if request.POST.get('mesa') == '1':
            return redirect(f"{reverse('actividades:cola_validacion')}?actividad={actividad.pk}")
        return redirect('actividades:cola_validacion')
    return render(request, 'actividades/revision_individual.html', {'form': form, **contexto})


@exigir_roles(Rol.DELEGADO)
@require_http_methods(["GET", "POST"])
def validar(request, pk):
    # Una evidencia de otra delegación no existe para este delegado: 404.
    evidencia = get_object_or_404(_evidencias_de_mi_delegacion(request), pk=pk)
    plantilla = "actividades/revision_individual.html"
    contexto = {"evidencia": evidencia, "error": None, "modo": "evidencia"}

    if request.method == "GET":
        return render(request, plantilla, contexto)

    accion = request.POST.get("accion")
    observacion = request.POST.get("observacion", "")
    if accion not in ("aprobar", "rechazar"):
        return HttpResponseBadRequest("Acción desconocida.")
    if accion == "rechazar" and not observacion.strip():
        contexto["error"] = "El rechazo exige un motivo."
        return render(request, plantilla, contexto)  # se corrige en pantalla (200)

    try:
        token = request.POST.get('revision')
        try:
            revision = int(token) if token else None
        except ValueError:
            return HttpResponseBadRequest('Revisión inválida.')
        if accion == "aprobar":
            evidencia.aprobar(request.user, revision=revision)
        else:
            evidencia.rechazar(request.user, observacion, revision=revision)
    except OperationalError as error:
        codigo = getattr(error.__cause__, 'sqlite_errorcode', None)
        if connection.vendor != 'sqlite' or codigo is None or (codigo & 0xff) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            raise
        contexto['error'] = 'La evidencia cambió. Recargue antes de reintentar.'
        return render(request, plantilla, contexto, status=409)
    except ValidationError as error:
        # Por ejemplo, la evidencia ya fue resuelta: conflicto (409).
        evidencia.refresh_from_db()
        contexto["error"] = " ".join(error.messages)
        return render(request, plantilla, contexto, status=409)

    messages.success(request, "Evidencia aprobada." if accion == "aprobar" else "Evidencia rechazada.")
    if request.POST.get('mesa') == '1':
        return redirect(f"{reverse('actividades:cola_validacion')}?actividad={evidencia.actividad_id}")
    return redirect("actividades:cola_validacion")


@exigir_roles(Rol.DELEGADO)
def historial_validaciones(request):
    registros = (
        Validacion.objects.filter(
            evidencia__actividad__funcionario__delegacion_id=request.user.delegacion_id)
        .select_related(
            "evidencia__actividad__funcionario",
            "evidencia__actividad__item",
            "verificador")
        .order_by("-registrada_en", "-pk")
    )
    filtros = FiltrosHistorialValidaciones(request.GET, registros=registros)
    validos = filtros.is_valid()
    registros = filtros.aplicar(registros) if validos else registros.none()
    codigo = request.GET.get("codigo", "").strip().upper()
    if codigo:
        registros = registros.filter(evidencia__actividad__codigo__icontains=codigo)
    pagina = _pagina(request, registros)
    filtros_activos = any(request.GET.get(campo, "") for campo in filtros.fields)
    return render(
        request, "actividades/historial_validaciones.html",
        {"registros": pagina, "pagina": pagina, "codigo": codigo,
         "filtros": filtros, "filtros_activos": filtros_activos},
        status=200 if validos else 400)


# ------------------------------------------------------------- Foto protegida

@exigir_roles(Rol.FUNCIONARIO, Rol.DELEGADO)
def archivo_evidencia(request, pk):
    """Entrega la foto solo a su dueño o al delegado de la misma delegación."""
    evidencia = get_object_or_404(
        Evidencia.objects.select_related("actividad__funcionario"), pk=pk)
    actividad = evidencia.actividad
    if request.user.rol == Rol.FUNCIONARIO:
        permitido = actividad.funcionario_id == request.user.pk
    else:
        permitido = actividad.funcionario.delegacion_id == request.user.delegacion_id
    if not permitido:
        raise Http404
    return FileResponse(evidencia.archivo.open("rb"))
