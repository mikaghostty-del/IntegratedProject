"""Asignaciones trimestrales por funcionario: lectura acotada, guardado transaccional y
copia inicial desde la plantilla del período abierto (S1, S2, S3, S6, S7).

La meta por cargo (``MetaItem``) se conserva como plantilla compartida: es el punto de
partida de la copia inicial y no se modifica al ajustar las asignaciones personales.
Cada fila propia fija la cantidad exigida y la ponderación de un funcionario para un
ítem y un período; el avance se calculará en una unidad posterior con sus propios
registros aprobados, reutilizando los mismos atributos (``item``, ``item_id``,
``objetivo``, ``peso``) que ya usa ``agenda.cumplimiento.calcular_filas``.

Este módulo expone la API pública que usará la pantalla: consulta agrupada por
funcionario y período, guardado del conjunto completo de un período abierto y copia
explícita de la plantilla. Todas las consultas se acotan al cargo y la delegación
vigentes del funcionario: un traslado conserva el historial anterior sin exponerlo, sin
borrarlo y sin consumir el presupuesto de ponderación. No crea señales ni escribe en
otros modelos.
"""
from collections import defaultdict
from types import SimpleNamespace

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F

from actividades.selectores import funcionarios_asignables, items_asignables
from cuentas.grupos import tiene_capacidad
from cuentas.models import Usuario
from cuentas.servicios import _identidad_serializada
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion

from .models import AsignacionMetaFuncionario, MetaItem, Periodo
from .ponderaciones import actor_de_metas

CIEN = 100
MENSAJE_CAPACIDAD = 'El perfil no tiene permiso para esta operación.'
MENSAJE_FUNCIONARIO = 'El funcionario debe estar activo y pertenecer a su delegación.'
MENSAJE_ITEMS = 'Hay ítems inexistentes, inactivos o de otro cargo.'
MENSAJE_PERIODO = 'El período está cerrado: no se pueden cambiar asignaciones.'
MENSAJE_CARGO = 'El cargo debe estar activo para asignar metas individuales.'
MENSAJE_ASIGNACION_VACIA = '«{nombre}» ya tiene meta en este período: no se puede dejar vacía.'


def _filas_vigentes(clave_funcionario, clave_periodo):
    """Filas del funcionario en el período, solo del cargo y delegación vigentes.

    Los ``F`` se resuelven contra la fila actual del usuario en la base: una instancia
    leída antes de un traslado no amplía el alcance. Las filas de un cargo o delegación
    anteriores se conservan como historial, no consumen el presupuesto de ponderación y
    no bloquean la copia ni el guardado del alcance nuevo.
    """
    return AsignacionMetaFuncionario.objects.filter(
        funcionario_id=clave_funcionario, periodo_id=clave_periodo,
        item__cargo_id=F('funcionario__cargo_id'),
        item__delegacion_id=F('funcionario__delegacion_id'))


def asignaciones_de(funcionario, periodo):
    """Filas vigentes del funcionario en el período, en orden de ítem (lectura agrupada)."""
    clave_funcionario, clave_periodo = _clave(funcionario), _clave(periodo)
    if clave_funcionario is None or clave_periodo is None:
        return AsignacionMetaFuncionario.objects.none()
    return (_filas_vigentes(clave_funcionario, clave_periodo)
            .select_related('item', 'funcionario', 'periodo')
            .order_by('item__nombre', 'item_id'))


def mapa_asignaciones(funcionario, periodo):
    """Las filas del funcionario indexadas por ítem, para armar una tabla por fila."""
    return {asignacion.item_id: asignacion for asignacion in asignaciones_de(funcionario, periodo)}


def leer_asignaciones(actor, funcionario, periodo, delegacion=None):
    """Lectura acotada: el Funcionario solo lo propio, el Delegado su delegación activa
    y el Administrador la delegación elegida (o cualquiera si no elige una). Las filas
    devueltas son las del cargo y delegación vigentes del funcionario.

    El alcance autorizado se exige dentro del QuerySet devuelto, no solo antes de
    devolverlo: la consulta vuelve a comprobar que el destinatario siga perteneciendo al
    alcance autorizado. Así una lectura diferida después de un traslado no expone las
    filas del alcance nuevo a quien fue autorizado para el anterior.
    """
    vigente = _actor_lectura(actor)
    clave = _clave(funcionario)
    if vigente.rol == Rol.FUNCIONARIO:
        if clave != vigente.pk:
            raise PermissionDenied(MENSAJE_CAPACIDAD)
        alcance = {'funcionario_id': vigente.pk}
    elif vigente.rol == Rol.DELEGADO:
        autorizados = funcionarios_asignables(_alcance(actor_de_metas(vigente)))
        if not autorizados.filter(pk=clave).exists():
            raise PermissionDenied(MENSAJE_CAPACIDAD)
        alcance = {'funcionario__in': autorizados}
    elif vigente.rol == Rol.ADMINISTRADOR:
        consulta = Usuario.objects.filter(pk=clave, is_active=True, rol=Rol.FUNCIONARIO)
        if _clave(delegacion) is not None:
            consulta = consulta.filter(delegacion_id=_clave(delegacion))
        if consulta.first() is None:
            raise PermissionDenied(MENSAJE_CAPACIDAD)
        alcance = {'funcionario__in': consulta}
    else:
        raise PermissionDenied(MENSAJE_CAPACIDAD)
    return asignaciones_de(funcionario, _periodo_existente(periodo)).filter(**alcance)


