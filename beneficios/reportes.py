"""Reportes agregados de una festividad (REQ-12, sección 3 «Reportes»).

El reporte responde con cifras, no con registros: inscritos, validados,
entregados, pendientes de entrega y anuladas de la festividad, desagregados por
delegación y por agrupación, más la distribución por rango de edad y por género.
Cada cifra se obtiene con el mismo criterio con que se filtrarían los registros, y
con una sola consulta agregada por desglose, así que no hay conteos aproximados
ni sumas hechas en la plantilla (REQ-12).

Definiciones, para que el número y su significado no se separen:

- **Inscritos**: inscripciones vigentes de la festividad. Una inscripción
  anulada no cuenta como inscrita ni como pendiente, y se informa aparte para
  que el total cuadre con lo que muestra el listado.
- **Validados**: inscripciones que ya pasaron por la validación. Como el estado
  avanza en un solo sentido (``inscrita`` → ``validada`` → ``entregada``), una
  entrega también está validada.
- **Entregados**: inscripciones con la entrega registrada.
- **Pendientes de entrega**: inscritas o validadas, es decir los inscritos que
  todavía no tienen entrega. Siempre es ``inscritos - entregados``.
- **Intentos de duplicado rechazados**: altas rechazadas porque el RUT ya estaba
  inscrito en la festividad, contadas por la delegación desde la que se
  intentaron (RN-01). No son inscripciones y no llevan datos del menor.

El reporte no expone RUT —ni completo ni enmascarado—, folio RSH, teléfono ni
nombre del menor: solo agregados (sección 3, recomendación sobre datos de
menores). El alcance lo fija la vista: Administración y Coordinación ven el
proceso completo, el Delegado solo su delegación.

Con el flujo de cobertura encendido (``BENEFICIOS_FLUJO_DELEGACION``) la
festividad de referencia y las delegaciones del filtro salen de lo que tiene
cobertura en el alcance del actor: un beneficio histórico sin cobertura no se
ofrece ni se elige por ser «el más reciente», porque su cobertura no se infiere.
Apagado, el reporte ofrece todo, como antes.

**Reporte de un beneficio con cobertura.** Validar y entregar son tareas del
Funcionario fuera del SGR (S5), así que las cifras de entrega no significan nada
en un beneficio cubierto: una inscripción registrada por cobertura no puede
pasar a validada ni a entregada, y contarla como pendiente de entrega inventaría
un trabajo que el SGR no mide. Por eso, con el interruptor encendido y una
festividad que declara cobertura, el reporte cambia de lectura: informa
**inscripciones** —inscritos y anuladas por delegación y por agrupación, más la
distribución por rango de edad y género—, el cierre de cada cobertura y cuántas
constancias generó, y los intentos de duplicado rechazados. No hay indicador,
columna ni total de entregas, validaciones ni pendientes.

El resto no cambia. Sin cobertura registrada —y con el interruptor apagado— el
reporte conserva sus cinco contadores y sus etiquetas: la cobertura no se
infiere y lo ya registrado no se reclasifica.
"""

from django.db.models import Count, Q

from organizacion.models import Delegacion, OrganizacionComunitaria

from .consultas import (delegaciones_visibles, festividades_visibles,
                        flujo_delegacion_activo)
from .models import (CierreCobertura, CierreCoberturaFuncionario,
                     CoberturaDelegacion, Festividad, Inscripcion,
                     IntentoDuplicado, RangoEdad)

Estado = Inscripcion.Estado

#: Estados vigentes: la inscripción existe y no fue anulada.
ESTADOS_VIGENTES = (Estado.INSCRITA, Estado.VALIDADA, Estado.ENTREGADA)
ESTADOS_VALIDADOS = (Estado.VALIDADA, Estado.ENTREGADA)
ESTADOS_PENDIENTES = (Estado.INSCRITA, Estado.VALIDADA)

#: Contadores de cada fila del reporte histórico, en el orden en que se muestran.
CAMPOS = ('inscritos', 'validados', 'entregados', 'pendientes', 'anuladas')

