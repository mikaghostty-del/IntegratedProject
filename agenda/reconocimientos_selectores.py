"""Selectores de reconocimientos: conteos por funcionario, metas y alertas.

Solo lee: no escribe, no reasigna y no envía correo. La base es el resultado propio del
funcionario —sus asignaciones vigentes y sus propios avances aprobados, con la aritmética
pura de `agenda.cumplimiento`—, no un resultado compartido del cargo. El ajuste es
personal: no cambia el resultado de un compañero ni el del cargo, y la plantilla del
cargo (`MetaItem`) es solo el punto de partida de cada asignación. Aquí se agrega ese
ajuste propio de cada funcionario con las reglas puras de `agenda.reconocimientos`.
"""
from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from cuentas.validadores import Rol
from indicadores.models import MetaReconocimientos
from organizacion.felicitaciones_reclamos import registros_puntuables
from organizacion.models import FelicitacionReclamo

from .reconocimientos import (MOTIVO_CONCENTRACION, MOTIVO_RECURRENCIA, ajuste_individual,
                              evaluar_alerta, referencia_meta, trimestre_de)

MOTIVOS = {
    MOTIVO_CONCENTRACION: '2 o más reclamos en el mismo trimestre',
    MOTIVO_RECURRENCIA: 'reclamos en dos trimestres consecutivos',
}


def conteos_por_grupo(pares, periodo=None):
    """Una consulta agregada por lote: {(funcionario_id, delegacion_id): conteos}.

    La delegación del registro debe coincidir con la delegación informada: un
    funcionario trasladado no arrastra los registros de su delegación anterior.
    """
    pares = list(dict.fromkeys(pares))
    if not pares:
        return {}
    filas = registros_puntuables(periodo).filter(
        funcionario_id__in={pk for pk, _ in pares},
    ).values('funcionario_id', 'delegacion_id').annotate(
        felicitaciones=Count('pk', filter=Q(tipo=FelicitacionReclamo.Tipo.FELICITACION)),
        reclamos=Count('pk', filter=Q(tipo=FelicitacionReclamo.Tipo.RECLAMO)))
    encontrados = {(fila['funcionario_id'], fila['delegacion_id']):
                   {'felicitaciones': fila['felicitaciones'], 'reclamos': fila['reclamos']}
                   for fila in filas}
    return {par: encontrados.get(par, {'felicitaciones': 0, 'reclamos': 0}) for par in pares}


def referencias_meta(funcionario, periodo=None, conteos=None):
    """Ítems fijos de felicitaciones y reclamos del período; nunca dan puntos.

    La meta es la de `indicadores.MetaReconocimientos` para el funcionario en el
    período seleccionado, el mismo que usa el sistema para sus ítems fijos: sin
    período no hay meta que comparar. Los conteos son los registros que cuentan del
    período, de modo que la comparación y el ajuste miran exactamente lo mismo.
    """
    meta = None
    if periodo is not None:
        meta = MetaReconocimientos.objects.filter(funcionario=funcionario, periodo=periodo).first()
    if conteos is None:
        conteos = conteos_por_grupo([(funcionario.pk, funcionario.delegacion_id)], periodo)[
            (funcionario.pk, funcionario.delegacion_id)]
    minimo = meta.minimo_felicitaciones if meta else None
    maximo = meta.maximo_reclamos if meta else None
    return {
        'periodo': periodo,
        'minimo_felicitaciones': minimo,
        'maximo_reclamos': maximo,
        'ref_felicitaciones': referencia_meta(conteos['felicitaciones'], minimo),
        'ref_reclamos': referencia_meta(conteos['reclamos'], maximo),
    }


def ajuste_de_conteos(base, conteos):
    """Fórmula única del ajuste individual aplicada a conteos ya filtrados de una persona."""
    ajuste = ajuste_individual(base, conteos['felicitaciones'], conteos['reclamos'])
    return {
        'base': ajuste.base,
        'felicitaciones': ajuste.felicitaciones,
        'reclamos': ajuste.reclamos,
        'delta': ajuste.delta,
        'sin_tope': ajuste.sin_tope,
        'puntaje': ajuste.puntaje,
        'recortado': ajuste.recortado,
    }