@transaction.atomic
def guardar_asignaciones(actor, funcionario, periodo, valores, delegacion=None):
    """Guarda el conjunto completo de un funcionario en un período abierto.

    ``valores`` es ``{item_id: (peso, cantidad)}``: el peso entre 1 y 100 y la cantidad
    exigida mayor que cero, sin repartir entre compañeros. Los pesos entregados más los
    pesos fijos de los ítems inactivos que ya tienen asignación deben sumar exactamente
    100 %. Se valida primero el envío completo y recién después se escribe todo junto y
    se valida el estado final, de modo que redistribuir 40/60 a 70/30 no produzca un
    exceso transitorio. Cualquier error revierte la transacción completa.
    """
    normalizados = _valores(valores)
    with _identidad_serializada(actor) as vigente:
        if not tiene_capacidad(vigente, 'indicadores'):
            raise PermissionDenied(MENSAJE_CAPACIDAD)
        alcance = _alcance(actor_de_metas(vigente, _delegacion_elegida(delegacion)))
        objetivo = _funcionario_en_alcance(alcance, funcionario)
        if objetivo.cargo_id not in _cargos_activos():
            raise ValidationError(MENSAJE_CARGO)
        periodo = _periodo_abierto(periodo)
        items = {item.pk: item for item in items_asignables(alcance)
                 .filter(cargo_id=objetivo.cargo_id).select_for_update()}
        existentes = {asignacion.item_id: asignacion
                      for asignacion in _filas_vigentes(objetivo.pk, periodo.pk)
                      .select_for_update().select_related('item')}
        _revisar_conjunto(normalizados, items, existentes)
        guardadas = []
        for item_id, (peso, cantidad) in normalizados.items():
            asignacion = existentes.get(item_id)
            if asignacion is None:
                asignacion = AsignacionMetaFuncionario(
                    funcionario=objetivo, item=items[item_id], periodo=periodo)
            asignacion.peso, asignacion.objetivo = peso, cantidad
            asignacion.actualizado_por = vigente
            asignacion.clean_fields()
            asignacion.save()
            guardadas.append(asignacion)
        # Con el estado final ya guardado, redistribuir 40/60 a 70/30 no da falsos excesos.
        for asignacion in guardadas:
            asignacion.full_clean()
        return guardadas


@transaction.atomic
def copiar_asignaciones_iniciales(actor, periodo=None, delegacion=None):
    """Copia la plantilla del período abierto a cada funcionario compatible sin filas propias.

    Es una acción explícita y aditiva: copia la cantidad y la ponderación tal cual, sin
    repartirlas entre compañeros, y conserva los pesos fijos de ítems inactivos que la
    plantilla mantiene. Nunca copia a períodos cerrados ni a otro cargo o delegación.
    Volver a ejecutarla no duplica filas ni sobrescribe ajustes, y las ediciones
    posteriores de la plantilla no se sincronizan solas. Las filas creadas no atribuyen
    autor humano: el autor aparece recién cuando alguien guarda valores concretos.
    """
    with _identidad_serializada(actor) as vigente:
        if not tiene_capacidad(vigente, 'indicadores'):
            raise PermissionDenied(MENSAJE_CAPACIDAD)
        alcance = _alcance(actor_de_metas(vigente, _delegacion_elegida(delegacion)))
        if periodo is None:
            abiertos = list(Periodo.objects.select_for_update().filter(abierto=True)[:2])
            if len(abiertos) != 1:
                raise ValidationError(
                    'Debe haber un único período abierto para copiar la plantilla.')
            periodo = abiertos[0]
        else:
            periodo = _periodo_abierto(periodo)
        plantillas = defaultdict(list)
        for meta in (MetaItem.objects.select_for_update()
                     .filter(periodo=periodo, item__delegacion_id=alcance.delegacion_id)
                     .select_related('item').order_by('item_id')):
            plantillas[meta.item.cargo_id].append(meta)
        creadas = []
        cargos_activos = _cargos_activos()  # no se asignan metas de un catálogo inactivo
        for persona in funcionarios_asignables(alcance).select_for_update().order_by('pk'):
            metas = plantillas.get(persona.cargo_id)
            if not metas or persona.cargo_id not in cargos_activos:
                continue
            if _filas_vigentes(persona.pk, periodo.pk).exists():
                continue  # la copia inicial es una sola vez por funcionario y período vigentes
            filas = []
            for meta in metas:
                fila, _ = AsignacionMetaFuncionario.objects.get_or_create(
                    funcionario=persona, item=meta.item, periodo=periodo,
                    defaults={'objetivo': meta.objetivo, 'peso': meta.peso})
                filas.append(fila)
            for fila in filas:
                fila.full_clean()  # la plantilla de un cargo no puede superar 100 %
            creadas.extend(filas)
        return creadas


