"""Autenticación por token, CORS acotado y respuestas de error JSON.

La API no usa la cookie de sesión: cada petición trae ``Authorization: Bearer``.
Por eso las vistas están exentas de CSRF (no hay credenciales ambientales que un
sitio ajeno pueda reutilizar) y el CORS solo admite los orígenes de la app.
"""
from functools import wraps

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from cuentas.grupos import tiene_capacidad
from cuentas.validadores import Rol

from .models import TokenMovil, resumir

ORIGENES_POR_DEFECTO = (
    'https://localhost',        # App Android (Capacitor, esquema https)
    'http://localhost',         # App Android con esquema http (desarrollo)
    'capacitor://localhost',    # iOS, por si se compila más adelante
    'http://localhost:5173',    # Vite en el navegador (desarrollo)
    'http://127.0.0.1:5173',
)


def origenes_permitidos():
    return tuple(getattr(settings, 'MOVIL_ORIGENES_PERMITIDOS', ORIGENES_POR_DEFECTO))


def error(mensaje, estado, *, codigo=None, campos=None):
    cuerpo = {'error': mensaje}
    if codigo:
        cuerpo['codigo'] = codigo
    if campos:
        cuerpo['campos'] = campos
    return JsonResponse(cuerpo, status=estado)


def motivo_rechazo_usuario(usuario):
    """Devuelve ``(mensaje, codigo)`` si la cuenta no puede usar la app, o ``None``."""
    if not usuario.is_active:
        return 'La cuenta no está activa.', 'cuenta_inactiva'
    if usuario.rol != Rol.FUNCIONARIO:
        return 'La app móvil es solo para el rol Funcionario.', 'rol_no_permitido'
    if usuario.contrasena_temporal:
        return ('Debe cambiar su contraseña temporal en la web del SGR antes de usar la app.',
                'contrasena_temporal')
    if not tiene_capacidad(usuario, 'actividades'):
        return 'Su perfil no tiene permiso para registrar actividades.', 'sin_capacidad'
    return None


def token_de(request):
    cabecera = request.headers.get('Authorization', '')
    tipo, _, clave = cabecera.partition(' ')
    if tipo.lower() != 'bearer' or not clave.strip():
        return None
    return clave.strip()


def _agregar_cors(request, respuesta):
    origen = request.headers.get('Origin')
    if origen and origen in origenes_permitidos():
        respuesta['Access-Control-Allow-Origin'] = origen
        respuesta['Access-Control-Allow-Headers'] = 'Authorization, Content-Type'
        respuesta['Access-Control-Allow-Methods'] = 'GET, POST, DELETE, OPTIONS'
        respuesta['Access-Control-Max-Age'] = '600'
        respuesta['Vary'] = 'Origin'
    return respuesta


def endpoint(*metodos, autenticado=True):
    """Envuelve una vista de la API: CORS, métodos, JSON de errores y token.

    Con ``autenticado`` la vista recibe ``request.usuario_movil`` y
    ``request.token_movil`` ya verificados.
    """
    permitidos = set(metodos)

    def decorador(vista):
        @csrf_exempt
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            if request.method == 'OPTIONS':
                return _agregar_cors(request, HttpResponse(status=204))
            if request.method not in permitidos:
                respuesta = error('Método no permitido.', 405)
                respuesta['Allow'] = ', '.join(sorted(permitidos))
                return _agregar_cors(request, respuesta)
            if autenticado:
                clave = token_de(request)
                token = (TokenMovil.objects.select_related('usuario')
                         .filter(clave_hash=resumir(clave)).first() if clave else None)
                if token is None or not token.vigente:
                    return _agregar_cors(request, error(
                        'La sesión expiró. Vuelva a ingresar.', 401, codigo='sesion_invalida'))
                usuario = token.usuario
                if token.version_sesion != usuario.version_sesion:
                    token.delete()
                    return _agregar_cors(request, error(
                        'La sesión expiró. Vuelva a ingresar.', 401, codigo='sesion_invalida'))
                rechazo = motivo_rechazo_usuario(usuario)
                if rechazo:
                    return _agregar_cors(request, error(rechazo[0], 403, codigo=rechazo[1]))
                TokenMovil.objects.filter(pk=token.pk).update(ultimo_uso=timezone.now())
                request.usuario_movil = usuario
                request.token_movil = token
            return _agregar_cors(request, vista(request, *args, **kwargs))
        return envuelta
    return decorador
