"""Endpoints JSON de la app móvil del Funcionario.

Cada operación reutiliza los formularios y servicios de la web del SGR, de modo
que la app aplica exactamente las mismas reglas (plazos, cupos, períodos,
ausencias, formatos de imagen y propiedad de las actividades).
"""
import json

from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError
from django.http import HttpResponse, JsonResponse

from actividades.formularios import FormularioEntrega
from actividades.formularios_ingreso import FormularioActividadRealizada
from actividades.ingreso import registrar_actividad
from actividades.models import Actividad, Evidencia
from actividades.servicios import entregar_evidencia
from cuentas.formularios import FormularioDeAcceso
from cuentas.models import Usuario, ausencia_activa
from cuentas.validadores import Rol
from indicadores.models import Item

from .models import TokenMovil, resumir
from .seguridad import endpoint, error, motivo_rechazo_usuario, token_de

ESTADO_MOVIL = {
    Evidencia.Estado.PENDIENTE: 'revision',
    Evidencia.Estado.APROBADA: 'aprobada',
    Evidencia.Estado.RECHAZADA: 'rechazada',
}


# ─── Serialización ───────────────────────────────────────────────────────────

def _iniciales(usuario):
    partes = [usuario.first_name, usuario.last_name]
    return ''.join(p.strip()[:1] for p in partes if p and p.strip()).upper() or '?'


def funcionario_json(usuario):
    return {
        'id': str(usuario.pk),
        'nombre': usuario.get_full_name(),
        'nombreCorto': (usuario.first_name or '').split(' ')[0],
        'iniciales': _iniciales(usuario),
        'correo': usuario.email,
        'rol': usuario.rol,
        'cargo': usuario.cargo.nombre if usuario.cargo_id else '',
        'delegacion': usuario.delegacion.nombre if usuario.delegacion_id else '',
    }


def _evidencia_de(actividad):
    try:
        return actividad.evidencia
    except Evidencia.DoesNotExist:
        return None


def actividad_json(actividad):
    evidencia = _evidencia_de(actividad)
    estado = ESTADO_MOVIL.get(evidencia.estado, 'revision') if evidencia else 'sin_evidencia'
    return {
        'id': str(actividad.pk),
        'codigo': actividad.codigo,
        'nombre': actividad.descripcion,
        'item': actividad.item.nombre,
        'fecha': actividad.fecha.isoformat(),
        'estado': estado,
        'observacion': evidencia.observacion if evidencia and estado == 'rechazada' else '',
        'puedeSubirEvidencia': evidencia is None,
    }


def _errores_formulario(formulario):
    return {
        campo: [detalle['message'] for detalle in detalles]
        for campo, detalles in formulario.errors.get_json_data().items()
    }


def _bloqueo_por_ausencia(usuario):
    ausencia = ausencia_activa(usuario)
    if ausencia:
        return error(
            f'Tiene una ausencia registrada hasta el {ausencia.fecha_fin:%d-%m-%Y}: '
            'no puede cargar actividades ni evidencias.', 403, codigo='ausencia')
    return None


# ─── Sesión ──────────────────────────────────────────────────────────────────

@endpoint('POST', 'DELETE', autenticado=False)
def sesion(request):
    if request.method == 'DELETE':
        # Cerrar sesión: el token se elimina; si ya no existe, igual responde 204.
        clave = token_de(request)
        if clave:
            TokenMovil.objects.filter(clave_hash=resumir(clave)).delete()
        return HttpResponse(status=204)

    try:
        datos = json.loads(request.body or b'{}')
    except (ValueError, UnicodeDecodeError):
        return error('Solicitud inválida.', 400)
    if not isinstance(datos, dict):
        return error('Solicitud inválida.', 400)

    formulario = FormularioDeAcceso(request, data={
        'username': datos.get('correo', ''), 'password': datos.get('clave', '')})
    if not formulario.is_valid():
        return error('El correo o la contraseña no son válidos.', 401, codigo='credenciales')

    usuario = formulario.get_user()
    rechazo = motivo_rechazo_usuario(usuario)
    if rechazo:
        return error(rechazo[0], 403, codigo=rechazo[1])

    usuario = Usuario.objects.select_related('cargo', 'delegacion').get(pk=usuario.pk)
    token, clave = TokenMovil.emitir(usuario)
    return JsonResponse({
        'token': clave,
        'expira': token.expira_en.isoformat(),
        'funcionario': funcionario_json(usuario),
    }, status=201)