def _clave(valor):
    """Identificador confiable: pk de una instancia o un entero positivo; nunca texto."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    pk = getattr(valor, 'pk', None)
    return pk if isinstance(pk, int) and not isinstance(pk, bool) and pk > 0 else None


def _alcance(delegacion):
    """Alcance mínimo para reutilizar los helpers públicos de ítems y funcionarios."""
    return SimpleNamespace(delegacion_id=delegacion.pk)


def _cargos_activos():
    """Los cargos inactivos conservan su historial, pero no reciben metas nuevas."""
    return set(Cargo.objects.filter(activo=True).values_list('pk', flat=True))


def _actor_lectura(actor):
    if not getattr(actor, 'is_authenticated', False) or not getattr(actor, 'pk', None):
        raise PermissionDenied('La cuenta no está autorizada.')
    vigente = Usuario.objects.filter(pk=actor.pk, is_active=True).first()
    if vigente is None:
        raise PermissionDenied('La cuenta no está autorizada.')
    return vigente


def _delegacion_elegida(delegacion):
    clave = _clave(delegacion)
    if clave is None:
        return None
    elegida = Delegacion.objects.select_for_update().filter(pk=clave).first()
    if elegida is None or not elegida.activa:
        raise ValidationError('Elija una delegación activa.')
    return elegida


def _funcionario_en_alcance(alcance, funcionario):
    objetivo = (funcionarios_asignables(alcance).select_for_update()
                .filter(pk=_clave(funcionario)).first())
    if objetivo is None:
        raise ValidationError({'funcionario': MENSAJE_FUNCIONARIO})
    return objetivo


def _periodo_existente(periodo):
    objetivo = Periodo.objects.filter(pk=_clave(periodo)).first()
    if objetivo is None:
        raise ValidationError('Seleccione un período válido.')
    return objetivo


def _periodo_abierto(periodo):
    objetivo = Periodo.objects.select_for_update().filter(pk=_clave(periodo)).first()
    if objetivo is None or not objetivo.abierto:
        raise ValidationError(MENSAJE_PERIODO)
    return objetivo


def _valores(valores):
    """Valida la forma del conjunto enviado antes de leer o escribir nada."""
    if not isinstance(valores, dict) or not valores:
        raise ValidationError('Asigne al menos un ítem.')
    normalizados = {}
    for clave, par in valores.items():
        if (not isinstance(clave, int) or isinstance(clave, bool) or clave < 1
                or not isinstance(par, (tuple, list)) or len(par) != 2):
            raise ValidationError(MENSAJE_ITEMS)
        peso, cantidad = par
        if any(not isinstance(valor, int) or isinstance(valor, bool)
               for valor in (peso, cantidad)):
            raise ValidationError('Envíe la ponderación y la cantidad de cada ítem.')
        if not 1 <= peso <= CIEN:
            raise ValidationError('El peso debe estar entre 1 y 100.')
        if cantidad < 1:
            raise ValidationError('La cantidad exigida debe ser un número entero positivo.')
        normalizados[clave] = (peso, cantidad)
    return normalizados


def _revisar_conjunto(normalizados, items, existentes):
    """Rechaza ítems ajenos, asignaciones que se intentan borrar y sumas distintas de 100."""
    if set(normalizados) - set(items):
        raise ValidationError(MENSAJE_ITEMS)
    for item_id, asignacion in existentes.items():
        if asignacion.item.activo and item_id not in normalizados:
            raise ValidationError(MENSAJE_ASIGNACION_VACIA.format(nombre=asignacion.item.nombre))
    peso_total = sum(asignacion.peso for asignacion in existentes.values()
                     if not asignacion.item.activo)
    peso_total += sum(peso for peso, _ in normalizados.values())
    if peso_total != CIEN:
        raise ValidationError(
            f'Los ponderadores deben sumar exactamente 100 % (ahora suman {peso_total} %).')
