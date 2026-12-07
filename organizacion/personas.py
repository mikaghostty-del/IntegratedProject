"""Reglas de personas, asignaciones y vigencias de las organizaciones comunitarias.

Concentra el estado de vigencia (S6, L5), las búsquedas y filtros del catálogo
(S8) y la lectura de la auditoría (S9) para que las vistas y las plantillas
compartan una sola regla. Las fechas desconocidas no se completan ni se
infieren: un período abierto y sin término previsto se informa como vigente y
nunca vence solo, porque no existe un plazo legal automático (S5).
"""

from datetime import date, timedelta
import unicodedata

from django.core.exceptions import ValidationError
from django.db.models import Count, Q

from .models import AsignacionDirectiva, CargoDirectiva, Persona, RegistroAuditoria, \
    OrganizacionComunitaria
from .validadores import normalizar_rut

DIAS_AVISO_VENCIMIENTO = 30


class EstadoVigencia:
    """Estados de vigencia que se muestran en la ficha (S6, L5)."""

    VIGENTE = 'vigente'
    PROXIMO = 'proximo'
    VENCIDO = 'vencido'
    FUTURO = 'futuro'
    SIN_FECHAS = 'sin_fechas'

    ETIQUETAS = {
        VIGENTE: 'Vigente',
        PROXIMO: 'Próximo a vencer',
        VENCIDO: 'Vencido',
        FUTURO: 'Futuro',
        SIN_FECHAS: 'Sin fechas suficientes',
    }
    ALERTA = (PROXIMO,)


# Etiquetas en español de los campos auditados; nunca se muestran sus valores (S9).
ETIQUETAS_CAMPOS = {
    'rut': 'RUT',
    'nombre': 'Nombre',
    'telefono': 'Teléfono',
    'email': 'Email',
    'persona': 'Persona',
    'organizacion': 'Organización',
    'cargo': 'Cargo',
    'tipo': 'Tipo',
    'fecha_inicio': 'Inicio',
    'fecha_termino_prevista': 'Término previsto',
    'fecha_termino_efectiva': 'Término efectivo',
    'respaldo_fecha': 'Fecha del respaldo',
    'respaldo_referencia': 'Referencia del respaldo',
}


def estado_vigencia(asignacion, hoy=None):
    """Clasifica una asignación según su inicio y su término (S5, S6, L5).

    El término efectivo manda sobre el previsto. Una fecha de inicio desconocida
    deja el estado como «sin fechas suficientes» mientras el período siga abierto;
    si el término previsto ya pasó, la asignación está vencida. La alerta de
    vencimiento se activa hasta 30 días antes del término previsto.
    """
    hoy = hoy or date.today()
    fin = asignacion.fin_vigencia
    if fin is not None and fin < hoy:
        return EstadoVigencia.VENCIDO
    if asignacion.fecha_inicio is None:
        return EstadoVigencia.SIN_FECHAS
    if asignacion.fecha_inicio > hoy:
        return EstadoVigencia.FUTURO
    if fin is None:
        return EstadoVigencia.VIGENTE
    if (fin - hoy).days <= DIAS_AVISO_VENCIMIENTO:
        return EstadoVigencia.PROXIMO
    return EstadoVigencia.VIGENTE


def anotar_estados(asignaciones, hoy=None):
    """Agrega el estado y su etiqueta a cada asignación, en una sola pasada."""
    hoy = hoy or date.today()
    for asignacion in asignaciones:
        estado = estado_vigencia(asignacion, hoy)
        asignacion.estado = estado
        asignacion.estado_etiqueta = EstadoVigencia.ETIQUETAS[estado]
        asignacion.estado_alerta = estado in EstadoVigencia.ALERTA
    return asignaciones


def _orden_cargo(asignacion):
    """Ordena los cargos de la directiva tal como se muestran en la ficha."""
    cargos = list(CargoDirectiva.values)
    posicion = cargos.index(asignacion.cargo) if asignacion.cargo in cargos else len(cargos)
    return (posicion, 0 if asignacion.tipo == AsignacionDirectiva.Tipo.TITULAR else 1,
            asignacion.fecha_inicio or date.min, asignacion.pk)


def secciones_de_directiva(organizacion, hoy=None):
    """Separa directiva, contactos abiertos e historial sin borrar registros (S3, S4, S6)."""
    hoy = hoy or date.today()
    asignaciones = anotar_estados(organizacion.asignaciones.select_related('persona'), hoy)
    abiertas = [asignacion for asignacion in asignaciones
                if asignacion.estado != EstadoVigencia.VENCIDO]
    return {
        'directiva': sorted((a for a in abiertas if not a.es_contacto), key=_orden_cargo),
        'contactos': sorted((a for a in abiertas if a.es_contacto),
                            key=lambda a: (a.persona.nombre, a.pk)),
        'historial': sorted((a for a in asignaciones if a.estado == EstadoVigencia.VENCIDO),
                            key=lambda a: (a.fin_vigencia or date.min, a.pk), reverse=True),
    }