@endpoint('GET')
def perfil(request):
    usuario = Usuario.objects.select_related('cargo', 'delegacion').get(pk=request.usuario_movil.pk)
    return JsonResponse(funcionario_json(usuario))


# ─── Actividades y evidencias ────────────────────────────────────────────────

@endpoint('GET', 'POST')
def actividades(request):
    usuario = request.usuario_movil
    if request.method == 'GET':
        consulta = (Actividad.objects.filter(funcionario=usuario)
                    .select_related('item', 'evidencia').order_by('-fecha', '-pk')[:200])
        return JsonResponse({'actividades': [actividad_json(a) for a in consulta]})

    bloqueo = _bloqueo_por_ausencia(usuario)
    if bloqueo:
        return bloqueo
    datos = request.POST.copy()
    datos.pop('accion_guardado', None)  # La app no publica en el Tubo.
    formulario = FormularioActividadRealizada(datos, request.FILES or None, funcionario=usuario)
    if not formulario.is_valid():
        return error('Revise los datos de la actividad.', 400, campos=_errores_formulario(formulario))
    try:
        destino = formulario.destino.save(commit=False)
        actividad = registrar_actividad(destino, formulario.cleaned_data.get('foto'))
    except ValidationError as excepcion:
        return error(' '.join(excepcion.messages), 400)
    except (IntegrityError, OperationalError):
        return error('El registro cambió mientras se guardaba. Intente nuevamente.', 409)
    actividad = Actividad.objects.select_related('item', 'evidencia').get(pk=actividad.pk)
    return JsonResponse(actividad_json(actividad), status=201)


@endpoint('POST')
def evidencia(request, pk):
    usuario = request.usuario_movil
    bloqueo = _bloqueo_por_ausencia(usuario)
    if bloqueo:
        return bloqueo
    actividad = (Actividad.objects.filter(pk=pk, funcionario=usuario, evidencia__isnull=True)
                 .select_related('item').first())
    if actividad is None:
        return error('La actividad no existe o ya tiene evidencia.', 404)
    formulario = FormularioEntrega(request.POST, request.FILES)
    if not formulario.is_valid():
        return error('Revise la foto de evidencia.', 400, campos=_errores_formulario(formulario))
    try:
        entregar_evidencia(
            usuario, actividad, formulario.cleaned_data['foto'],
            organizacion_id=formulario.cleaned_data.get('organizacion_id'),
            contacto_persona_id=formulario.cleaned_data.get('contacto_persona_id'))
    except ValidationError as excepcion:
        estado = 409 if Evidencia.objects.filter(actividad=actividad).exists() else 400
        return error(' '.join(excepcion.messages), estado)
    except (IntegrityError, OperationalError):
        return error('La entrega cambió. Recargue antes de reintentar.', 409)
    actividad = Actividad.objects.select_related('item', 'evidencia').get(pk=actividad.pk)
    return JsonResponse(actividad_json(actividad), status=201)


# ─── Catálogos ───────────────────────────────────────────────────────────────

@endpoint('GET')
def items(request):
    usuario = request.usuario_movil
    consulta = Item.objects.filter(
        activo=True, cargo_id=usuario.cargo_id, delegacion_id=usuario.delegacion_id,
    ).order_by('nombre')
    return JsonResponse({'items': [{'id': str(i.pk), 'nombre': i.nombre} for i in consulta]})


@endpoint('GET')
def cabecera(request):
    """Delegados activos de la delegación del funcionario."""
    usuario = request.usuario_movil
    delegados = Usuario.objects.filter(
        rol=Rol.DELEGADO, delegacion_id=usuario.delegacion_id, is_active=True,
    ).order_by('last_name', 'first_name')
    return JsonResponse({'directivos': [{
        'id': str(d.pk),
        'nombre': d.get_full_name(),
        'cargo': 'Delegado/a',
        'iniciales': _iniciales(d),
        'correo': d.email,
    } for d in delegados]})