#: Contadores del beneficio con cobertura: la entrega no se registra en el SGR
#: (S5), así que solo se informan las inscripciones y las anuladas.
CAMPOS_INSCRIPCION = ('inscritos', 'anuladas')


def festividades_del_filtro(actor):
    """Festividades que el filtro del reporte ofrece al actor (S1, REQ-12).

    Con el flujo encendido son las que tienen cobertura en su alcance; apagado,
    todas, que es el comportamiento histórico.
    """
    return festividades_visibles(actor)


def delegaciones_del_filtro(actor):
    """Delegaciones que el filtro del reporte ofrece al actor (S1, REQ-13)."""
    return delegaciones_visibles(actor)


def festividad_seleccionada(valor, actor=None):
    """Festividad pedida por parámetro o, sin él, la más reciente del alcance.

    Un identificador numérico se respeta aunque no exista: la pantalla queda sin
    cifras en vez de mostrar las de otra festividad. Un valor que no es un
    identificador —vacío o texto— no restringe y se resuelve a la más reciente
    de las festividades del alcance: con el flujo de cobertura y un actor, solo
    las cubiertas, así que no se elige un beneficio sin cobertura por ser nuevo.
    """
    alcance = _festividades_del_alcance(actor)
    valor = (valor or '').strip()
    if valor.isdigit():
        return alcance.filter(pk=int(valor)).first()
    return alcance.order_by('-anio', '-fecha_evento', '-pk').first()


def _festividades_del_alcance(actor):
    """Festividades que el reporte considera: todas, o las del alcance.

    Sin actor —y con el flujo apagado— son todas, que es el comportamiento
    histórico. La consulta se ordena en cada uso para no heredar el orden de las
    opciones del filtro.
    """
    if actor is None:
        return Festividad.objects.all()
    return festividades_visibles(actor)


def construir(festividad, *, delegacion_id=None):
    """Armado del reporte de una festividad, acotado a una delegación si se pide.

    ``delegacion_id`` filtra todos los desgloses y los totales: el Delegado
    recibe el de su delegación y Administración puede acotar el proceso completo.

    Con el flujo de cobertura encendido y una festividad que declara cobertura,
    el reporte informa inscripciones y cierres, sin cifras de entrega (S5). En
    cualquier otro caso —interruptor apagado o beneficio sin cobertura— conserva
    la lectura histórica, que es la que ya existía.
    """
    if festividad is None:
        return _vacio()
    if flujo_delegacion_activo() and _declara_cobertura(festividad):
        return _reporte_de_cobertura(festividad, delegacion_id)
    return _reporte_historico(festividad, delegacion_id)


def _declara_cobertura(festividad):
    """True si el beneficio tiene cobertura registrada; una histórica no la tiene."""
    return CoberturaDelegacion.objects.filter(
        festividad_id=getattr(festividad, 'pk', None)).exists()


def _reporte_historico(festividad, delegacion_id):
    """Reporte de siempre: los cinco contadores y sus desgloses (REQ-12)."""
    inscripciones = Inscripcion.objects.filter(festividad=festividad)
    intentos = IntentoDuplicado.objects.filter(festividad=festividad)
    if delegacion_id is not None:
        inscripciones = inscripciones.filter(delegacion_id=delegacion_id)
        intentos = intentos.filter(delegacion_id=delegacion_id)
    return {
        'festividad': festividad,
        'flujo_cobertura': False,
        'por_cobertura': [],
        'totales': _conteos(inscripciones),
        'intentos_totales': intentos.count(),
        'por_delegacion': _por_delegacion(inscripciones, intentos),
        'por_agrupacion': _por_agrupacion(inscripciones),
        'por_rango_edad': _por_rango_edad(inscripciones),
        'por_genero': _por_genero(inscripciones),
    }


