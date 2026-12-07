from functools import wraps

from django.contrib import messages
from django.contrib.auth import HASH_SESSION_KEY, SESSION_KEY, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, OperationalError
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import translation
from django.views.decorators.http import require_http_methods

from .formularios import (
    FormularioCambiarContrasena, FormularioCrearUsuario, FormularioDeAcceso,
    FormularioEditarUsuario,
)
from .models import Usuario
from .permisos import exigir_administrador
from .servicios import (
    ConflictoUsuario, cambiar_contrasena_propia, crear_usuario, editar_usuario,
    eliminar_usuario,
)
from .validadores import Rol


class VistaDeAcceso(LoginView):
    template_name = "cuentas/login.html"
    authentication_form = FormularioDeAcceso
    next_page = reverse_lazy("cuentas:inicio")

    def form_valid(self, form):
        # Django rota la sesión anónima, pero no un reingreso de la misma cuenta.
        self.request.session.cycle_key()
        return super().form_valid(form)


class VistaDeSalida(LogoutView):
    next_page = reverse_lazy("cuentas:login")


def limpiar_sesion_invalida(vista):
    @wraps(vista)
    def resolver(request, *args, **kwargs):
        # El backend devuelve AnonymousUser para una cuenta inactiva sin vaciar
        # necesariamente su sesión. El inicio protegido elimina ese residuo.
        if not request.user.is_authenticated and SESSION_KEY in request.session:
            request.session.flush()
        return vista(request, *args, **kwargs)
    return resolver


@limpiar_sesion_invalida
@login_required(login_url="cuentas:login")
def inicio(request):
    """Mostrar el inicio del rol persistido, sin conceder permisos operativos."""
    plantillas = {
        Rol.ADMINISTRADOR: "cuentas/home_administrador.html",
        Rol.COORDINADOR: "cuentas/home_coordinador.html",
        Rol.DELEGADO: "cuentas/home_delegado.html",
        Rol.FUNCIONARIO: "cuentas/home_funcionario.html",
    }
    plantilla = plantillas.get(request.user.rol)
    if plantilla is None:
        return HttpResponseForbidden("La cuenta no tiene un rol válido.")
    resumenes = {Rol.ADMINISTRADOR: lambda u: resumen_administrador(),
                 Rol.COORDINADOR: resumen_coordinador,
                 Rol.DELEGADO: resumen_delegado,
                 Rol.FUNCIONARIO: resumen_funcionario}
    if request.user.rol == Rol.DELEGADO:
        return render(request, plantilla, contexto_inicio_delegado(request))
    contexto = resumenes[request.user.rol](request.user)
    return render(request, plantilla, contexto)


def contexto_inicio_delegado(request):
    """Inicio del delegado: resumen, tablero del equipo y filtro por cargo."""
    from indicadores.models import Periodo
    from .selectores_mesa import contexto_mesa
    contexto = resumen_delegado(request.user, request.GET)
    contexto['mesa'] = contexto_mesa(request.user)
    contexto['periodos'] = Periodo.objects.order_by('-fecha_inicio', '-pk')
    cargos = {}
    for emp in contexto['equipo']:
        cargo = emp['funcionario'].cargo
        if cargo is not None:
            cargos.setdefault(cargo.pk, {'cargo': cargo, 'cantidad': 0})['cantidad'] += 1
    cargos = sorted(cargos.values(), key=lambda c: (c['cargo'].nombre, c['cargo'].pk))
    elegido = request.GET.get('cargo', '')
    ids = {str(c['cargo'].pk) for c in cargos}
    if elegido not in ids:
        elegido = str(cargos[0]['cargo'].pk) if cargos else ''
    contexto['cargos'] = cargos
    contexto['cargo_actual'] = elegido
    contexto['equipo_cargo'] = [e for e in contexto['equipo']
                                if str(e['funcionario'].cargo_id) == elegido]
    return contexto


# Los resúmenes de cada inicio reutilizan los selectores de la agenda: así el inicio
# muestra exactamente las mismas cifras que las pantallas de detalle.
# Las importaciones van dentro de cada función para no crear ciclos entre aplicaciones.

def resumen_funcionario(usuario):
    from actividades.cupos import resumen_cupo_diario
    from agenda import selectores
    from .models import ausencia_activa
    periodo = selectores.periodo_consulta({})
    datos = selectores.perfil(usuario, periodo)
    ausencia = ausencia_activa(usuario)
    return {"periodo": periodo, "total": datos["total"], "filas": datos["filas"],
            "conteos": datos["conteos"], "cupo_diario": resumen_cupo_diario(usuario.pk),
            "ausencia_activa": ausencia}


