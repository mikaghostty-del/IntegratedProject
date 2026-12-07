"""Cupo de inscripciones en los dos niveles de RN-11 (S8, REQ-23, CP-20).

El límite puede estar en la festividad, en la delegación o en ambos: ``cupo``
de :class:`~beneficios.models.Festividad` y :class:`~beneficios.models.CupoDelegacion`.
Se rechaza el nivel que se agotó primero, en el orden documentado abajo, y el
mensaje dice cuál fue y con qué límite.

Concurrencia: el conteo y la escritura comparten la transacción de
``Inscripcion.save()``, y la fila de la festividad se bloquea antes de contar,
de modo que dos altas simultáneas de la misma festividad no pueden contar e
insertar a la vez: la segunda espera el bloqueo y después cuenta el cupo que
consumió la primera, o la base informa la contienda y el alta se rechaza con un
aviso, sin insertar nada. En ningún caso se supera el cupo.

En MySQL el bloqueo es ``SELECT ... FOR UPDATE`` sobre la festividad, que
retiene el lock exclusivo de la fila hasta el commit. En SQLite no hay bloqueo
por fila: la escritura neutra promueve la transacción diferida de esa conexión
a la única escritora, así que ningún otro proceso puede insertar a la vez; si
la conexión ya leyó antes de pedir el bloqueo, SQLite no la hace esperar y la
contienda se informa como conflicto, sin reintentar. El conteo se hace con
lectura de la última versión confirmada porque MySQL, en su nivel
``REPEATABLE READ``, fija la instantánea de lectura en la primera consulta de
la transacción: sin esto, el conteo podría ignorar la inscripción con la que
compite.
"""

from django.core.exceptions import ValidationError
from django.db import OperationalError, connection
from django.db.models import F

CONFLICTO = 'El cupo está siendo utilizado. Recargue antes de reintentar.'
NO_SOPORTADO = 'La base de datos no admite el control de cupo requerido.'


def bloquear_festividad(festividad_id):
    """Bloquea la festividad y devuelve su fila vigente, dentro de la transacción.

    Se llama antes de contar: el bloqueo es lo que serializa las altas de la
    misma festividad, no el conteo. Devuelve ``None`` solo si la festividad
    desapareció, caso que el ``full_clean()`` de la inscripción ya rechaza.
    """
    from .models import Festividad

    if connection.vendor == 'sqlite':
        # Escritura neutra: la transacción diferida de SQLite toma el lock de
        # escritor antes de que se lea el conteo, así que el conteo y el alta
        # siguientes ya no compiten con otra conexión.
        Festividad.objects.filter(pk=festividad_id).update(nombre=F('nombre'))
        return Festividad.objects.filter(pk=festividad_id).only('pk', 'cupo').first()
    if connection.features.has_select_for_update:
        return Festividad.objects.select_for_update().filter(
            pk=festividad_id).only('pk', 'cupo').first()
    raise ValidationError(NO_SOPORTADO)


def _inscripciones(limite):
    return 'inscripción' if limite == 1 else 'inscripciones'


def _contar(consulta):
    """Cuenta la última versión confirmada, no la instantánea de la transacción.

    En SQLite la escritura neutra de :func:`bloquear_festividad` ya serializó
    la transacción y el conteo ordinario basta. En MySQL el conteo se pide con
    ``SELECT ... FOR UPDATE``, que es una lectura actual y sí ve las filas
    confirmadas por el alta que acaba de soltar el bloqueo.
    """
    if connection.vendor == 'sqlite':
        return consulta.count()
    return len(consulta.order_by().select_for_update().values_list('pk', flat=True))


def verificar_cupo(inscripcion):
    """Rechaza la inscripción nueva cuando se agotó el cupo global o el de la delegación.

    Se comprueba primero el de la festividad y después el de la delegación, así
    que con ambos agotados se informa el de la festividad. Sin cupo configurado
    no hay límite. Debe llamarse dentro de la transacción que escribe la
    inscripción, con las dos altas del conteo ya validadas.
    """
    from .models import CupoDelegacion, Inscripcion

    try:
        festividad = bloquear_festividad(inscripcion.festividad_id)
        if festividad is None:
            return
        de_la_festividad = Inscripcion.objects.filter(festividad_id=festividad.pk)
        if festividad.cupo is not None and _contar(de_la_festividad) >= festividad.cupo:
            raise ValidationError(
                'La festividad alcanzó su cupo de '
                f'{festividad.cupo} {_inscripciones(festividad.cupo)}.')
        cupo = CupoDelegacion.objects.filter(
            festividad_id=festividad.pk,
            delegacion_id=inscripcion.delegacion_id).only('limite').first()
        if cupo is None:
            return
        de_la_delegacion = de_la_festividad.filter(
            delegacion_id=inscripcion.delegacion_id)
        if _contar(de_la_delegacion) >= cupo.limite:
            raise ValidationError(
                'La delegación alcanzó su cupo de '
                f'{cupo.limite} {_inscripciones(cupo.limite)} en esta festividad.')
    except OperationalError as error:
        if 'locked' not in str(error).lower() and 'busy' not in str(error).lower():
            raise
        raise ValidationError(CONFLICTO) from error