def _reporte_de_cobertura(festividad, delegacion_id):
    """Reporte del beneficio cubierto: inscripciones, anuladas y cierres (S4, S5).

    No hay cifras de entrega: una inscripción registrada por cobertura no puede
    validarse ni entregarse en el SGR, así que contarla como pendiente de entrega
    informaría un trabajo que el sistema no mide. El resto de los desgloses son
    los mismos agregados que el reporte histórico, con dos contadores.
    """
    inscripciones = Inscripcion.objects.filter(festividad=festividad)
    intentos = IntentoDuplicado.objects.filter(festividad=festividad)
    coberturas = CoberturaDelegacion.objects.filter(festividad=festividad)
    cierres = (CierreCobertura.objects.filter(cobertura__festividad=festividad)
               .select_related('cobertura'))
    constancias = CierreCoberturaFuncionario.objects.filter(
        cierre__cobertura__festividad=festividad)
    if delegacion_id is not None:
        inscripciones = inscripciones.filter(delegacion_id=delegacion_id)
        intentos = intentos.filter(delegacion_id=delegacion_id)
        coberturas = coberturas.filter(delegacion_id=delegacion_id)
        cierres = cierres.filter(cobertura__delegacion_id=delegacion_id)
        constancias = constancias.filter(
            cierre__cobertura__delegacion_id=delegacion_id)
    return {
        'festividad': festividad,
        'flujo_cobertura': True,
        'totales': _conteos(inscripciones, CAMPOS_INSCRIPCION),
        'intentos_totales': intentos.count(),
        'por_cobertura': _por_cobertura(inscripciones, intentos, coberturas,
                                        cierres, constancias),
        'por_agrupacion': _por_agrupacion(inscripciones, CAMPOS_INSCRIPCION),
        'por_rango_edad': _por_rango_edad(inscripciones),
        'por_genero': _por_genero(inscripciones),
    }


def _vacio():
    """Reporte sin festividad: todas las cifras en cero y ningún desglose."""
    return {
        'festividad': None,
        'flujo_cobertura': False,
        'por_cobertura': [],
        'totales': dict.fromkeys(CAMPOS, 0),
        'intentos_totales': 0,
        'por_delegacion': [],
        'por_agrupacion': [],
        'por_rango_edad': [],
        'por_genero': [],
    }


def _anotaciones(campos=CAMPOS):
    """Los contadores de una fila, definidos una sola vez.

    Los comparten los totales y cada desglose, así que un cambio de criterio no
    puede dejar el total y las filas contando cosas distintas. ``campos`` elige
    el conjunto: los cinco del reporte histórico o los dos del beneficio con
    cobertura, que no informa entregas (S5).
    """
    todos = {
        'inscritos': Count('pk', filter=Q(estado__in=ESTADOS_VIGENTES)),
        'validados': Count('pk', filter=Q(estado__in=ESTADOS_VALIDADOS)),
        'entregados': Count('pk', filter=Q(estado=Estado.ENTREGADA)),
        'pendientes': Count('pk', filter=Q(estado__in=ESTADOS_PENDIENTES)),
        'anuladas': Count('pk', filter=Q(estado=Estado.ANULADA)),
    }
    return {campo: todos[campo] for campo in campos}


def _conteos(consulta, campos=CAMPOS):
    """Totales del alcance, en una sola consulta agregada."""
    return consulta.aggregate(**_anotaciones(campos))


def _por_delegacion(inscripciones, intentos):
    """Una fila por delegación con inscripciones **o** con intentos rechazados.

    Una delegación que solo acumuló intentos aparece con sus contadores en cero:
    si no apareciera, el reporte ocultaría justamente el caso que se quiere
    detectar (doble postulación desde una delegación sin inscripciones).
    """
    filas = {fila['delegacion_id']: fila for fila in
             inscripciones.values('delegacion_id').annotate(**_anotaciones())
             .order_by()}
    rechazos = {fila['delegacion_id']: fila['total'] for fila in
                intentos.values('delegacion_id')
                .annotate(total=Count('pk')).order_by()}
    identificadores = set(filas) | set(rechazos)
    if not identificadores:
        return []
    delegaciones = Delegacion.objects.filter(pk__in=identificadores).in_bulk()
    resultado = []
    for pk in sorted(identificadores, key=lambda valor: delegaciones[valor].nombre):
        fila = filas.get(pk, {})
        resultado.append({
            'delegacion': delegaciones[pk],
            **{campo: fila.get(campo, 0) for campo in CAMPOS},
            'intentos': rechazos.get(pk, 0),
        })
    return resultado


