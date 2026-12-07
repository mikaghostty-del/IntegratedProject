"""Asignación y cierre de las inscripciones de una festividad (S1-S4, L1-L4).

El Delegado crea una asignación de cierre por festividad: el cargo es la
plantilla con la que se ofrecen los destinatarios y el Funcionario es una
persona explícita, porque el trabajo —y el punto que en fase dos se le
acreditará— es de esa persona y no de un cargo sin dueño (S1, L3). El
Funcionario asignado registra a los menores **solo** bajo su asignación abierta;
el alta directa de Administración, Coordinación y Delegación no cambia.

El cierre lo hace el Delegado y el sistema sube la actividad (S3): se crea
**una** ``actividades.Actividad`` a nombre del asignado, con su ``item``
compatible y una ``Evidencia`` **pendiente** cuyo texto es el resumen real de
las inscripciones cargadas bajo esa asignación. No se inventan contacto ni
teléfono del menor, no se copia ningún dato del menor y no se aprueba nada: la
revisión es la del flujo normal de actividades, que es la que decide.

Puntaje: la actividad del cierre se integra al flujo regular sin una fórmula
nueva. No tiene contacto ni teléfono del menor y no se inventan; esa ausencia solo
se exime para la constancia de un cierre ya registrado, comprobando en la base que
la asignación coincide en dueño, ítem y delegación (``Actividad.puntuables`` y
``Actividad.revisar_puntaje``). Aprobar la evidencia no puntúa: el Delegado decide
explícitamente y el aporte —una unidad— requiere la meta personal del asignado
para el ítem y el período. Sin meta propia no aporta, y la plantilla del cargo no
la reemplaza (T1, L2).

Concurrencia: crear una inscripción bajo la asignación y cerrarla compiten por
los mismos datos. El alta de la inscripción ya bloquea la festividad para el
cupo; el cierre pide el mismo bloqueo y después el de la asignación, de modo que
ambos ocurren en el mismo orden en las dos bases. En MySQL
``SELECT ... FOR UPDATE`` retiene el bloqueo de fila; en SQLite la escritura
neutra promueve la transacción a la única escritora y la contienda se informa
como conflicto, sin reintentar ni duplicar el cierre.

Período de evaluación (T4-A): el cierre exige un ``indicadores.Periodo`` abierto
que contenga la fecha del cierre, que es la misma que la revisión posterior
pide. Sin él se rechaza con el mensaje que ya usa el registro de actividades,
antes de crear la actividad, la evidencia o la auditoría, y la asignación queda
abierta. Las guardas normales de la revisión no se relajan: aprobar la evidencia
sigue exigiendo un período abierto para la fecha de la actividad.

Atomicidad entre base y almacenamiento (T4-B): la constancia se escribe antes de
su fila y el servicio anota el nombre exacto que creó. Si la base revierte el
cierre —también cuando falla la auditoría después de guardar el cierre— el
excepto borra solo ese archivo, después de que la transacción se deshaga. Los
archivos que ya existían no se tocan y un fallo al borrar no reemplaza el error
original. Límite conocido: la compensación cubre los fallos de esta transacción;
si ``cerrar`` corre dentro de una transacción externa que revierte después, el
archivo ya escrito no se puede reclamar desde aquí.
"""

import contextlib
import struct
import zlib

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import OperationalError, connection, transaction
from django.db.models import F
from django.http import Http404
from django.utils import timezone

from cuentas.validadores import Rol
from organizacion.models import RegistroAuditoria, registrar_auditoria

#: Marca de la auditoría del cierre, para distinguirla de una transición de estado.
ORIGEN_AUDITORIA = 'beneficios.cierre'

#: Rechazos del servicio. Son mensajes con el mismo tono del resto del módulo.
MENSAJE_SIN_ASIGNACION = (
    'No tiene una asignación de cierre abierta: el Delegado debe crearle una '
    'antes de inscribir menores.')
CIERRE_YA_REGISTRADO = 'El cierre de esta asignación ya fue registrado.'
CIERRE_NO_DISPONIBLE = (
    'La asignación de cierre ya fue registrada: no admite más inscripciones.')
ASIGNACION_NO_EXISTE = 'La asignación de cierre no existe.'
ASIGNACION_NO_CORRESPONDE = (
    'La asignación de cierre no corresponde a la festividad y la delegación de '
    'la inscripción.')
ASIGNACION_AJENA = 'La asignación de cierre pertenece a otra cuenta.'
#: Mismo mensaje que ``Actividad.clean()``: el cierre no inventa un texto nuevo
#: para la fecha sin período abierto.
SIN_PERIODO_ABIERTO = 'La fecha debe caer dentro de un período abierto.'
CONFLICTO = 'El cierre está siendo utilizado. Recargue antes de reintentar.'
SIN_SOPORTADO = 'La base de datos no admite el control de cierre requerido.'


