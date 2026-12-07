"""Retención de los datos identificatorios del menor (S11, RN-16, REQ-17, CP-23).

El folio RSH, el teléfono y el correo se conservan doce meses después del cierre
de inscripción de la festividad y después se eliminan. El plazo se lee de
``BENEFICIOS_RETENCION_MESES`` y de ningún otro lugar (:func:`plazo_meses`), así
que no hay dos verdades sobre cuánto se retiene. **No hay excepción por reclamo**
(L46): todo registro vencido se limpia, y la consecuencia —un reclamo posterior
al plazo queda sin respaldo— está asumida en el documento de requerimientos.

Decisiones que esta limpieza no puede cambiar sin tocar el esquema:

- El RUT vive en ``organizacion.Persona``, compartido con las organizaciones. No
  se borra ni se modifica ese maestro: la inscripción deja de referenciar a la
  persona original y pasa a apuntar a una persona anonimizada, marcada como
  preservada y sin RUT (L50). La persona original conserva su nombre, su RUT y
  sus contactos, porque otras aplicaciones pueden seguir usándola.
- La persona anonimizada es propia de cada registro y no se comparte: la unicidad
  ``(festividad, persona)`` de la inscripción impediría que dos registros de la
  misma festividad apuntaran a la misma persona.
- La limpieza se escribe con ``QuerySet.update`` y no con ``Inscripcion.save()``:
  el alta exige folio, teléfono y correo, y un registro histórico anonimizado no
  puede volver a cumplirlos (REQ-04). El registro vencido se consulta, no se
  edita.

Se conservan la festividad, la delegación, el estado, el rango de edad, el tramo
RSH, la agrupación y la actividad derivada para que los agregados de
:mod:`beneficios.reportes` se sigan calculando igual después de la limpieza.

La ejecución es idempotente: un registro ya vinculado a una persona preservada
sin RUT no vuelve a limpiarse ni se cuenta otra vez, porque esa marca es la
constancia de la limpieza.
"""

from calendar import monthrange
from datetime import date

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from organizacion.models import Persona

from .models import Festividad, Inscripcion

#: Plazo que se aplica cuando la configuración no define uno (RN-16).
MESES_POR_DEFECTO = 12

#: Nombre de la persona que reemplaza al menor. No lleva ningún dato suyo.
NOMBRE_PERSONA_ANONIMIZADA = 'Persona anonimizada por retención'

#: Marca de un registro ya limpiado: persona preservada y sin RUT (L50).
YA_ANONIMIZADA = Q(persona__preservada=True, persona__rut__isnull=True)


def plazo_meses():
    """Meses de retención configurados, leídos desde un solo lugar (RN-16).

    Un valor ausente usa :data:`MESES_POR_DEFECTO`; un valor que no es un entero
    positivo se rechaza antes de escribir nada, porque un cero borraría los datos
    apenas se cierra la festividad.
    """
    valor = getattr(settings, 'BENEFICIOS_RETENCION_MESES', MESES_POR_DEFECTO)
    try:
        meses = int(valor)
    except (TypeError, ValueError):
        raise ImproperlyConfigured(
            'BENEFICIOS_RETENCION_MESES debe ser un número entero de meses.'
        ) from None
    if meses <= 0:
        raise ImproperlyConfigured(
            'BENEFICIOS_RETENCION_MESES debe ser un número entero positivo de meses.'
        )
    return meses


def vencimiento(festividad):
    """Fecha desde la cual los datos del menor de esa festividad están vencidos.

    Se cuenta desde el cierre de inscripción, no desde el evento: la ventana de
    inscripción es la que fija el plazo (RN-16). Cumplida esa fecha los datos se
    eliminan; el día anterior todavía están disponibles.
    """
    return _sumar_meses(festividad.cierre_inscripcion, plazo_meses())


def festividades_vencidas(hoy=None):
    """Festividades cuyo plazo de retención ya se cumplió a la fecha local."""
    hoy = hoy or timezone.localdate()
    # El cierre siempre es anterior a su vencimiento, así que este filtro no
    # puede descartar una festividad vencida; solo evita recorrer las recientes.
    candidatas = Festividad.objects.filter(cierre_inscripcion__lte=hoy)
    return [festividad for festividad in candidatas
            if vencimiento(festividad) <= hoy]


def inscripciones_vencidas(hoy=None):
    """Inscripciones vencidas que todavía conservan los datos del menor."""
    festividades = [festividad.pk for festividad in festividades_vencidas(hoy)]
    if not festividades:
        return Inscripcion.objects.none()
    return (Inscripcion.objects.filter(festividad__in=festividades)
            .exclude(YA_ANONIMIZADA).select_related('persona'))


@transaction.atomic
def purgar(*, hoy=None, ensayo=False):
    """Limpia los datos identificatorios de los registros vencidos.

    Devuelve cuántos registros quedaron limpios o, con ``ensayo``, cuántos se
    limpiarían sin escribir nada. Todo ocurre en una sola transacción: si un
    registro falla, no queda ninguno a medio limpiar.
    """
    vencidas = list(inscripciones_vencidas(hoy))
    if ensayo:
        return len(vencidas)
    for inscripcion in vencidas:
        anonima = Persona.objects.create(
            nombre=NOMBRE_PERSONA_ANONIMIZADA, preservada=True)
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            persona=anonima, folio_rsh='', telefono='', correo='')
    return len(vencidas)


def _sumar_meses(fecha, meses):
    """Suma meses calendario ajustando el día al último del mes de destino."""
    total = fecha.month - 1 + meses
    anio, mes = fecha.year + total // 12, total % 12 + 1
    dia = min(fecha.day, monthrange(anio, mes)[1])
    return date(anio, mes, dia)
