"""Entrega, estados y auditoría de la inscripción (S7, S9, RN-08, RN-12, RN-23).

Estados decididos para el proceso (L22, L23): ``inscrita`` → ``validada`` →
``entregada``, y ``anulada`` desde ``inscrita`` o ``validada``. Nunca se sale de
``entregada`` y no hay retrocesos. Validar y entregar los puede hacer el
Delegado de la delegación **y** el Funcionario asignado; anular queda en el
Delegado. Confirmar el punto sigue siendo del Delegado y es T4.

Volver al estado anterior (S2, S5, L2): el Delegado de la delegación quita la
anulación desde el detalle y la inscripción vuelve a **Inscrita** o **Validada**
según el último cambio de estado auditado; sin un historial confiable vuelve a
Inscrita. El regreso no libera cupo, no reabre la ventana —el estado de una fila
existente nunca la dependió— y no toca la actividad ni el punto del cierre. Se
rechaza cuando la asignación de cierre ya se registró, cuando la retención ya
eliminó los datos del menor y cuando la inscripción no está anulada, así que un
POST repetido no duplica la transición ni la auditoría.

La entrega se registra solo con la marca de entregado, la fecha y el
responsable (S9, RN-23): no se adjuntan archivos, fotos ni firmas, y no se puede
duplicar porque ``entregada`` no admite más transiciones.

Con el flujo por cobertura (Evaluación 3) validar y entregar el beneficio son
tareas del Funcionario **fuera** del SGR (S5): una inscripción con ``cobertura``
no avanza a esos estados. El servicio lo rechaza con su propio mensaje y
:func:`destinos_disponibles` deja de ofrecerlos, así que la ficha no muestra
botones que el servidor no aceptaría. Anular sigue siendo del Delegado y lo
histórico —sin cobertura— conserva el recorrido de siempre.

Auditoría (RN-12): se reutiliza la constancia que ya existe en
``organizacion.RegistroAuditoria`` a través de ``registrar_auditoria``. Sirve
tal cual —actor, fecha y hora, detalle y supervivencia a la baja de la cuenta—
y evita una segunda tabla de auditoría que habría que consultar aparte. La
acción se registra como ``modificacion``, que es lo que la transición hace sobre
la inscripción, y el detalle guarda los estados, nunca datos del menor. La
única diferencia con ``organizacion`` es que allí el catálogo de acciones no
tiene una entrada propia para un cambio de estado, y agregarla exigiría tocar
ese módulo y su migración sin aportar nada a la regla.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import OperationalError, transaction
from django.http import Http404
from django.utils import timezone

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import RegistroAuditoria, registrar_auditoria

from .models import (ENTREGAR_FUERA_DEL_FLUJO, VALIDAR_FUERA_DEL_FLUJO,
                     AsignacionCierre, Inscripcion)
from .retencion import YA_ANONIMIZADA

Estado = Inscripcion.Estado

#: Transiciones admitidas desde cada estado (L22). ``entregada`` y ``anulada``
#: son finales: no admiten ninguna salida, así que la entrega no se duplica. El
#: regreso desde ``anulada`` es una acción propia (:func:`desanular`) y no una
#: transición de este mapa: su destino lo decide la auditoría, no el POST.
TRANSICIONES = {
    Estado.INSCRITA: frozenset({Estado.VALIDADA, Estado.ANULADA}),
    Estado.VALIDADA: frozenset({Estado.ENTREGADA, Estado.ANULADA}),
    Estado.ENTREGADA: frozenset(),
    Estado.ANULADA: frozenset(),
}
ETIQUETAS = dict(Estado.choices)
MODELO_AUDITADO = Inscripcion._meta.model_name
#: Marca de la auditoría de un cambio de estado. Distingue la transición de una
#: confirmación histórica del punto y es lo único que se lee al restaurar (S5).
ORIGEN_TRANSICION = 'beneficios.transicion'
#: Estados a los que puede volver una inscripción anulada (L2).
ESTADOS_RESTAURABLES = (Estado.INSCRITA, Estado.VALIDADA)
#: Destinos que el flujo por cobertura no aplica (S5): validar y entregar son
#: tareas del Funcionario fuera del SGR, así que la fila solo se lee o se anula.
DESTINOS_FUERA_DEL_FLUJO = {
    Estado.VALIDADA: VALIDAR_FUERA_DEL_FLUJO,
    Estado.ENTREGADA: ENTREGAR_FUERA_DEL_FLUJO,
}

#: Rechazos del regreso al estado anterior. Mismo tono que el resto del módulo.
DESANULAR_NO_ANULADA = (
    'La inscripción no está anulada: no hay un estado anterior al que volver.')
DESANULAR_ANONIMIZADA = (
    'Los datos identificatorios de esta inscripción se eliminaron por el plazo de '
    'retención: no se puede volver a un estado anterior.')
DESANULAR_CIERRE_REGISTRADO = (
    'La asignación de cierre ya fue registrada: la inscripción no puede volver a '
    'un estado anterior.')
DESANULAR_CONFLICTO = (
    'La inscripción está siendo utilizada. Recargue antes de reintentar.')


def _vigente(actor):
    """Cuenta vigente del actor, releída de la base y nunca la de la sesión."""
    return (Usuario.objects.select_related('delegacion')
            .filter(pk=getattr(actor, 'pk', None)).first())


def _alcance(vigente, inscripcion, destino):
    """True si esa cuenta vigente puede aplicar esa transición a esa inscripción.

    El Delegado solo actúa en su delegación; el Funcionario, solo en la
    inscripción que tiene asignada. Anular no lo puede hacer el Funcionario.
    """
    if vigente is None or not vigente.is_active:
        return False
    if destino == Estado.ANULADA:
        return _es_delegado_de_la_inscripcion(vigente, inscripcion)
    if vigente.rol == Rol.DELEGADO:
        return vigente.delegacion_id == inscripcion.delegacion_id
    if vigente.rol == Rol.FUNCIONARIO:
        return inscripcion.funcionario_asignado_id == vigente.pk
    return False


def _es_delegado_de_la_inscripcion(vigente, inscripcion):
    """True si esa cuenta vigente es el Delegado de la delegación (L2).

    La misma condición que aplica anular: el regreso desde ``anulada`` es
    exclusivo del Delegado y nunca del Funcionario asignado.
    """
    return (vigente is not None and vigente.is_active
            and vigente.rol == Rol.DELEGADO
            and vigente.delegacion_id == inscripcion.delegacion_id)


def destinos_disponibles(inscripcion, actor):
    """Destinos que el actor puede aplicar ahora; no escribe ni lanza errores.

    Una inscripción registrada por cobertura no ofrece validar ni entregar (S5):
    esos dos pasos son del Funcionario fuera del SGR. Anular conserva su
    disponibilidad para el Delegado de la delegación.
    """
    vigente = _vigente(actor)
    destinos = TRANSICIONES.get(inscripcion.estado, frozenset())
    if inscripcion.tiene_cobertura():
        destinos = destinos - set(DESTINOS_FUERA_DEL_FLUJO)
    return frozenset(
        destino for destino in destinos
        if _alcance(vigente, inscripcion, destino))


def valida_transicion(estado_actual, destino):
    """Comprueba la secuencia de estados y explica por qué se rechaza."""
    if destino not in Estado.values:
        raise ValidationError('El estado de destino no es válido.')
    if destino in TRANSICIONES.get(estado_actual, frozenset()):
        return
    if estado_actual == Estado.ENTREGADA:
        raise ValidationError(
            'La inscripción ya tiene una entrega registrada y no admite cambios de estado.')
    if estado_actual == Estado.ANULADA:
        raise ValidationError(
            'La inscripción está anulada y no admite cambios de estado.')
    if estado_actual == Estado.INSCRITA and destino == Estado.ENTREGADA:
        raise ValidationError(
            'La inscripción debe validarse antes de registrar la entrega.')
    raise ValidationError(
        f'La inscripción no puede pasar de «{ETIQUETAS[estado_actual]}» '
        f'a «{ETIQUETAS[destino]}».')


def transicionar(inscripcion, *, destino, actor):
    """Aplica una transición autorizada, la audita y devuelve la inscripción.

    La fila se bloquea durante la transacción para que dos acciones simultáneas
    no lean el mismo estado anterior: la segunda encuentra el estado ya escrito
    y la regla la rechaza, sin duplicar la entrega ni la auditoría.
    """
    with transaction.atomic():
        guardada = (Inscripcion.objects.select_for_update()
                    .select_related('delegacion', 'festividad')
                    .filter(pk=inscripcion.pk).first())
        if guardada is None:
            raise Http404('La inscripción no existe.')
        vigente = _vigente(actor)
        if not _alcance(vigente, guardada, destino):
            raise PermissionDenied('La inscripción no está a su alcance.')
        if guardada.tiene_cobertura() and destino in DESTINOS_FUERA_DEL_FLUJO:
            # S5: validar y entregar ocurren fuera del SGR, también por URL
            # directa; el mensaje dice cuál de los dos se rechazó.
            raise ValidationError(DESTINOS_FUERA_DEL_FLUJO[destino])
        valida_transicion(guardada.estado, destino)
        anterior = guardada.estado
        guardada.estado = destino
        if destino == Estado.ENTREGADA:
            # Marca, fecha y responsable; sin archivo, foto ni firma (RN-23).
            guardada.entregado_en = timezone.now()
            guardada.entregado_por = vigente
        guardada.save()
        _registrar_transicion(guardada, actor=vigente, anterior=anterior)
        return guardada


def validar(inscripcion, *, actor):
    """Validar: Delegado de la delegación o Funcionario asignado (S7, L23)."""
    return transicionar(inscripcion, destino=Estado.VALIDADA, actor=actor)


def entregar(inscripcion, *, actor):
    """Registrar la entrega: marca, fecha y responsable, sin adjuntos (S9)."""
    return transicionar(inscripcion, destino=Estado.ENTREGADA, actor=actor)


def anular(inscripcion, *, actor):
    """Anular una inscripción sin entrega; solo el Delegado de la delegación."""
    return transicionar(inscripcion, destino=Estado.ANULADA, actor=actor)


def estado_anterior(inscripcion):
    """Estado al que vuelve una inscripción anulada, según su auditoría (S5, L2).

    La constancia del cambio de estado es la única fuente: se lee el último
    registro de transición y se usa su estado anterior **solo** si ese registro
    es la anulación —destino ``anulada``— y el origen es uno restaurable. Una
    anulación sin constancia, una auditoría de otro tipo (la confirmación
    histórica del punto) o un historial que no coincide con el estado actual no
    permiten deducir nada: se vuelve a Inscrita, que es el estado inicial del
    proceso y el más conservador.
    """
    ultima = (RegistroAuditoria.objects
              .filter(modelo=MODELO_AUDITADO, objeto_id=inscripcion.pk,
                      detalle__origen=ORIGEN_TRANSICION)
              .order_by('-fecha', '-pk').first())
    if ultima is None:
        return Estado.INSCRITA
    detalle = ultima.detalle or {}
    if (detalle.get('estado_nuevo') == Estado.ANULADA
            and detalle.get('estado_anterior') in ESTADOS_RESTAURABLES):
        return detalle['estado_anterior']
    return Estado.INSCRITA


def puede_desanular(inscripcion, actor):
    """Destinos del regreso disponibles ahora; no escribe ni lanza errores.

    Se ofrece solo al Delegado de la delegación, solo sobre una inscripción
    anulada y solo mientras la situación siga siendo reversible: una asignación
    de cierre registrada o un registro ya anonimizado por retención no se
    deshacen desde el detalle.
    """
    if not _es_delegado_de_la_inscripcion(_vigente(actor), inscripcion):
        return False
    return _motivo_para_no_desanular(inscripcion) is None


def _motivo_para_no_desanular(inscripcion, asignacion=None):
    """Motivo por el que la inscripción no puede volver a su estado anterior.

    El orden fija qué se informa primero: lo que el estado de la fila ya no
    permite, después lo que la retención dejó sin datos y por último lo que el
    cierre ya registró. ``asignacion`` se pasa ya bloqueada desde el servicio.
    """
    if inscripcion.estado != Estado.ANULADA:
        return DESANULAR_NO_ANULADA
    if _retenida(inscripcion):
        return DESANULAR_ANONIMIZADA
    if asignacion is None:
        asignacion = _asignacion_de(inscripcion)
    if asignacion is not None and not asignacion.esta_abierta():
        return DESANULAR_CIERRE_REGISTRADO
    return None


def _retenida(inscripcion):
    """True si la retención ya eliminó los datos (la misma marca que usa la purga).

    Se aplica el criterio de :mod:`beneficios.retencion` en vez de repetirlo: la
    persona preservada sin RUT es la constancia de la limpieza y no se reinterpreta.
    """
    return Inscripcion.objects.filter(pk=inscripcion.pk).filter(YA_ANONIMIZADA).exists()


def _asignacion_de(inscripcion):
    """Asignación de cierre de la inscripción, leída sin bloquear (consulta del detalle)."""
    if inscripcion.asignacion_cierre_id is None:
        return None
    return (AsignacionCierre.objects
            .filter(pk=inscripcion.asignacion_cierre_id)
            .only('pk', 'cerrada_en', 'actividad').first())


def desanular(inscripcion, *, actor):
    """Devuelve una inscripción anulada a su estado anterior (S2, S5, L2).

    Solo el Delegado de la delegación y solo por POST con CSRF: la vista aporta
    esa forma y el servicio vuelve a comprobar el alcance, así que la URL
    directa de otra delegación también se rechaza.

    Concurrencia: crear, cerrar y deshacer compiten por los mismos datos. El
    regreso toma los mismos bloqueos y en el mismo orden que el alta y el cierre
    —primero la festividad y después la asignación— y recién al final bloquea la
    inscripción: un cierre que gane la carrera deja la asignación registrada y el
    regreso se rechaza; si gana el regreso, el cierre cuenta el estado restaurado.
    La transacción es única, así que el estado y su auditoría se escriben juntos
    o no se escriben, y un POST repetido encuentra el estado ya cambiado y no
    duplica la transición.
    """
    # Importaciones locales: los bloqueos viven en los módulos que el cierre ya
    # usa y el alta de la inscripción importa este módulo a través del modelo.
    from .cierres import _bloquear
    from .cupos import bloquear_festividad

    try:
        with transaction.atomic():
            festividad_id = (Inscripcion.objects
                             .filter(pk=getattr(inscripcion, 'pk', None))
                             .values_list('festividad_id', flat=True).first())
            if festividad_id is None:
                raise Http404('La inscripción no existe.')
            bloquear_festividad(festividad_id)
            guardada = (Inscripcion.objects.select_for_update()
                        .select_related('delegacion', 'persona', 'festividad')
                        .filter(pk=inscripcion.pk).first())
            if guardada is None:
                raise Http404('La inscripción no existe.')
            asignacion = (_bloquear(guardada.asignacion_cierre_id)
                          if guardada.asignacion_cierre_id else None)
            vigente = _vigente(actor)
            if not _es_delegado_de_la_inscripcion(vigente, guardada):
                raise PermissionDenied('La inscripción no está a su alcance.')
            motivo = _motivo_para_no_desanular(guardada, asignacion)
            if motivo:
                raise ValidationError(motivo)
            anterior = guardada.estado
            guardada.estado = estado_anterior(guardada)
            guardada.save()
            _registrar_transicion(guardada, actor=vigente, anterior=anterior)
            return guardada
    except OperationalError as error:
        if 'locked' not in str(error).lower() and 'busy' not in str(error).lower():
            raise
        raise ValidationError(DESANULAR_CONFLICTO) from error


def _registrar_transicion(inscripcion, *, actor, anterior):
    """Deja constancia del cambio de estado con actor, fecha y hora (RN-12)."""
    registrar_auditoria(
        inscripcion, actor=actor, accion=RegistroAuditoria.Accion.MODIFICACION,
        detalle={
            'origen': ORIGEN_TRANSICION,
            'campos': ['estado'],
            'estado_anterior': anterior,
            'estado_nuevo': inscripcion.estado,
        })


def auditorias_de(inscripcion, limite=50):
    """Cambios de estado de la inscripción, en orden cronológico (RN-12).

    La confirmación del punto (T4a) se auditó con el mismo mecanismo pero no es
    un cambio de estado: se rotula «Puntaje confirmado» para que la fila del
    detalle se lea sin inventar una transición.
    """
    from .puntajes import ORIGEN_AUDITORIA

    registros = list(RegistroAuditoria.objects
                     .filter(modelo=MODELO_AUDITADO, objeto_id=inscripcion.pk)
                     .select_related('actor')
                     .order_by('fecha', 'pk')[:limite])
    for registro in registros:
        detalle = registro.detalle or {}
        registro.estado_anterior = ETIQUETAS.get(detalle.get('estado_anterior'), '')
        registro.estado_nuevo = ETIQUETAS.get(detalle.get('estado_nuevo'), '')
        if detalle.get('origen') == ORIGEN_AUDITORIA:
            registro.estado_nuevo = 'Puntaje confirmado'
    return registros