def asignaciones_abiertas(usuario):
    """Asignaciones de cierre abiertas del Funcionario, para su alta (S2).

    Es el único universo de asignaciones que el formulario ofrece y que el
    servicio acepta: un identificador ajeno no se encuentra y se rechaza.
    """
    from .models import AsignacionCierre

    return (AsignacionCierre.objects.filter(
        funcionario_id=getattr(usuario, 'pk', None), cerrada_en__isnull=True)
        .select_related('festividad', 'delegacion', 'cargo', 'item')
        .order_by('-festividad__anio', 'festividad__nombre', 'pk'))


def crear_asignacion(*, actor, festividad, cargo, funcionario, item):
    """Crea la asignación de cierre; solo el Delegado de la delegación (S1).

    El actor se relee de la base y la asignación toma **su** delegación: el POST
    no puede cambiar el alcance de la cuenta que asigna. Las reglas del cargo, el
    Funcionario y el ítem viven en ``AsignacionCierre.clean()``, que se ejecuta al
    guardar; aquí no se duplican.
    """
    from .models import AsignacionCierre

    vigente = _vigente(actor)
    if (vigente is None or not vigente.is_active or vigente.rol != Rol.DELEGADO
            or vigente.delegacion_id is None):
        raise PermissionDenied(
            'Solo un Delegado activo crea asignaciones de cierre.')
    with transaction.atomic():
        asignacion = AsignacionCierre(
            festividad=festividad, delegacion=vigente.delegacion, cargo=cargo,
            funcionario=funcionario, item=item, creada_por=vigente)
        asignacion.save()
        registrar_auditoria(
            asignacion, actor=vigente, accion=RegistroAuditoria.Accion.CREACION,
            detalle={
                'origen': ORIGEN_AUDITORIA,
                'campos': ['festividad', 'delegacion', 'cargo', 'funcionario',
                           'item'],
                'funcionario': asignacion.funcionario_id,
                'item': asignacion.item_id,
            })
        return asignacion


def cerrar(asignacion, *, actor):
    """Cierra la asignación y crea su actividad pendiente (S2, S3).

    Devuelve la ``Actividad`` creada. Todo ocurre en una transacción: si algo se
    rechaza no queda la actividad, ni la evidencia, ni el cierre en la
    asignación, ni la auditoría; la constancia que este intento escribió en el
    almacenamiento se borra al deshacerse la transacción.

    Precondiciones: solo el Delegado de la delegación, una asignación abierta y
    un período de evaluación abierto que contenga la fecha del cierre. Un
    segundo cierre se rechaza con :data:`CIERRE_YA_REGISTRADO`; la actividad es
    única por asignación.
    """
    from .cupos import bloquear_festividad
    from .models import AsignacionCierre

    vigente = _vigente(actor)
    fecha = timezone.localdate()
    rastro = {'archivo': None}
    completado = False
    try:
        with transaction.atomic():
            festividad_id = (AsignacionCierre.objects
                             .filter(pk=getattr(asignacion, 'pk', None))
                             .values_list('festividad_id', flat=True).first())
            if festividad_id is None:
                raise Http404('La asignación de cierre no existe.')
            # Mismo orden que el alta de la inscripción: primero la festividad
            # (que además serializa el conteo) y después la asignación.
            bloquear_festividad(festividad_id)
            guardada = _bloquear(asignacion.pk)
            if guardada is None:
                raise Http404('La asignación de cierre no existe.')
            if (vigente is None or not vigente.is_active
                    or vigente.rol != Rol.DELEGADO
                    or vigente.delegacion_id != guardada.delegacion_id):
                raise PermissionDenied(
                    'Solo el Delegado de la delegación registra el cierre.')
            if guardada.cerrada_en is not None or guardada.actividad_id is not None:
                raise ValidationError(CIERRE_YA_REGISTRADO)
            if not _periodo_abierto(fecha):
                # Antes de crear nada: la evidencia no podría revisarse.
                raise ValidationError(SIN_PERIODO_ABIERTO)
            conteos = _conteos_bloqueados(guardada)
            actividad = _crear_actividad(guardada, conteos, fecha)
            _subir_constancia(actividad, guardada, conteos, rastro)
            guardada.actividad = actividad
            guardada.cerrada_en = timezone.now()
            guardada.cerrada_por = vigente
            guardada.save(update_fields=['actividad', 'cerrada_en', 'cerrada_por'])
            _registrar_cierre(guardada, actividad, conteos, actor=vigente)
        # La transacción ya se confirmó: el archivo es parte del cierre.
        completado = True
        return actividad
    except OperationalError as error:
        if 'locked' not in str(error).lower() and 'busy' not in str(error).lower():
            raise
        raise ValidationError(CONFLICTO) from error
    finally:
        # La base se deshizo; se borra exactamente la constancia de este intento.
        if not completado:
            _descartar_constancia(rastro['archivo'])


