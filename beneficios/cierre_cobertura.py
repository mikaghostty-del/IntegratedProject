"""Cierre manual de una cobertura y sus actividades por Funcionario autor (S4-S6).

El Delegado de la delegación cierra la inscripción del beneficio en **su**
cobertura (BEN-05, CA-04): desde ese momento el alta por cobertura rechaza
nuevas inscripciones y el resto de las delegaciones no cambia. El cierre es
manual y no consulta entregas ni validaciones; la ventana que termina no crea
actividades por sí sola.

Una sola escritura produce el resultado completo: la fila de
:class:`~beneficios.models.CierreCobertura`, una
``actividades.Actividad`` con su ``Evidencia`` pendiente por cada Funcionario
autor y la fila :class:`~beneficios.models.CierreCoberturaFuncionario` que une
autor, ítem y actividad. Ocho de diez altas del mismo autor derivan **una**
actividad: lo que se acredita es el cierre de su trabajo, no cada menor
(CA-05). Las altas directas de Administración, Coordinación y Delegación quedan
en el registro y el cupo, pero no derivan actividad porque su autor no es
Funcionario (CA-05); una cobertura sin Funcionarios autores también se cierra,
sin actividades.

El ítem lo elige el Delegado al cerrar, **uno por cada cargo participante**
(S6): el cierre no adivina la meta del funcionario ni comparte una bolsa por
cargo. La selección se comprueba en este servicio —el ítem existe, está activo y
es del cargo y la delegación de la cobertura— y también la fila del autor la
revalida en el modelo. Si un autor Funcionario ya no puede tener actividad
—cuenta inactiva, sin cargo o trasladada de delegación— el cierre se rechaza en
vez de inventar un vínculo: no hay actividad para un autor que no corresponde y
no se cierra a medias.

Concurrencia: el cierre pide primero :func:`beneficios.cupos.bloquear_festividad`
—el mismo bloqueo que el alta por cobertura de T3— y después la cobertura. Con la
festividad bloqueada lee autores e inscripciones, valida la selección y escribe.
El alta por cobertura comprueba el cierre dentro de esa misma transacción, así
que ninguna inscripción se cuela entre la lectura y el cierre confirmado. En
MySQL ``SELECT ... FOR UPDATE`` retiene el bloqueo de fila; en SQLite la
escritura neutra promueve la transacción a la única escritora y la contienda se
informa como conflicto, sin reintentar.

Atomicidad con el almacenamiento: la constancia de cada actividad se escribe
antes de su fila y el servicio anota el nombre exacto que creó. Si la
transacción se deshace —también cuando falla una actividad posterior o la
auditoría— el ``finally`` borra solo esos archivos, después de que la base se
deshaga. Los archivos que ya existían no se tocan y un fallo al borrar no
reemplaza el error original.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, OperationalError, connection, transaction
from django.db.models import F
from django.http import Http404
from django.utils import timezone

from cuentas.validadores import Rol
from organizacion.models import RegistroAuditoria, registrar_auditoria

from .cierres import (CONFLICTO, SIN_PERIODO_ABIERTO, SIN_SOPORTADO,
                      _descartar_constancia, constancia_png, texto_conteos)

#: Marca de la auditoría del cierre por cobertura.
ORIGEN_AUDITORIA = 'beneficios.cierre_cobertura'

#: Rechazos del servicio, con el mismo tono que el resto de Beneficios.
SIN_PERMISO_CIERRE = 'Solo el Delegado activo de la delegación registra el cierre.'
COBERTURA_AJENA = 'El cierre de la cobertura pertenece a otra delegación.'
COBERTURA_NO_EXISTE = 'La cobertura del beneficio no existe.'
CIERRE_YA_REGISTRADO = 'El cierre de esta cobertura ya fue registrado.'
SIN_ITEM_PARA_CARGO = 'Debe elegir un ítem para cada cargo participante.'
ITEM_NO_CORRESPONDE = (
    'El ítem elegido no corresponde al cargo y la delegación del cierre.')
SELECCION_NO_NECESARIA = (
    'El cierre no requiere un ítem para un cargo sin participantes.')
AUTOR_NO_DISPONIBLE = (
    'Una cuenta que inscribió ya no es un Funcionario activo con cargo en la '
    'delegación: no se puede generar su actividad.')


def autores(cobertura):
    """Cuentas que registraron al menos una inscripción en la cobertura (CA-05).

    Es todo autor del registro, sea Funcionario o no: la pantalla muestra el
    trabajo completo y solo los Funcionarios derivan actividad. El conjunto sale
    de la cobertura explícita de cada inscripción, no de la delegación: una fila
    histórica sin cobertura no pertenece a este cierre.
    """
    from cuentas.models import Usuario

    return (Usuario.objects.filter(
        inscripciones_beneficios_creadas__cobertura_id=getattr(cobertura, 'pk', None))
        .distinct().order_by('first_name', 'last_name', 'pk'))


def cargos_participantes(cobertura):
    """Cargos para los que el Delegado debe elegir un ítem al cerrar (S6).

    Es el cargo vigente de cada autor que inscribió como Funcionario y hoy puede
    tener actividad. El rol se lee de la constancia del alta —``autor_rol``—, no
    del rol actual: una cuenta que inscribió como Funcionario y después cambió de
    rol no se ofrece, y el cierre la rechaza con :data:`AUTOR_NO_DISPONIBLE` si
    su actividad ya no se puede crear en vez de pedir un ítem que no se usaría.
    """
    autores_con_rol = _autores_con_rol(_inscripciones_de(cobertura))
    cargos = {
        autor.cargo
        for autor, rol in autores_con_rol
        if (rol == Rol.FUNCIONARIO and autor.is_active
            and autor.rol == Rol.FUNCIONARIO and autor.cargo_id is not None
            and autor.delegacion_id == getattr(cobertura, 'delegacion_id', None))
    }
    return sorted(cargos, key=lambda cargo: (cargo.nombre, cargo.pk))


def items_compatibles(cobertura, cargo):
    """Ítems que el cierre puede usar para ese cargo y esa delegación (S6)."""
    from indicadores.models import Item

    return (Item.objects.filter(
        activo=True, cargo_id=getattr(cargo, 'pk', cargo),
        delegacion_id=getattr(cobertura, 'delegacion_id', None))
        .order_by('nombre', 'pk'))


def inscripciones_de(cobertura):
    """Inscripciones vinculadas explícitamente con la cobertura."""
    from .models import Inscripcion

    return Inscripcion.objects.filter(cobertura_id=getattr(cobertura, 'pk', None))


def _inscripciones_de(cobertura):
    """Inscripciones de la cobertura con su autor y cargo ya cargados."""
    return (inscripciones_de(cobertura)
            .select_related('creado_por', 'creado_por__cargo')
            .order_by('creado_en', 'pk'))


def _autores_con_rol(inscripciones):
    """Autor y rol **de su alta** —constancia— para decidir la actividad (S4).

    ``autor_rol`` se escribió al registrar; una fila histórica sin él usa el rol
    actual, que es la única lectura posible. Si un autor inscribió alguna vez
    como Funcionario, su trabajo derivó actividad aunque otra alta suya fuera
    administrativa: se conserva una sola actividad por autor.
    """
    autores_por_cuenta = {}
    for inscripcion in inscripciones:
        autor = inscripcion.creado_por
        rol = inscripcion.autor_rol or autor.rol
        previo = autores_por_cuenta.get(autor.pk)
        if previo is None or (rol == Rol.FUNCIONARIO
                              and previo[1] != Rol.FUNCIONARIO):
            autores_por_cuenta[autor.pk] = (autor, rol)
    return sorted(autores_por_cuenta.values(),
                  key=lambda par: (par[0].first_name, par[0].last_name, par[0].pk))


def cierre_de(cobertura):
    """Cierre ya registrado de la cobertura, o ``None`` si sigue abierta."""
    from .models import CierreCobertura

    return (CierreCobertura.objects
            .select_related('cerrado_por', 'cobertura', 'cobertura__festividad',
                            'cobertura__delegacion')
            .filter(cobertura_id=getattr(cobertura, 'pk', None)).first())


def cerrar(cobertura, *, actor, items=None):
    """Cierra la cobertura y sube una actividad por Funcionario autor (S4, S6).

    ``items`` es la selección del Delegado, con el cargo como clave y el ítem
    como valor (acepta ambas cosas como objetos o identificadores). Debe elegir
    exactamente un ítem compatible por cada cargo participante; la selección se
    valida aquí, antes de escribir, y un rechazo no deja cierre, actividad ni
    archivo.

    Devuelve el :class:`~beneficios.models.CierreCobertura` creado. Un segundo
    cierre se rechaza con :data:`CIERRE_YA_REGISTRADO`: la cobertura tiene un
    solo cierre y cada autor una sola actividad.
    """
    from .models import CierreCobertura, CierreCoberturaFuncionario

    vigente = _vigente(actor)
    fecha = timezone.localdate()
    rastro = []
    completado = False
    try:
        with transaction.atomic():
            festividad_id = _festividad_de(cobertura)
            if festividad_id is None:
                raise Http404(COBERTURA_NO_EXISTE)
            # Mismo orden que el alta por cobertura: primero la festividad (que
            # serializa altas y cierres) y después la cobertura.
            bloquear_festividad(festividad_id)
            guardada = _bloquear_cobertura(getattr(cobertura, 'pk', None))
            if guardada is None:
                raise Http404(COBERTURA_NO_EXISTE)
            if (vigente is None or not vigente.is_active
                    or vigente.rol != Rol.DELEGADO):
                raise PermissionDenied(SIN_PERMISO_CIERRE)
            if vigente.delegacion_id != guardada.delegacion_id:
                raise PermissionDenied(COBERTURA_AJENA)
            if _cierre_registrado(guardada) is not None:
                raise ValidationError(CIERRE_YA_REGISTRADO)
            inscripciones = _inscripciones_bloqueadas(guardada)
            conteos = _conteos(inscripciones)
            plan = _plan(guardada, inscripciones)
            seleccion = _seleccion(guardada, plan, items)
            if plan and not _periodo_abierto(fecha):
                # La evidencia no podría revisarse en un período cerrado.
                raise ValidationError(SIN_PERIODO_ABIERTO)
            try:
                cierre = CierreCobertura.objects.create(
                    cobertura=guardada, cerrado_por=vigente,
                    cerrado_en=timezone.now())
            except IntegrityError as error:
                # La base es la última garantía de un cierre por cobertura.
                raise ValidationError(CIERRE_YA_REGISTRADO) from error
            filas = []
            for autor, cargo in plan:
                actividad = _crear_actividad(
                    guardada, autor, seleccion[cargo.pk], conteos, fecha)
                _subir_constancia(actividad, guardada, conteos, rastro)
                filas.append(CierreCoberturaFuncionario.objects.create(
                    cierre=cierre, funcionario=autor,
                    item=seleccion[cargo.pk], actividad=actividad))
            _registrar_cierre(cierre, guardada, filas, conteos, actor=vigente)
        completado = True
        return cierre
    except OperationalError as error:
        if 'locked' not in str(error).lower() and 'busy' not in str(error).lower():
            raise
        raise ValidationError(CONFLICTO) from error
    finally:
        if not completado:
            for nombre in rastro:
                _descartar_constancia(nombre)


def descripcion_cierre(cobertura, conteos):
    """Descripción de la actividad del cierre, sin datos del menor."""
    return (f'Cierre de inscripciones: {cobertura.festividad} · '
            f'{cobertura.delegacion}. {texto_conteos(conteos)}')


def observacion_cierre(cobertura, conteos):
    """Constancia de la evidencia pendiente, con el agregado real del cierre."""
    return (f'Cierre de inscripciones de {cobertura.festividad} · '
            f'{cobertura.delegacion}. {texto_conteos(conteos)} '
            'Constancia generada por el sistema al registrar el cierre; no '
            'incluye datos de menores.')


def _vigente(actor):
    """Cuenta del actor releída de la base, nunca la de la sesión."""
    from cuentas.models import Usuario

    return (Usuario.objects.select_related('delegacion')
            .filter(pk=getattr(actor, 'pk', None)).first())


def _festividad_de(cobertura):
    """Identificador de la festividad de la cobertura, leído de la base."""
    from .models import CoberturaDelegacion

    return (CoberturaDelegacion.objects
            .filter(pk=getattr(cobertura, 'pk', None))
            .values_list('festividad_id', flat=True).first())


def bloquear_festividad(festividad_id):
    """Bloqueo compartido de la festividad, reexportado desde ``beneficios.cupos``.

    Se importa aquí solo para que el cierre declare explícitamente que usa el
    mismo mecanismo y en el mismo orden que el alta por cobertura (T3).
    """
    from .cupos import bloquear_festividad as bloquear

    return bloquear(festividad_id)


def _bloquear_cobertura(pk):
    """Bloquea la cobertura y devuelve su fila vigente, dentro de la transacción."""
    from .models import CoberturaDelegacion

    consulta = CoberturaDelegacion.objects.select_related(
        'festividad', 'delegacion')
    if connection.vendor == 'sqlite':
        # Escritura neutra: promueve la transacción a la única escritora.
        CoberturaDelegacion.objects.filter(pk=pk).update(
            festividad=F('festividad'))
        return consulta.filter(pk=pk).first()
    if connection.features.has_select_for_update:
        return consulta.select_for_update().filter(pk=pk).first()
    raise ValidationError(SIN_SOPORTADO)


def _cierre_registrado(cobertura):
    """Cierre de la cobertura, leído de la última versión confirmada.

    En MySQL la instantánea de lectura de la transacción se fijó antes de tomar
    el bloqueo de la festividad, así que una lectura ordinaria podría no ver el
    cierre que acaba de confirmar la transacción que tenía el bloqueo. La
    lectura con bloqueo sí ve la última versión; en SQLite la escritura neutra
    de ``_bloquear_cobertura`` ya serializó la transacción.
    """
    from .models import CierreCobertura

    consulta = CierreCobertura.objects.filter(cobertura_id=cobertura.pk)
    if connection.vendor != 'sqlite' and connection.features.has_select_for_update:
        return consulta.select_for_update().first()
    return consulta.first()


def _inscripciones_bloqueadas(cobertura):
    """Inscripciones de la cobertura, leídas con la última versión confirmada.

    En MySQL el conteo se pide con ``SELECT ... FOR UPDATE`` porque la
    transacción fijó su instantánea de lectura antes del bloqueo: sin la lectura
    actual se podría omitir un alta que acaba de confirmarse. En SQLite la
    escritura neutra ya serializó la transacción.
    """
    from .models import Inscripcion

    consulta = (Inscripcion.objects.filter(cobertura_id=cobertura.pk)
                .select_related('creado_por', 'creado_por__cargo')
                .order_by('creado_en', 'pk'))
    if connection.vendor != 'sqlite':
        consulta = consulta.select_for_update()
    # No separar los IDs de la carga: una segunda consulta sin bloqueo
    # podría volver a una instantánea anterior al bloqueo de la festividad.
    return list(consulta)


def _conteos(inscripciones):
    """Conteo por estado y total, con el mismo texto que el cierre histórico."""
    from .models import Inscripcion

    estados = [inscripcion.estado for inscripcion in inscripciones]
    conteos = {
        'total': len(estados),
        'inscritas': 0, 'validadas': 0, 'entregadas': 0, 'anuladas': 0,
    }
    for clave, estado in (('inscritas', Inscripcion.Estado.INSCRITA),
                          ('validadas', Inscripcion.Estado.VALIDADA),
                          ('entregadas', Inscripcion.Estado.ENTREGADA),
                          ('anuladas', Inscripcion.Estado.ANULADA)):
        conteos[clave] = estados.count(estado)
    return conteos


def _plan(cobertura, inscripciones):
    """Una entrada ``(autor, cargo)`` por Funcionario autor, sin duplicados.

    El rol que decide es el de la constancia del alta (``autor_rol``), así que
    un cambio de rol posterior no reasigna el crédito. Una cuenta con otro rol
    queda fuera porque su alta no deriva actividad (CA-05). Un Funcionario que ya
    no puede tener la actividad —inactivo, sin cargo, de otra delegación o que
    dejó de ser Funcionario— se rechaza: no se inventa una actividad ni se
    atribuye a otra cuenta.
    """
    plan = []
    for autor, rol in _autores_con_rol(inscripciones):
        if rol != Rol.FUNCIONARIO:
            continue
        if (not autor.is_active or autor.rol != Rol.FUNCIONARIO
                or autor.cargo_id is None
                or autor.delegacion_id != cobertura.delegacion_id):
            raise ValidationError(AUTOR_NO_DISPONIBLE)
        plan.append((autor, autor.cargo))
    return plan


def _seleccion(cobertura, plan, items):
    """Selección exacta del Delegado: un ítem compatible por cargo (S6)."""
    from indicadores.models import Item

    necesarios = {cargo.pk: cargo for _, cargo in plan}
    pedidos = {}
    for clave, valor in (items or {}).items():
        cargo_id = getattr(clave, 'pk', clave)
        if not isinstance(cargo_id, int):
            raise ValidationError(ITEM_NO_CORRESPONDE)
        pedidos[cargo_id] = getattr(valor, 'pk', valor)
    if set(pedidos) - set(necesarios):
        raise ValidationError(SELECCION_NO_NECESARIA)
    if set(necesarios) - set(pedidos):
        raise ValidationError(SIN_ITEM_PARA_CARGO)
    seleccion = {}
    for cargo_id, item_id in pedidos.items():
        item = Item.objects.filter(pk=item_id).first()
        if (item is None or not item.activo or item.cargo_id != cargo_id
                or item.delegacion_id != cobertura.delegacion_id):
            raise ValidationError(ITEM_NO_CORRESPONDE)
        seleccion[cargo_id] = item
    return seleccion


def _periodo_abierto(fecha):
    """Período de evaluación abierto que contiene la fecha, igual que la revisión."""
    from indicadores.models import Periodo

    return Periodo.objects.filter(
        abierto=True, fecha_inicio__lte=fecha, fecha_fin__gte=fecha).exists()


def _crear_actividad(cobertura, autor, item, conteos, fecha):
    """Actividad del Funcionario autor, sin contacto ni teléfono ni datos del menor.

    ``Actividad.save()`` aplica las reglas del registro —ítem activo y del cargo
    y la delegación del funcionario— y la marca de origen ``beneficio`` evita
    consumir el cupo diario de actividades. La fecha es la del cierre, la misma
    que el servicio comprobó contra un período abierto.
    """
    from actividades.models import Actividad

    return Actividad.objects.create(
        funcionario=autor,
        item=item,
        fecha=fecha,
        descripcion=descripcion_cierre(cobertura, conteos),
        origen=Actividad.Origen.BENEFICIO,
    )


def _subir_constancia(actividad, cobertura, conteos, rastro):
    """Evidencia pendiente de la actividad, sin aprobación automática (CA-06)."""
    from actividades.models import Evidencia

    evidencia = Evidencia(
        actividad=actividad,
        estado=Evidencia.Estado.PENDIENTE,
        observacion=observacion_cierre(cobertura, conteos))
    evidencia.archivo.save(
        f'cierre-cobertura-{actividad.codigo}.png',
        ContentFile(constancia_png()), save=False)
    rastro.append(evidencia.archivo.name)
    evidencia.save()
    return evidencia


def _registrar_cierre(cierre, cobertura, filas, conteos, *, actor):
    """Auditoría del cierre con identificadores y agregados, nunca datos del menor."""
    registrar_auditoria(
        cierre, actor=actor, accion=RegistroAuditoria.Accion.CREACION,
        detalle={
            'origen': ORIGEN_AUDITORIA,
            'campos': ['cobertura', 'cerrado_por', 'cerrado_en'],
            'cobertura': cobertura.pk,
            'festividad': cobertura.festividad_id,
            'delegacion': cobertura.delegacion_id,
            'funcionarios': [fila.funcionario_id for fila in filas],
            'actividades': [fila.actividad.codigo for fila in filas],
            'inscripciones': conteos['total'],
        })
