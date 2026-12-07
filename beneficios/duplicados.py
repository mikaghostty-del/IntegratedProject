"""Registro de los intentos de alta rechazados por RUT ya inscrito (RN-01).

La unicidad del RUT dentro de una festividad se resuelve en la base y en el
formulario de alta (``Inscripcion`` única por ``(festividad, persona)``). Cuando
el alta se rechaza por eso, el intento deja una constancia en
``IntentoDuplicado``: festividad, delegación del intento, quién lo intentó,
cuándo y el RUT **enmascarado**, porque el objetivo es detectar doble
postulación entre delegaciones sin repartir los datos del menor (REQ-06, REQ-15,
sección 3). El intento no crea inscripción ni persona.

El registro se escribe aquí y solo aquí: la vista no arma el modelo por su
cuenta, así el enmascarado y la ausencia de datos personales no pueden divergir
entre el alta y cualquier otro punto que reutilice el servicio. ``clean()`` del
formulario detecta el duplicado antes de escribir, y la vista registra el intento
después de la transacción fallida, para que el rollback del alta no se lleve la
constancia.
"""

from .models import IntentoDuplicado, Inscripcion
from .privacidad import enmascarar_rut


def inscripcion_de(festividad, persona):
    """Inscripción que ya ocupa ese RUT en la festividad, o ``None`` (RN-01)."""
    if festividad is None or persona is None:
        return None
    return Inscripcion.objects.filter(festividad=festividad, persona=persona).first()


def registrar_intento(*, festividad, delegacion, rut, actor):
    """Guarda el intento rechazado con el RUT enmascarado y sin otros efectos.

    La delegación es la del intento, no la de la inscripción que provocó el
    rechazo: es lo que permite ver desde qué delegación se está postulando dos
    veces al mismo menor. ``rut`` llega normalizado y solo se guarda su forma
    enmascarada; el RUT completo no se persiste en este registro.
    """
    return IntentoDuplicado.objects.create(
        festividad=festividad,
        delegacion=delegacion,
        rut_enmascarado=enmascarar_rut(rut),
        registrado_por=actor,
    )


def registrar_desde_formulario(form, *, actor):
    """Registra el intento del alta rechazada usando los datos ya resueltos.

    Se apoya en el formulario de alta, que deja el RUT normalizado al validarlo y
    deja la festividad y la delegación en la instancia. Sin esos tres datos no hay
    intento que registrar —por ejemplo cuando la delegación elegida no es válida—:
    el rechazo ya se informa en el formulario y no se inventa un registro.
    """
    festividad = form.instance.festividad
    delegacion = form.instance.delegacion
    rut = getattr(form, 'rut_normalizado', '')
    if festividad is None or delegacion is None or not rut:
        return None
    return registrar_intento(
        festividad=festividad, delegacion=delegacion, rut=rut, actor=actor)