def asegurar_asignacion_abierta(inscripcion):
    """Comprueba, con la asignación bloqueada, que la inscripción puede crearse.

    Se llama dentro de la transacción del alta, después de que el cupo bloqueó la
    festividad. Una asignación cerrada por el cierre que ganó la carrera se
    rechaza aquí: la inscripción no queda ligada a un cierre ya registrado.
    """
    if inscripcion.asignacion_cierre_id is None:
        return None
    asignacion = _bloquear(inscripcion.asignacion_cierre_id)
    if asignacion is None:
        raise ValidationError({'asignacion_cierre': ASIGNACION_NO_EXISTE})
    if not asignacion.esta_abierta():
        raise ValidationError({'asignacion_cierre': CIERRE_NO_DISPONIBLE})
    if (asignacion.festividad_id != inscripcion.festividad_id
            or asignacion.delegacion_id != inscripcion.delegacion_id):
        raise ValidationError({'asignacion_cierre': ASIGNACION_NO_CORRESPONDE})
    if asignacion.funcionario_id != inscripcion.creado_por_id:
        raise ValidationError({'asignacion_cierre': ASIGNACION_AJENA})
    return asignacion


def texto_conteos(conteos):
    """Resumen legible y sin datos personales del cierre (S3, L3)."""
    return (f'Inscripciones registradas: {conteos["total"]} '
            f'(inscritas: {conteos["inscritas"]}, validadas: {conteos["validadas"]}, '
            f'entregadas: {conteos["entregadas"]}, anuladas: {conteos["anuladas"]}).')


def descripcion_cierre(asignacion, conteos):
    """Descripción de la actividad del cierre, sin datos del menor."""
    return (f'Cierre de inscripciones: {asignacion.festividad} · '
            f'{asignacion.delegacion}. {texto_conteos(conteos)}')


def observacion_cierre(asignacion, conteos):
    """Constancia de la evidencia pendiente, con el agregado real del cierre."""
    return (f'Cierre de inscripciones de {asignacion.festividad} · '
            f'{asignacion.delegacion}. {texto_conteos(conteos)} '
            'Constancia generada por el sistema al registrar el cierre; no '
            'incluye datos de menores.')


def constancia_png():
    """PNG mínimo de la constancia del cierre, sin depender de Pillow.

    ``Evidencia.archivo`` es una imagen obligatoria. La constancia acredita que el
    sistema subió la actividad del cierre, no una foto de la entrega: el respaldo
    real es el resumen agregado de la evidencia y la revisión del Delegado.
    """
    def trozo(tipo, datos):
        cuerpo = tipo + datos
        return (struct.pack('>I', len(datos)) + cuerpo
                + struct.pack('>I', zlib.crc32(cuerpo) & 0xFFFFFFFF))

    filas = b''.join(b'\x00' + b'\xb0\xb4\xbb' * 16 for _ in range(16))
    return (b'\x89PNG\r\n\x1a\n'
            + trozo(b'IHDR', struct.pack('>IIBBBBB', 16, 16, 8, 2, 0, 0, 0))
            + trozo(b'IDAT', zlib.compress(filas))
            + trozo(b'IEND', b''))


def _vigente(actor):
    """Cuenta del actor releída de la base, nunca la de la sesión."""
    from cuentas.models import Usuario

    return (Usuario.objects.select_related('delegacion')
            .filter(pk=getattr(actor, 'pk', None)).first())


def _bloquear(pk):
    """Bloquea la asignación y devuelve su fila vigente, dentro de la transacción.

    Reutiliza el patrón de :func:`beneficios.cupos.bloquear_festividad`: en SQLite
    una escritura neutra promueve la transacción a la única escritora; en MySQL se
    usa ``SELECT ... FOR UPDATE``, que además es una lectura de la última versión
    confirmada.
    """
    from .models import AsignacionCierre

    if connection.vendor == 'sqlite':
        AsignacionCierre.objects.filter(pk=pk).update(creada_en=F('creada_en'))
        return AsignacionCierre.objects.filter(pk=pk).first()
    if connection.features.has_select_for_update:
        return AsignacionCierre.objects.select_for_update().filter(pk=pk).first()
    raise ValidationError(SIN_SOPORTADO)