def campos_legibles(registro):
    """Nombres legibles de los campos auditados, sin exponer sus valores (S9)."""
    detalle = registro.detalle or {}
    if 'campos' in detalle:
        etiquetas = [ETIQUETAS_CAMPOS.get(campo, campo) for campo in detalle['campos']]
        return ', '.join(etiquetas) if etiquetas else 'Sin cambios de campos'
    if detalle.get('origen') == 'persona_directiva':
        return 'Persona preservada de la directiva anterior'
    return ''


def auditorias_de(organizacion, limite=20):
    """Constancia de cambios de las personas y asignaciones de la organización (S9)."""
    asignaciones = organizacion.asignaciones.values_list('pk', flat=True)
    personas = organizacion.asignaciones.values_list('persona_id', flat=True)
    registros = list(RegistroAuditoria.objects
                     .filter(Q(modelo='asignaciondirectiva', objeto_id__in=asignaciones)
                             | Q(modelo='persona', objeto_id__in=personas))
                     .select_related('actor')
                     .order_by('-fecha', '-pk')[:limite])
    for registro in registros:
        registro.campos_legibles = campos_legibles(registro)
    return registros


def organizaciones_vinculadas(persona):
    """Organizaciones a las que está vinculada la persona (L6, L7)."""
    return OrganizacionComunitaria.objects.filter(
        pk__in=persona.asignaciones.values('organizacion_id')).distinct()


def persona_por_rut(rut, *, bloqueo=False):
    """Devuelve la persona con ese RUT normalizado, serializando su fila (L6, S9)."""
    normalizado = normalizar_rut(rut)
    if not normalizado:
        return None
    consulta = Persona.objects.select_for_update() if bloqueo else Persona.objects
    return consulta.filter(rut=normalizado).first()


def normalizar_busqueda(texto):
    """Normaliza un texto para búsquedas sin distinguir tildes ni mayúsculas."""
    sin_tildes = ''.join(
        caracter for caracter in unicodedata.normalize('NFKD', texto or '')
        if not unicodedata.combining(caracter)
    )
    return ' '.join(sin_tildes.split()).casefold()


def filtrar_catalogo(organizaciones, *, texto_persona='', cargo='', proximo=False, hoy=None):
    """Filtra organizaciones por persona o RUT, cargo vigente y vencimiento próximo (S8).

    Cada filtro se resuelve con una subconsulta de asignaciones, de modo que una
    organización con varias coincidencias aparece una sola vez.
    """
    hoy = hoy or date.today()
    if texto_persona:
        texto = texto_persona.strip()
        termino = normalizar_busqueda(texto)
        busqueda = Q(persona__rut__icontains=texto)
        try:
            rut = normalizar_rut(texto)
        except ValidationError:
            rut = ''
        if rut:
            busqueda |= Q(persona__rut=rut)
        if termino:
            pks_personas = [
                pk for pk, nombre in Persona.objects.values_list('pk', 'nombre')
                if termino in normalizar_busqueda(nombre)
            ]
            busqueda |= Q(persona_id__in=pks_personas)
        organizaciones = organizaciones.filter(
            pk__in=AsignacionDirectiva.objects.filter(busqueda).values('organizacion_id'))
    if cargo:
        abiertas = (AsignacionDirectiva.objects
                    .filter(cargo=cargo, fecha_termino_efectiva__isnull=True)
                    .filter(Q(fecha_termino_prevista__isnull=True)
                            | Q(fecha_termino_prevista__gte=hoy)))
        organizaciones = organizaciones.filter(pk__in=abiertas.values('organizacion_id'))
    if proximo:
        limite = hoy + timedelta(days=DIAS_AVISO_VENCIMIENTO)
        por_vencer = AsignacionDirectiva.objects.filter(
            fecha_termino_efectiva__isnull=True,
            fecha_termino_prevista__gte=hoy,
            fecha_termino_prevista__lte=limite)
        organizaciones = organizaciones.filter(pk__in=por_vencer.values('organizacion_id'))
    return organizaciones


def anotar_vencimientos(organizaciones, hoy=None):
    """Agrega al listado el número de asignaciones próximas a vencer (L5).

    La anotación con agregado descarta el orden declarado en ``Meta``, así que se
    vuelve a fijar el mismo orden del catálogo para mantener el listado estable.
    """
    hoy = hoy or date.today()
    limite = hoy + timedelta(days=DIAS_AVISO_VENCIMIENTO)
    return organizaciones.annotate(vencimientos_proximos=Count(
        'asignaciones', distinct=True,
        filter=Q(asignaciones__fecha_termino_efectiva__isnull=True,
                 asignaciones__fecha_termino_prevista__gte=hoy,
                 asignaciones__fecha_termino_prevista__lte=limite))).order_by('nombre', 'pk')