def resumen_delegado(usuario, parametros=None):
    from agenda import selectores
    from django.core.exceptions import PermissionDenied
    fresco = Usuario.objects.filter(pk=usuario.pk, is_active=True, rol=Rol.DELEGADO).first()
    if not fresco or not fresco.delegacion_id:
        raise PermissionDenied
    periodo = selectores.periodo_consulta(parametros or {})
    datos = selectores.equipo_delegacion(fresco.delegacion_id, periodo)
    conteos = selectores.conteos(selectores.en_periodo(selectores.actividades_visibles(fresco), periodo))
    atrasados = sum(1 for e in datos["equipo"] if selectores.nivel(e["total"]) == "rojo")
    return {"periodo": periodo, "total": datos["total"], "equipo": datos["equipo"],
            "atrasados": atrasados, "conteos": conteos}


def resumen_coordinador(usuario):
    from actividades.models import Actividad
    from agenda import selectores
    periodo = selectores.periodo_consulta({})
    delegaciones = selectores.resumen_global(periodo)
    personas = sum(d["numero"] for d in delegaciones)
    atrasados = sum(c["numero"] for d in delegaciones for c in d["cargos"] if selectores.nivel(c["total"]) == "rojo")
    total = (sum(d["total"] * d["numero"] for d in delegaciones) / personas) if personas else 0
    conteos = selectores.conteos(selectores.en_periodo(Actividad.objects.all(), periodo))
    return {"periodo": periodo, "delegaciones": delegaciones, "total": total,
            "atrasados": atrasados, "conteos": conteos}


def resumen_administrador():
    """Cifras del panel del Administrador y los últimos cambios registrados.

    Las importaciones van aquí adentro para no crear ciclos entre las aplicaciones.
    """
    from actividades.historial import CambioActividad
    from indicadores.models import Periodo
    from organizacion.models import Cargo, Delegacion

    return {
        "delegaciones_activas": Delegacion.objects.filter(activa=True).count(),
        "delegaciones_total": Delegacion.objects.count(),
        "usuarios_activos": Usuario.objects.filter(is_active=True).count(),
        "usuarios_total": Usuario.objects.count(),
        "cargos_activos": Cargo.objects.filter(activo=True).count(),
        "cargos_total": Cargo.objects.count(),
        "periodo_abierto": Periodo.objects.filter(abierto=True).first(),
        "cambios": CambioActividad.objects.select_related("actividad", "usuario")[:10],
    }


def solo_administrador(vista):
    @limpiar_sesion_invalida
    @login_required(login_url="cuentas:login")
    @wraps(vista)
    def autorizada(request, *args, **kwargs):
        exigir_administrador(request.user)
        return vista(request, *args, **kwargs)
    return autorizada


def error_de_escritura(error, formulario=None):
    """Traducir solo fallos esperados, siempre fuera de la transacción del servicio."""
    if isinstance(error, OperationalError):
        if not any(marca in str(error).lower() for marca in ("locked", "deadlock", "serialization")):
            raise error
        mensaje = "La cuenta está siendo modificada. Recargue y vuelva a intentarlo."
        estado = 409
    elif isinstance(error, ConflictoUsuario):
        mensaje = "La cuenta cambió. Recargue antes de reintentar."
        estado = 409
    elif isinstance(error, ProtectedError):
        mensaje = "La cuenta tiene referencias protegidas. Desactívela en lugar de eliminarla."
        estado = 200
    elif isinstance(error, IntegrityError):
        mensaje = "No se pudo guardar la cuenta: revise el correo y las referencias seleccionadas."
        estado = 200
    else:
        mensaje = " ".join(error.messages)
        estado = 409 if "cambió" in mensaje else 200
    if formulario is not None:
        # No reenviar un diccionario de campos del modelo a un formulario reducido.
        formulario.add_error(None, mensaje)
    return mensaje, estado


ERRORES_ESCRITURA = (ValidationError, IntegrityError, OperationalError, ConflictoUsuario)


@limpiar_sesion_invalida
@login_required(login_url="cuentas:login")
@require_http_methods(["GET"])
def mi_cuenta(request):
    with translation.override("es"):
        formulario = FormularioCambiarContrasena(user=request.user)
        return render(request, "cuentas/mi_cuenta.html", {"form": formulario})


@limpiar_sesion_invalida
@login_required(login_url="cuentas:login")
@require_http_methods(["POST"])
def cambiar_contrasena(request):
    with translation.override("es"):
        formulario = FormularioCambiarContrasena(user=request.user, data=request.POST)
        estado = 200
        if formulario.is_valid():
            try:
                actualizado = cambiar_contrasena_propia(
                    request.user, request.session.get(HASH_SESSION_KEY),
                    formulario.cleaned_data["old_password"],
                    formulario.cleaned_data["new_password1"],
                )
            except ERRORES_ESCRITURA as error:
                _, estado = error_de_escritura(error, formulario)
            else:
                update_session_auth_hash(request, actualizado)
                messages.success(
                    request, "La contraseña se cambió correctamente. "
                    "Las otras sesiones se cerrarán en su próxima solicitud.",
                )
                return redirect("cuentas:mi_cuenta")
        return render(request, "cuentas/mi_cuenta.html", {"form": formulario}, status=estado)