def _conteos_bloqueados(asignacion):
    """Conteo bajo la asignación ya bloqueada.

    En MySQL el conteo se pide con ``SELECT ... FOR UPDATE`` porque la
    transacción fijó su instantánea de lectura antes de tomar el bloqueo: sin la
    lectura actual se podría omitir la inscripción de un alta que acaba de
    confirmarse. En SQLite la escritura neutra ya serializó la transacción.
    """
    from .models import Inscripcion

    consulta = Inscripcion.objects.filter(asignacion_cierre_id=asignacion.pk)
    if connection.vendor == 'sqlite':
        estados = list(consulta.values_list('estado', flat=True))
    else:
        estados = list(consulta.order_by().select_for_update()
                       .values_list('estado', flat=True))
    return _contar_estados(estados, Inscripcion.Estado)


def _contar_estados(estados, catalogo):
    """Cuenta los estados del catálogo y el total sobre la lista ya leída."""
    conteos = {
        'total': len(estados),
        'inscritas': 0, 'validadas': 0, 'entregadas': 0, 'anuladas': 0,
    }
    for clave, estado in (('inscritas', catalogo.INSCRITA),
                          ('validadas', catalogo.VALIDADA),
                          ('entregadas', catalogo.ENTREGADA),
                          ('anuladas', catalogo.ANULADA)):
        conteos[clave] = estados.count(estado)
    return conteos


def _periodo_abierto(fecha):
    """Período de evaluación abierto que contiene la fecha, igual que la revisión.

    Es la misma condición que exige ``Evidencia.aprobar`` y ``Actividad.clean``:
    la fecha de la actividad del cierre no cambia entre el cierre y la revisión.
    """
    from indicadores.models import Periodo

    return Periodo.objects.filter(
        abierto=True, fecha_inicio__lte=fecha, fecha_fin__gte=fecha).exists()


def _descartar_constancia(nombre):
    """Borra la constancia que este cierre escribió antes de que la base falle.

    Solo se toca el nombre anotado por :func:`_subir_constancia`: los archivos
    que ya existían en el almacenamiento no se borran. Se ejecuta después de que
    la transacción se deshaga y no reemplaza el error original: si el borrado
    falla, el archivo queda como límite conocido y el error de la base se
    propaga igual.
    """
    if not nombre:
        return
    with contextlib.suppress(Exception):
        default_storage.delete(nombre)


def _crear_actividad(asignacion, conteos, fecha):
    """Actividad del Funcionario asignado, sin contacto ni teléfono (S3).

    ``Actividad.save()`` aplica las reglas del registro: el ítem debe estar
    activo y corresponder al cargo y la delegación del funcionario. La fecha es
    la del cierre —la misma que el servicio comprobó contra un período abierto—
    y, como la actividad se marca con ``origen='beneficio'``, no consume el cupo
    diario: el punto lo decide la revisión, no la fecha. La falta de contacto y
    teléfono es la del cierre real: la revisión la exime solo por este vínculo.
    """
    from actividades.models import Actividad

    return Actividad.objects.create(
        funcionario=asignacion.funcionario,
        item=asignacion.item,
        fecha=fecha,
        descripcion=descripcion_cierre(asignacion, conteos),
        origen=Actividad.Origen.BENEFICIO,
    )


def _subir_constancia(actividad, asignacion, conteos, rastro):
    """Evidencia pendiente de la actividad del cierre, sin aprobación automática.

    El archivo se escribe primero y su nombre queda en ``rastro`` en cuanto
    existe: desde ese momento este servicio es su único dueño y lo borra si la
    transacción se deshace, también cuando la fila de la evidencia o la
    auditoría fallan después. La fila se crea con la evidencia ya pendiente y sin
    validador: nada se aprueba automáticamente.
    """
    from actividades.models import Evidencia

    evidencia = Evidencia(
        actividad=actividad,
        estado=Evidencia.Estado.PENDIENTE,
        observacion=observacion_cierre(asignacion, conteos))
    evidencia.archivo.save(
        f'cierre-{actividad.codigo}.png', ContentFile(constancia_png()),
        save=False)
    rastro['archivo'] = evidencia.archivo.name
    evidencia.save()
    return evidencia


def _registrar_cierre(asignacion, actividad, conteos, *, actor):
    """Auditoría del cierre con el mecanismo de la inscripción (RN-12).

    El detalle guarda identificadores y el agregado del cierre: nunca datos del
    menor.
    """
    registrar_auditoria(
        asignacion, actor=actor, accion=RegistroAuditoria.Accion.MODIFICACION,
        detalle={
            'origen': ORIGEN_AUDITORIA,
            'campos': ['cerrada_en', 'cerrada_por', 'actividad'],
            'actividad': actividad.codigo,
            'item': asignacion.item_id,
            'inscripciones': conteos['total'],
            'fecha_actividad': actividad.fecha.isoformat(),
        })
