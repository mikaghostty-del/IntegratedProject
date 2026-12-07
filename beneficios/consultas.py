"""Consulta del listado de inscripciones: filtros combinables y búsqueda (REQ-10, REQ-11).

Los filtros son festividad, delegación, estado y rango de edad, y se combinan
con la búsqueda por RUT normalizado o por nombre del menor. Un valor que no es
una opción reconocida —por ejemplo ``?estado=basura`` o ``?festividad=abc``— se
descarta y no restringe: la pantalla responde igual y no devuelve datos de un
filtro que no existe. Un identificador numérico que no corresponde a ningún
registro sí filtra, así que la pantalla queda sin resultados en vez de mostrar
los de otra festividad o delegación.

Con el flujo de cobertura encendido (``BENEFICIOS_FLUJO_DELEGACION``) las
opciones de los filtros se acotan a lo que de verdad tiene cobertura: un
beneficio histórico sin filas de cobertura no se ofrece, porque esas filas no se
infieren, y la delegación solo aparece si algún beneficio la cubre. Apagado, las
opciones son las de siempre: todas las festividades y las delegaciones del
alcance del rol.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import Q

from cuentas.validadores import Rol
from organizacion.models import Delegacion, Persona
from organizacion.personas import normalizar_busqueda
from organizacion.validadores import normalizar_rut

from .models import CoberturaDelegacion, Festividad, Inscripcion, RangoEdad

#: Parámetros del listado; el orden es el del formulario de filtros.
CAMPOS = ('q', 'festividad', 'delegacion', 'estado', 'rango_edad')


def leer_filtros(parametros):
    """Valores recibidos, normalizados como texto, para conservarlos en el formulario."""
    return {campo: (parametros.get(campo) or '').strip() for campo in CAMPOS}


def hay_filtros(filtros):
    """True si al menos un valor es un filtro reconocido y, por tanto, restringe.

    Un valor inválido no se informa como filtro aplicado: se conserva en el
    formulario para que el usuario lo corrija, pero no restringe los resultados.
    """
    return bool(filtros['q']
                or filtros['estado'] in Inscripcion.Estado.values
                or _identificador(filtros['festividad']) is not None
                or _identificador(filtros['delegacion']) is not None
                or _identificador(filtros['rango_edad']) is not None)


def filtrar(consulta, filtros):
    """Aplica los filtros reconocidos sobre la consulta ya acotada al alcance."""
    festividad = _identificador(filtros['festividad'])
    if festividad is not None:
        consulta = consulta.filter(festividad_id=festividad)
    delegacion = _identificador(filtros['delegacion'])
    if delegacion is not None:
        consulta = consulta.filter(delegacion_id=delegacion)
    if filtros['estado'] in Inscripcion.Estado.values:
        consulta = consulta.filter(estado=filtros['estado'])
    rango_edad = _identificador(filtros['rango_edad'])
    if rango_edad is not None:
        consulta = consulta.filter(rango_edad_id=rango_edad)
    if filtros['q']:
        consulta = consulta.filter(busqueda_de(filtros['q'], consulta))
    return consulta


def busqueda_de(texto, consulta):
    """Búsqueda por RUT normalizado o por nombre del menor, sin tildes ni mayúsculas.

    El RUT se compara en su forma canónica, así que ``12.345.678-5`` y
    ``12345678-5`` encuentran la misma inscripción. Un texto que no es un RUT
    válido no descarta la búsqueda: se intenta como nombre, porque el funcionario
    puede recordar solo parte del nombre del menor. Los nombres se comparan
    dentro del alcance visible, no en todo el maestro de personas.
    """
    busqueda = Q()
    try:
        rut = normalizar_rut(texto)
    except ValidationError:
        rut = ''
    if rut:
        busqueda |= Q(persona__rut=rut)
    termino = normalizar_busqueda(texto)
    if termino:
        personas = Persona.objects.filter(pk__in=consulta.values('persona_id'))
        busqueda |= Q(persona_id__in=[
            pk for pk, nombre in personas.values_list('pk', 'nombre')
            if termino in normalizar_busqueda(nombre)])
    return busqueda


def flujo_delegacion_activo():
    """True si el flujo de cobertura y habilitación está encendido (despliegue).

    Es un interruptor de despliegue, no un permiso: apagado, las pantallas del
    módulo conservan su comportamiento anterior y no ofrecen alcance ni
    habilitaciones.
    """
    return bool(getattr(settings, 'BENEFICIOS_FLUJO_DELEGACION', False))


def festividades_visibles(actor):
    """Festividades que el actor puede elegir en un filtro o en un reporte.

    Con el flujo encendido solo se ofrecen las que tienen cobertura y, para el
    Delegado y el Funcionario, las que cubren su delegación. Apagado, todas: es
    el comportamiento histórico.
    """
    consulta = Festividad.objects.order_by('-anio', 'nombre')
    if not flujo_delegacion_activo():
        return consulta
    consulta = consulta.filter(coberturas__isnull=False)
    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
        consulta = consulta.filter(coberturas__delegacion_id=actor.delegacion_id)
    return consulta.distinct()


def delegaciones_visibles(actor):
    """Delegaciones que el actor puede elegir: su alcance y, con cobertura, cubiertas.

    El Delegado y el Funcionario solo ven la propia; Administración y
    Coordinación, todas. Con el flujo encendido se descartan las delegaciones
    que ningún beneficio cubre, igual que las festividades sin cobertura.
    """
    consulta = Delegacion.objects.all()
    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
        consulta = consulta.filter(pk=actor.delegacion_id)
    if flujo_delegacion_activo():
        consulta = consulta.filter(coberturas_beneficios__isnull=False)
    return consulta.distinct().order_by('nombre')


def coberturas_visibles(actor):
    """Coberturas que el actor puede configurar: las de su delegación (S2).

    La habilitación de la inscripción la hace el Delegado y solo dentro de su
    propia delegación; ofrecer otra cobertura sería ofrecer un alcance que no
    tiene, y el servicio lo vuelve a comprobar.
    """
    consulta = CoberturaDelegacion.objects.select_related(
        'festividad', 'delegacion')
    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
        consulta = consulta.filter(delegacion_id=actor.delegacion_id)
    return consulta.order_by('-festividad__anio', 'festividad__nombre', 'pk')


def opciones(actor):
    """Opciones de los filtros, acotadas al alcance del actor (REQ-13).

    El Delegado y el Funcionario solo pueden filtrar por su propia delegación:
    ofrecer las demás sería mostrar un alcance que no tienen. Con el flujo de
    cobertura encendido, además, solo se ofrecen beneficios cubiertos.
    """
    return {
        'festividades': festividades_visibles(actor),
        'delegaciones': delegaciones_visibles(actor),
        'estados': Inscripcion.Estado.choices,
        'rangos': RangoEdad.objects.all(),
    }


def _identificador(valor):
    """Entero del parámetro, o ``None`` si el valor no es un identificador."""
    return int(valor) if valor.isdigit() else None