@solo_administrador
@require_http_methods(["GET"])
def usuarios_list(request):
    consulta = request.GET.get("q", "").strip()[:100]
    usuarios = Usuario.objects.select_related("delegacion", "cargo").order_by("email", "pk")
    if consulta:
        usuarios = usuarios.filter(
            Q(email__icontains=consulta) | Q(first_name__icontains=consulta)
            | Q(last_name__icontains=consulta)
        )
    pagina = Paginator(usuarios, 20).get_page(request.GET.get("page"))
    return render(request, "cuentas/usuarios_list.html", {"page_obj": pagina, "q": consulta})


@solo_administrador
@require_http_methods(["GET", "POST"])
def usuario_crear(request):
    formulario = FormularioCrearUsuario(data=request.POST if request.method == "POST" else None)
    estado = 200
    if request.method == "POST" and formulario.is_valid():
        try:
            crear_usuario(request.user, formulario.cleaned_data)
        except ERRORES_ESCRITURA as error:
            _, estado = error_de_escritura(error, formulario)
        else:
            messages.success(request, "La cuenta se creó correctamente.")
            return redirect("cuentas:usuarios_list")
    return render(
        request, "cuentas/usuario_form.html",
        {"form": formulario, "titulo": "Crear usuario"}, status=estado,
    )


@solo_administrador
@require_http_methods(["GET", "POST"])
def usuario_editar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    formulario = FormularioEditarUsuario(
        data=request.POST if request.method == "POST" else None, instance=usuario,
    )
    estado = 200
    if request.method == "POST" and formulario.is_valid():
        try:
            actualizado = editar_usuario(
                request.user, pk, formulario.cleaned_data, formulario.estado_original,
            )
        except Usuario.DoesNotExist:
            _, estado = error_de_escritura(ConflictoUsuario(), formulario)
        except ERRORES_ESCRITURA as error:
            _, estado = error_de_escritura(error, formulario)
        else:
            propio = actualizado.pk == request.user.pk
            if propio and formulario.cleaned_data.get("contrasena1"):
                update_session_auth_hash(request, actualizado)
            messages.success(request, "La cuenta se actualizó correctamente.")
            return redirect("cuentas:inicio" if propio else "cuentas:usuarios_list")
    return render(
        request, "cuentas/usuario_form.html",
        {"form": formulario, "titulo": "Editar usuario"}, status=estado,
    )


@solo_administrador
@require_http_methods(["GET", "POST"])
def usuario_eliminar(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    mensaje, estado = "", 200
    if request.method == "POST":
        try:
            eliminar_usuario(request.user, pk)
        except Usuario.DoesNotExist:
            mensaje, estado = error_de_escritura(ConflictoUsuario())
        except (ProtectedError, *ERRORES_ESCRITURA) as error:
            mensaje, estado = error_de_escritura(error)
        else:
            messages.success(request, "La cuenta se eliminó correctamente.")
            return redirect("cuentas:usuarios_list")
    return render(
        request, "cuentas/usuario_confirmar_eliminacion.html",
        {"objetivo": usuario, "error": mensaje}, status=estado,
    )


@limpiar_sesion_invalida
@login_required(login_url="cuentas:login")
@require_http_methods(["GET", "POST"])
def cambiar_contrasena_temporal(request):
    """Obligar y procesar el cambio de contraseña para usuarios con contraseña provisional."""
    if not request.user.contrasena_temporal:
        return redirect("cuentas:inicio")
    with translation.override("es"):
        formulario = FormularioCambiarContrasena(
            user=request.user,
            data=request.POST if request.method == "POST" else None,
        )
        estado = 200
        if request.method == "POST" and formulario.is_valid():
            try:
                actualizado = cambiar_contrasena_propia(
                    request.user, request.session.get(HASH_SESSION_KEY),
                    formulario.cleaned_data["old_password"],
                    formulario.cleaned_data["new_password1"],
                    cambio_obligatorio=True,
                )
            except ERRORES_ESCRITURA as error:
                _, estado = error_de_escritura(error, formulario)
            else:
                update_session_auth_hash(request, actualizado)
                messages.success(request, "Contraseña actualizada correctamente. Ya puedes usar el sistema.")
                return redirect("cuentas:inicio")
        return render(
            request, "cuentas/cambiar_contrasena_temporal.html",
            {"form": formulario}, status=estado,
        )
