"""Control de acceso por rol para las vistas de Actividades."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from cuentas.views import limpiar_sesion_invalida


def exigir_roles(*roles):
    """Permite la vista solo a usuarios activos con alguno de los roles dados."""

    def decorador(vista):
        @limpiar_sesion_invalida
        @login_required(login_url="cuentas:login")
        @wraps(vista)
        def autorizada(request, *args, **kwargs):
            if not request.user.is_active or request.user.rol not in roles:
                raise PermissionDenied("Su rol no puede usar esta pantalla.")
            return vista(request, *args, **kwargs)

        return autorizada

    return decorador