def _por_agrupacion(inscripciones, campos=CAMPOS):
    """Una fila por agrupación que tenga inscripciones en el alcance."""
    filas = {fila['agrupacion_id']: fila for fila in
             inscripciones.values('agrupacion_id').annotate(**_anotaciones(campos))
             .order_by()}
    if not filas:
        return []
    agrupaciones = OrganizacionComunitaria.objects.select_related('delegacion').filter(
        pk__in=filas).in_bulk()
    return [{'agrupacion': agrupaciones[pk],
             **{campo: filas[pk][campo] for campo in campos}}
            for pk in sorted(filas, key=lambda valor: agrupaciones[valor].nombre)]


def _por_cobertura(inscripciones, intentos, coberturas, cierres, constancias):
    """Una fila por delegación: inscripciones, anuladas y el cierre de la cobertura.

    Las filas salen de la unión de las coberturas del beneficio, las delegaciones
    con inscripciones y las que solo acumularon intentos rechazados: el alcance
    declarado se informa aunque no tenga inscripciones, con sus ceros, y una
    delegación con solo rechazos no desaparece. Cada fila es un agregado: ni
    nombres, ni RUT, ni el detalle de las inscripciones.
    """
    filas = {fila['delegacion_id']: fila for fila in
             inscripciones.values('delegacion_id')
             .annotate(**_anotaciones(CAMPOS_INSCRIPCION)).order_by()}
    rechazos = {fila['delegacion_id']: fila['total'] for fila in
                intentos.values('delegacion_id')
                .annotate(total=Count('pk')).order_by()}
    cierre_por_delegacion = {cierre.cobertura.delegacion_id: cierre
                             for cierre in cierres}
    constancias_por_delegacion = {
        fila['cierre__cobertura__delegacion_id']: fila['total']
        for fila in constancias.values('cierre__cobertura__delegacion_id')
        .annotate(total=Count('pk')).order_by()}
    identificadores = (set(filas) | set(rechazos)
                       | set(coberturas.values_list('delegacion_id', flat=True))
                       | set(cierre_por_delegacion))
    if not identificadores:
        return []
    delegaciones = Delegacion.objects.filter(pk__in=identificadores).in_bulk()
    resultado = []
    for pk in sorted(identificadores, key=lambda valor: delegaciones[valor].nombre):
        fila = filas.get(pk, {})
        resultado.append({
            'delegacion': delegaciones[pk],
            **{campo: fila.get(campo, 0) for campo in CAMPOS_INSCRIPCION},
            'intentos': rechazos.get(pk, 0),
            'cierre': cierre_por_delegacion.get(pk),
            'constancias': constancias_por_delegacion.get(pk, 0),
        })
    return resultado


def _por_rango_edad(inscripciones):
    """Distribución agregada por rango de edad; sin nombres ni RUT."""
    filas = {fila['rango_edad_id']: fila['total'] for fila in
             inscripciones.values('rango_edad_id')
             .annotate(total=Count('pk', filter=Q(estado__in=ESTADOS_VIGENTES)))
             .order_by()}
    if not filas:
        return []
    rangos = RangoEdad.objects.filter(pk__in=filas).in_bulk()
    return [{'rango_edad': rangos[pk], 'total': filas[pk]}
            for pk in sorted(filas, key=lambda valor: (rangos[valor].valor,
                                                       rangos[valor].nombre))]


def _por_genero(inscripciones):
    """Distribución agregada por género, con la etiqueta del catálogo."""
    etiquetas = dict(Inscripcion.Genero.choices)
    filas = {fila['genero']: fila['total'] for fila in
             inscripciones.values('genero')
             .annotate(total=Count('pk', filter=Q(estado__in=ESTADOS_VIGENTES)))
             .order_by()}
    return [{'genero': etiquetas.get(genero, genero), 'total': filas[genero]}
            for genero in Inscripcion.Genero.values if genero in filas]
