"""Visibilidad escalonada de los datos del menor (REQ-13, REQ-15, RN-01).

El RUT completo solo lo ven Administración, el Delegado de la delegación de la
inscripción y quien la registró; los demás ven el RUT enmascarado. El listado,
en cambio, muestra siempre el RUT enmascarado y no expone el folio RSH, porque
los datos de un menor no se reparten entre delegaciones ni en pantallas de
consulta masiva (sección 3, recomendación sobre los datos de menores).
"""

from cuentas.validadores import Rol


def enmascarar_rut(rut):
    """RUT parcial para listados: ``12345678-5`` se muestra como ``12.***.***-5``.

    Conserva los dos primeros dígitos del cuerpo y el dígito verificador; el
    resto queda oculto. Un RUT ausente devuelve una cadena vacía para que la
    pantalla muestre su propio marcador de dato faltante.
    """
    if not rut:
        return ''
    cuerpo, _, digito = str(rut).partition('-')
    if len(cuerpo) <= 2:
        partes = [cuerpo]
    else:
        oculto = cuerpo[2:]
        grupos = ['*' * len(oculto[i:i + 3]) for i in range(0, len(oculto), 3)]
        partes = [cuerpo[:2], *grupos]
    enmascarado = '.'.join(parte for parte in partes if parte)
    return f'{enmascarado}-{digito}' if digito else enmascarado


def puede_ver_rut_completo(actor, inscripcion):
    """Administración, el Delegado de esa delegación y quien registró (sección 3).

    El Coordinador conserva el alcance global del proceso pero no la identidad
    completa del menor: si necesita el RUT completo, es porque registró él la
    inscripción.
    """
    if actor.rol == Rol.ADMINISTRADOR:
        return True
    if actor.rol == Rol.DELEGADO and actor.delegacion_id == inscripcion.delegacion_id:
        return True
    return inscripcion.creado_por_id == actor.pk


def rut_visible(actor, inscripcion):
    """RUT del detalle: completo si el actor puede verlo y enmascarado si no."""
    if puede_ver_rut_completo(actor, inscripcion):
        return inscripcion.persona.rut_formateado
    return enmascarar_rut(inscripcion.persona.rut)
