"""Alta del beneficio con su cobertura y habilitación de inscripción (S1-S2).

Un beneficio se crea junto con las delegaciones a las que aplica: la cobertura
(:class:`~beneficios.models.CoberturaDelegacion`) es una lista explícita de filas,
así que una festividad sin cobertura no es «un beneficio para nadie» sino un alta
incompleta. Por eso el alta y su cobertura se escriben en una sola transacción
(BEN-01, BEN-02, CA-01): si la cobertura no se puede registrar, no queda la
festividad, y no existe un estado intermedio con el beneficio creado y su alcance
a medio definir.

El alcance es un argumento **explícito** y lo resuelve el rol de la cuenta
vigente, no el formulario: Administración y Coordinación eligen una delegación o
:data:`TODAS`; el Delegado solo su propia delegación y se rechaza cualquier otro
alcance, incluido «todas» (CA-01). :data:`TODAS` es una **instantánea** de las
delegaciones activas al crear: se guarda una fila por delegación y no se
reinterpreta después. Una delegación creada o reactivada más tarde **no** queda
cubierta por un beneficio anterior, porque no se promete cobertura automática
futura (ni se guarda un indicador «todas» que cada consulta tuviera que
reinterpretar).

La habilitación de inscripción (BEN-03, CA-02) la suma **solo** el Delegado de la
delegación de la cobertura, en una sola transacción: puede habilitar cargos, una
persona o ambas fuentes a la vez, porque la autorización efectiva es la **unión**
de «Funcionarios activos del cargo habilitado» y «Funcionarios habilitados uno a
uno». Coincidir por las dos vías no duplica la autorización ni es un error: son
dos filas de fuentes distintas que :func:`funcionarios_habilitados` devuelve una
sola vez. Si una de las habilitaciones pedidas se rechaza —cargo inactivo,
Funcionario de otra delegación o inactivo, fila repetida— no queda ninguna de las
otras: no hay media escritura.

Las reglas de cada fila viven en los modelos (``CoberturaDelegacion.clean``,
``HabilitacionCargo.clean`` y ``HabilitacionFuncionario.clean``) y aquí no se
duplican. El historial se deja con el patrón de auditoría del proyecto
(``registrar_auditoria``): modelo, acción, actor e identificadores del alcance;
nunca nombres, correos ni RUT. Las escrituras se hacen fila por fila a través de
``Model.save()`` —que ejecuta ``full_clean()`` y las restricciones únicas— y no
con operaciones masivas del ORM.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import Http404

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Delegacion, RegistroAuditoria, registrar_auditoria

#: Alcance «todas»: se resuelve a una fila por delegación activa en el alta.
#: No es un indicador guardado ni se reevalúa para delegaciones futuras.
TODAS = 'todas'

#: Marca de la auditoría de esta rebanada, para distinguirla del resto del módulo.
ORIGEN_AUDITORIA = 'beneficios.cobertura'

#: Roles con alta de beneficios; el Funcionario no crea ni habilita.
ROLES_QUE_CREAN = (Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO)

#: Rechazos del servicio, con el mismo tono que el resto de Beneficios.
SIN_ALCANCE = 'Debe indicar el alcance del beneficio: una delegación o todas.'
ALCANCE_NO_EXISTE = 'La delegación indicada no existe.'
SIN_DELEGACIONES_ACTIVAS = (
    'No hay delegaciones activas: no se puede cubrir «todas» todavía.')
SIN_PERMISO_ALTA = (
    'Solo Administración, Coordinación y Delegación crean beneficios.')
DELEGADO_SOLO_SU_DELEGACION = (
    'Un Delegado solo cubre su propia delegación: no crea el beneficio para '
    'otra delegación ni para todas.')
SOLO_DELEGADO_HABILITA = (
    'Solo el Delegado de la delegación habilita la inscripción en el beneficio.')
COBERTURA_AJENA = 'El beneficio no pertenece a su delegación.'
SIN_HABILITACIONES = (
    'Debe indicar al menos un cargo o un Funcionario para habilitar.')
COBERTURA_NO_EXISTE = 'La cobertura del beneficio no existe.'


def crear_festividad(*, actor, alcance, nombre, anio, fecha_evento,
                     apertura_inscripcion, cierre_inscripcion, cupo=None,
                     activa=True):
    """Crea el beneficio y su cobertura en una sola escritura (BEN-01, BEN-02).

    ``alcance`` es obligatorio: una :class:`~organizacion.models.Delegacion` (o su
    identificador) para una sola delegación, o :data:`TODAS` para todas las
    activas. El alcance efectivo lo decide el rol de la cuenta vigente releída de
    la base, no el objeto recibido:

    * Administración y Coordinación: una delegación o todas las activas.
    * Delegación: siempre su propia delegación; otra o ``TODAS`` se rechaza.
    * Cualquier otro rol, o una cuenta inactiva, se rechaza.

    Devuelve la ``Festividad`` creada; sus filas de cobertura ya existen, también
    cuando el alcance fue :data:`TODAS`. Los rechazos de la festividad —ventana
    incoherente, nombre repetido, cupo inválido— y los de la cobertura —delegación
    inactiva— deshacen la transacción completa.
    """
    from .models import CoberturaDelegacion, Festividad

    vigente = _vigente(actor)
    if vigente is None:
        raise PermissionDenied(SIN_PERMISO_ALTA)
    delegaciones, todas = _delegaciones_del_alcance(vigente, alcance)
    with transaction.atomic():
        festividad = Festividad.objects.create(
            nombre=nombre, anio=anio, fecha_evento=fecha_evento,
            apertura_inscripcion=apertura_inscripcion,
            cierre_inscripcion=cierre_inscripcion, cupo=cupo, activa=activa)
        for delegacion in delegaciones:
            cobertura = CoberturaDelegacion.objects.create(
                festividad=festividad, delegacion=delegacion)
            _registrar_cobertura(cobertura, actor=vigente)
        _registrar_alta(festividad, vigente=vigente,
                        delegaciones=delegaciones, todas=todas)
        return festividad


def agregar_habilitaciones(cobertura, *, actor, cargos=(), funcionarios=()):
    """Suma cargos y Funcionarios habilitados en la cobertura (BEN-03, CA-02).

    Solo el Delegado de la delegación de la cobertura. ``cargos`` y
    ``funcionarios`` se aceptan juntos porque la autorización es la unión de las
    dos fuentes: habilitar un cargo y habilitar a una persona que ya está
    alcanzada por ese cargo no es un duplicado ni se rechaza. Repetir la misma
    habilitación —mismo cargo o misma persona en la misma cobertura— sí se
    rechaza, porque ese par ya es una fila única.

    Devuelve las habilitaciones creadas, en el orden pedido. Todo ocurre en una
    transacción: si una fila se rechaza, no queda ninguna de las demás.
    """
    from .models import CoberturaDelegacion, HabilitacionCargo, HabilitacionFuncionario

    vigente = _vigente(actor)
    if (vigente is None or not vigente.is_active
            or vigente.rol != Rol.DELEGADO):
        raise PermissionDenied(SOLO_DELEGADO_HABILITA)
    cargos = tuple(cargos)
    funcionarios = tuple(funcionarios)
    if not cargos and not funcionarios:
        raise ValidationError(SIN_HABILITACIONES)
    with transaction.atomic():
        guardada = _cobertura_vigente(cobertura)
        if not guardada.delegacion.activa:
            raise PermissionDenied(SOLO_DELEGADO_HABILITA)
        if vigente.delegacion_id != guardada.delegacion_id:
            raise PermissionDenied(COBERTURA_AJENA)
        creadas = [
            HabilitacionCargo.objects.create(cobertura=guardada, cargo=cargo)
            for cargo in cargos
        ]
        creadas.extend(
            HabilitacionFuncionario.objects.create(
                cobertura=guardada, funcionario=funcionario)
            for funcionario in funcionarios
        )
        for habilitacion in creadas:
            _registrar_habilitacion(habilitacion, actor=vigente)
        return creadas


def funcionarios_habilitados(cobertura):
    """Funcionarios activos que hoy pueden inscribir en la cobertura (CA-02).

    Es la unión de las dos fuentes: los Funcionarios activos de la delegación
    cuyo cargo está habilitado y los habilitados uno a uno. Quien coincide por
    ambas vías aparece **una sola vez**, y una cuenta inactiva o de otra
    delegación no aparece aunque su habilitación histórica se conserve.
    """
    guardada = _cobertura_vigente(cobertura, faltante=None)
    if guardada is None or not guardada.delegacion.activa:
        return Usuario.objects.none()
    return (Usuario.objects.filter(
        is_active=True, rol=Rol.FUNCIONARIO,
        delegacion_id=guardada.delegacion_id,
    ).filter(
        Q(cargo__habilitaciones_beneficios__cobertura_id=guardada.pk)
        | Q(habilitaciones_beneficios__cobertura_id=guardada.pk)
    ).distinct().order_by('first_name', 'last_name', 'pk'))


def _vigente(actor):
    """Cuenta del actor releída de la base, nunca la de la sesión.

    Es el mismo patrón de ``beneficios.cierres``: el rol y la delegación que
    autorizan la escritura salen de la fila vigente.
    """
    return (Usuario.objects.select_related('delegacion')
            .filter(pk=getattr(actor, 'pk', None)).first())


def _delegaciones_del_alcance(vigente, alcance):
    """Delegaciones que cubrirá el alta, según el rol de la cuenta vigente.

    Devuelve la lista de delegaciones y si el alcance pedido fue :data:`TODAS`.
    Una delegación inactiva no se rechaza aquí: la rechaza
    ``CoberturaDelegacion.clean()`` dentro de la misma transacción, para no
    duplicar la regla del modelo.
    """
    if not vigente.is_active or vigente.rol not in ROLES_QUE_CREAN:
        raise PermissionDenied(SIN_PERMISO_ALTA)
    if vigente.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        if _es_todas(alcance):
            delegaciones = list(
                Delegacion.objects.filter(activa=True).order_by('pk'))
            if not delegaciones:
                raise ValidationError(SIN_DELEGACIONES_ACTIVAS)
            return delegaciones, True
        return [_delegacion(alcance)], False
    if vigente.delegacion_id is None or _es_todas(alcance):
        raise PermissionDenied(DELEGADO_SOLO_SU_DELEGACION)
    delegacion = _delegacion(alcance)
    if delegacion.pk != vigente.delegacion_id:
        raise PermissionDenied(DELEGADO_SOLO_SU_DELEGACION)
    return [delegacion], False


def _es_todas(alcance):
    """True solo para el centinela :data:`TODAS`, no para una delegación."""
    return isinstance(alcance, str) and alcance == TODAS


def _delegacion(alcance):
    """Delegación del alcance explícito, releída de la base.

    Un valor que no es una delegación ni un identificador entero se trata como
    alcance ausente: el alta nunca elige una delegación por su cuenta.
    """
    identificador = getattr(alcance, 'pk', alcance)
    if not isinstance(identificador, int):
        raise ValidationError(SIN_ALCANCE)
    delegacion = Delegacion.objects.filter(pk=identificador).first()
    if delegacion is None:
        raise ValidationError(ALCANCE_NO_EXISTE)
    return delegacion


def _cobertura_vigente(cobertura, faltante=Http404):
    """Cobertura releída de la base; sin fila, ``faltante`` o ``None``."""
    from .models import CoberturaDelegacion

    guardada = (CoberturaDelegacion.objects.select_related('delegacion')
                .filter(pk=getattr(cobertura, 'pk', None)).first())
    if guardada is None and faltante is not None:
        raise faltante(COBERTURA_NO_EXISTE)
    return guardada


def _registrar_cobertura(cobertura, *, actor):
    """Auditoría del alta de cobertura: alcance por identificadores."""
    registrar_auditoria(
        cobertura, actor=actor, accion=RegistroAuditoria.Accion.CREACION,
        detalle={
            'origen': ORIGEN_AUDITORIA,
            'campos': ['festividad', 'delegacion'],
            'festividad': cobertura.festividad_id,
            'delegacion': cobertura.delegacion_id,
        })


def _registrar_alta(festividad, *, vigente, delegaciones, todas):
    """Auditoría del alta del beneficio, sin datos personales."""
    registrar_auditoria(
        festividad, actor=vigente, accion=RegistroAuditoria.Accion.CREACION,
        detalle={
            'origen': ORIGEN_AUDITORIA,
            'campos': ['nombre', 'anio', 'fecha_evento', 'apertura_inscripcion',
                       'cierre_inscripcion', 'cupo', 'activa'],
            'alcance': TODAS if todas else 'una',
            'delegaciones': [delegacion.pk for delegacion in delegaciones],
        })


def _registrar_habilitacion(habilitacion, *, actor):
    """Auditoría de la habilitación: cobertura y fuente por identificadores."""
    from .models import HabilitacionCargo

    if isinstance(habilitacion, HabilitacionCargo):
        fuente = {'cargo': habilitacion.cargo_id}
    else:
        fuente = {'funcionario': habilitacion.funcionario_id}
    registrar_auditoria(
        habilitacion, actor=actor, accion=RegistroAuditoria.Accion.CREACION,
        detalle={
            'origen': ORIGEN_AUDITORIA,
            'campos': ['cobertura', *fuente],
            'cobertura': habilitacion.cobertura_id,
            **fuente,
        })