def ajuste_de_funcionario(funcionario, base, periodo=None, delegacion_id=None, conteos=None,
                          incluir_meta=True):
    """Ajuste propio sobre el resultado del propio funcionario.

    `incluir_meta=False` evita la lectura de metas por persona en las vistas de equipo:
    la comparación de metas vive en la página de metas trimestrales.
    """
    delegacion_id = funcionario.delegacion_id if delegacion_id is None else delegacion_id
    if conteos is None:
        conteos = conteos_por_grupo([(funcionario.pk, delegacion_id)], periodo)[
            (funcionario.pk, delegacion_id)]
    datos = ajuste_de_conteos(base, conteos)
    if incluir_meta:
        datos.update(referencias_meta(funcionario, periodo, conteos))
    return datos


def _cantidad(cantidad):
    return f'{cantidad} reclamo' if cantidad == 1 else f'{cantidad} reclamos'


def alertas_reclamos(actor, hoy=None):
    """Alertas de reclamos para el Delegado, solo en su delegación activa.

    Evalúa el trimestre calendario actual con el inmediatamente anterior (Q4 → Q1
    incluido). No envía correo: la alerta es para informar a RRHH.
    """
    if getattr(actor, 'rol', None) != Rol.DELEGADO or not getattr(actor, 'delegacion_id', None):
        return []
    from .selectores import personal_activo  # import local: selectores usa este módulo

    hoy = hoy or timezone.localdate()
    trimestre = trimestre_de(hoy)
    anterior = trimestre.anterior
    personas = list(personal_activo(actor.delegacion_id).order_by(
        'first_name', 'last_name', 'pk').values('pk', 'first_name', 'last_name'))
    if not personas:
        return []
    filas = FelicitacionReclamo.objects.filter(
        tipo=FelicitacionReclamo.Tipo.RECLAMO, funcionario__isnull=False,
        delegacion_id=actor.delegacion_id, funcionario_id__in=[persona['pk'] for persona in personas],
        fecha__gte=anterior.inicio, fecha__lte=trimestre.fin,
    ).values('funcionario_id').annotate(
        actuales=Count('pk', filter=Q(fecha__gte=trimestre.inicio, fecha__lte=trimestre.fin)),
        previos=Count('pk', filter=Q(fecha__gte=anterior.inicio, fecha__lte=anterior.fin)))
    conteos = {fila['funcionario_id']: (fila['actuales'], fila['previos']) for fila in filas}
    alertas = []
    for persona in personas:
        actuales, previos = conteos.get(persona['pk'], (0, 0))
        evaluacion = evaluar_alerta(trimestre, actuales, previos)
        if not evaluacion.hay_alerta:
            continue
        nombre = f"{persona['first_name']} {persona['last_name']}".strip()
        if evaluacion.motivo == MOTIVO_RECURRENCIA:
            cuando = (f'{_cantidad(actuales)} en {trimestre.etiqueta} y '
                      f'{previos} en {anterior.etiqueta}')
        else:
            cuando = f'{_cantidad(actuales)} en {trimestre.etiqueta}'
        alertas.append({
            'funcionario': nombre,
            'trimestre': trimestre,
            'motivo': evaluacion.motivo,
            'reclamos': actuales,
            'reclamos_previos': previos,
            'nombre': f'Reclamos de {nombre}',
            'detalle': f'{cuando}; {MOTIVOS[evaluacion.motivo]}. Informe a RRHH.',
            'prioridad': 'critica' if evaluacion.motivo == MOTIVO_CONCENTRACION else 'advertencia',
            'url': reverse('organizacion:felicitacion_reclamo_list'),
        })
    return alertas
