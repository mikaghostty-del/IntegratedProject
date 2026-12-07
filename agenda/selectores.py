"""Lecturas canónicas. El alcance se aplica antes de filtros y metadatos.

Las consultas de avance reproducen Actividad.aprobadas_de, en lote para evitar
una consulta por persona/ítem. Las salidas globales no contienen identidades.
El perfil, el equipo y los resúmenes globales se calculan con las asignaciones y los
avances propios de cada funcionario; el cargo y la delegación promedian esos resultados
individuales, nunca el avance compartido de un compañero.
"""
from collections import Counter, defaultdict
from datetime import date

from django.core.exceptions import BadRequest
from django.db.models import Count
from django.shortcuts import get_object_or_404

from actividades.models import Actividad, Evidencia, Solicitud
from actividades.selectores_revision import bandeja_revision
from cuentas.models import Ausencia, Usuario
from cuentas.validadores import Rol
from indicadores.asignaciones import asignaciones_de
from indicadores.models import MetaItem, Periodo
from organizacion.models import Cargo, Delegacion

from .cumplimiento import calcular_filas, nivel, promedio, total_filas
from .reconocimientos_selectores import ajuste_de_funcionario, conteos_por_grupo


def identificador(valor):
    if not valor:
        return None
    if not valor.isascii() or not valor.isdecimal() or len(valor) > 18 or int(valor) < 1:
        raise BadRequest('Filtro inválido.')
    return int(valor)


def periodo_consulta(parametros):
    pk = identificador(parametros.get('periodo', ''))
    if pk:
        periodo = get_object_or_404(Periodo, pk=pk)
    else:
        abiertos = list(Periodo.objects.filter(abierto=True)[:2])
        if len(abiertos) > 1:
            raise BadRequest('Hay más de un período abierto.')
        periodo = abiertos[0] if abiertos else None
    if periodo and (periodo.fecha_inicio > periodo.fecha_fin or Periodo.objects.exclude(pk=periodo.pk).filter(
            fecha_inicio__lte=periodo.fecha_fin, fecha_fin__gte=periodo.fecha_inicio).exists()):
        raise BadRequest('El período tiene fechas incompatibles.')
    return periodo


def en_periodo(queryset, periodo):
    if periodo is None:
        return queryset.none()
    return queryset.filter(fecha__gte=periodo.fecha_inicio, fecha__lte=periodo.fecha_fin)


def actividades_visibles(usuario):
    qs = Actividad.objects.all()
    if usuario.rol == Rol.FUNCIONARIO:
        return qs.filter(funcionario=usuario)
    if usuario.rol == Rol.DELEGADO:
        return qs.filter(funcionario__delegacion_id=usuario.delegacion_id)
    # Los roles globales solo pueden usar este alcance en consultas agregadas.
    return qs


def personal_activo(delegacion_id=None):
    qs = Usuario.objects.filter(rol=Rol.FUNCIONARIO, is_active=True)
    return qs.filter(delegacion_id=delegacion_id) if delegacion_id is not None else qs


def pautas(periodo, delegacion_id=None):
    qs = MetaItem.objects.filter(periodo=periodo).select_related('item', 'item__cargo')
    if delegacion_id is not None:
        qs = qs.filter(item__delegacion_id=delegacion_id)
    # No excluir catálogos inactivos: las relaciones históricas siguen vigentes.
    grupos = defaultdict(list)
    for meta in qs.order_by('item_id'):
        grupos[(meta.item.delegacion_id, meta.item.cargo_id)].append(meta)
    return grupos


def avances_aprobados(queryset, periodo):
    filas = Actividad.puntuables(en_periodo(queryset, periodo))
    resultado = defaultdict(dict)
    for fila in filas.values('funcionario_id', 'item_id').annotate(n=Count('pk')):
        resultado[fila['funcionario_id']][fila['item_id']] = fila['n']
    return resultado


def avances_propios(funcionarios, periodo):
    """Avance propio por persona e ítem: ``{funcionario_id: {item_id: aprobadas}}``.

    Solo cuenta lo aprobado y puntuable de cada una de esas personas, en una consulta
    por lote; nunca el avance compartido del cargo. ``Actividad.puntuables`` ya exige la
    asignación propia compatible, así que este conteo describe la misma base personal
    que las filas de ``indicadores.asignaciones``.
    """
    personas = list(funcionarios)
    if not personas:
        return {}
    filas = avances_aprobados(Actividad.objects.filter(funcionario__in=personas), periodo)
    return {persona.pk: filas.get(persona.pk, {}) for persona in personas}


def avances_cargo(delegacion_id, periodo):
    """Evidencias aprobadas por (delegación, cargo) e ítem: el avance que comparte todo el cargo."""
    filas = Actividad.puntuables(en_periodo(Actividad.objects.filter(item__delegacion_id=delegacion_id) if delegacion_id is not None
                       else Actividad.objects.all(), periodo))
    resultado = defaultdict(dict)
    for fila in filas.values('item__delegacion_id', 'item__cargo_id', 'item_id').annotate(n=Count('pk')):
        resultado[(fila['item__delegacion_id'], fila['item__cargo_id'])][fila['item_id']] = fila['n']
    return resultado


def conteos(queryset):
    estados = dict(queryset.values('evidencia__estado').annotate(n=Count('pk')).values_list('evidencia__estado', 'n'))
    return {'total': sum(estados.values()), 'aprobadas': estados.get(Evidencia.Estado.APROBADA, 0),
            'pendientes': estados.get(Evidencia.Estado.PENDIENTE, 0),
            'rechazadas': estados.get(Evidencia.Estado.RECHAZADA, 0),
            'sin_evidencia': estados.get(None, 0)}


def perfil(funcionario, periodo):
    """Cumplimiento propio: sus asignaciones vigentes y sus propias evidencias aprobadas.

    La plantilla del cargo (``MetaItem``) no es la base personal. ``total`` ya es el
    resultado individual, de modo que el ajuste de felicitaciones y reclamos (+10/−30,
    límite 0–120) se aplica sobre él. Un traslado no resucita el avance de ítems
    anteriores: ``asignaciones_de`` solo devuelve las filas del alcance vigente.
    """
    actividades = Actividad.objects.filter(funcionario=funcionario)
    filas = filas_propias([funcionario], periodo)[funcionario.pk]
    total = total_filas(filas)
    return {'persona': funcionario, 'filas': filas, 'total': total,
            'reconocimiento': ajuste_de_funcionario(funcionario, total, periodo),
            'conteos': conteos(en_periodo(actividades, periodo))}


def equipo_delegacion(delegacion_id, periodo):
    """Resultado de cada persona con sus propias metas y avances, y su promedio.

    El total del equipo es el promedio de los totales individuales: nadie arrastra el
    avance de un compañero del cargo. El reconocimiento conserva sus argumentos y el
    contrato ``incluir_meta=False`` de las vistas de equipo.
    """
    personal = list(personal_activo(delegacion_id).select_related('cargo').order_by('first_name', 'last_name', 'pk'))
    reconocimientos = conteos_por_grupo([(persona.pk, delegacion_id) for persona in personal], periodo)
    propias = filas_propias(personal, periodo)
    equipo = []
    for persona in personal:
        filas = propias[persona.pk]
        total = total_filas(filas)
        equipo.append({'funcionario': persona, 'total': total,
                       'reconocimiento': ajuste_de_funcionario(
                           persona, total, periodo, delegacion_id,
                           conteos=reconocimientos[(persona.pk, delegacion_id)],
                           incluir_meta=False)})
    return {'equipo': equipo, 'total': promedio(e['total'] for e in equipo)}


def disponibilidad_por_funcionario(funcionarios, periodo):
    """Proporción disponible solo para personas del alcance con ausencias hábiles."""
    if not funcionarios or periodo is None:
        return {}
    inicio, fin = periodo.fecha_inicio.toordinal(), periodo.fecha_fin.toordinal()
    habiles = {dia for dia in range(inicio, fin + 1) if date.fromordinal(dia).weekday() < 5}
    if not habiles:
        return {}

    ausencias = Ausencia.objects.filter(
        funcionario_id__in=funcionarios, fecha_inicio__lte=periodo.fecha_fin,
    ).order_by().values_list('funcionario_id', 'fecha_inicio', 'dias')
    descontados = defaultdict(set)
    for funcionario_id, fecha_inicio, dias in ausencias:
        desde = fecha_inicio.toordinal()
        # «dias» cuenta días calendario, incluido el de inicio.
        coincidencias = habiles.intersection(range(max(inicio, desde), min(fin + 1, desde + dias)))
        if coincidencias:
            descontados[funcionario_id].update(coincidencias)
    return {pk: (len(habiles) - len(dias), len(habiles)) for pk, dias in descontados.items()}


def filas_propias(funcionarios, periodo):
    """Filas de cumplimiento de cada persona con su propio avance, en lote.

    Reutiliza ``avances_propios`` (una consulta por lote) y combina las lecturas acotadas
    de ``asignaciones_de`` en una sola consulta, como ``equipo_delegacion``: nunca una
    consulta por miembro. La clave del resultado es el pk de cada funcionario.
    """
    personas = list(funcionarios)
    avances = avances_propios(personas, periodo)
    consulta = None
    for persona in personas:
        propia = asignaciones_de(persona, periodo)
        consulta = propia if consulta is None else consulta | propia
    asignaciones = defaultdict(list)
    for asignacion in ([] if consulta is None else consulta):
        asignaciones[asignacion.funcionario_id].append(asignacion)
    disponibilidad = disponibilidad_por_funcionario(asignaciones, periodo)
    return {persona.pk: calcular_filas(asignaciones.get(persona.pk, []), avances.get(persona.pk, {}),
                                      disponibilidad=disponibilidad.get(persona.pk))
            for persona in personas}


def resumen_global(periodo, delegacion_id=None):
    """Carga mínima de claves, no nombres/correos; devuelve solo grupos y cifras.

    Cada persona aporta su propio resultado: sus asignaciones vigentes y sus avances
    aprobados. El cargo y la delegación promedian esos resultados individuales; sin
    asignación propia el aporte es cero y nadie arrastra el avance de un compañero.
    """
    personal = list(personal_activo(delegacion_id).only('pk', 'delegacion_id', 'cargo_id'))
    resultados = filas_propias(personal, periodo)
    totales = defaultdict(list)
    for persona in personal:
        grupo = (persona.delegacion_id, persona.cargo_id)
        totales[grupo].append(total_filas(resultados[persona.pk]))
    delegaciones = Delegacion.objects.order_by('nombre', 'pk')
    if delegacion_id is not None:
        delegaciones = delegaciones.filter(pk=delegacion_id)
    resultado = []
    for delegacion in delegaciones:
        cargos = []
        for grupo, valores in totales.items():
            if grupo[0] == delegacion.pk:
                # El nombre del cargo no depende de que exista una pauta.
                cargos.append({'cargo_id': grupo[1], 'total': promedio(valores), 'numero': len(valores)})
        resultado.append({'delegacion': delegacion, 'cargos': cargos,
                          'numero': sum(c['numero'] for c in cargos),
                          'total': promedio(v for grupo, valores in totales.items()
                                            if grupo[0] == delegacion.pk for v in valores)})
    nombres = dict(Cargo.objects.values_list('pk', 'nombre'))
    for delegacion in resultado:
        for cargo in delegacion['cargos']:
            cargo['nombre'] = nombres.get(cargo.pop('cargo_id'), 'Sin cargo')
    return resultado


def funcionario_delegacion(delegado, pk):
    return get_object_or_404(Usuario.objects.select_related('cargo', 'delegacion'),
                             pk=pk, rol=Rol.FUNCIONARIO, delegacion_id=delegado.delegacion_id)


def compromisos_de(usuario):
    """Alcance de «Mis compromisos» (S23c): el dueño ve lo suyo; el Delegado, los
    compromisos de los funcionarios de su delegación; Coordinador y Administrador, todos."""
    consulta = Solicitud.objects.all()
    if usuario.rol == Rol.FUNCIONARIO:
        return consulta.filter(funcionario=usuario)
    if usuario.rol == Rol.DELEGADO:
        if usuario.delegacion_id is None:
            return consulta.none()
        return consulta.filter(funcionario__delegacion_id=usuario.delegacion_id)
    return consulta


def contexto_compromisos(usuario, parametros):
    """Páginas estilo Tubo para la pestaña «Mis compromisos» (S23c).

    Toda la pestaña comparte el alcance del rol, incluídos los retirados: el
    retiro (S23d) solo los saca del listado público, nunca de esta pestaña."""
    from actividades.alertas import cargar_configuracion
    from django.core.paginator import Paginator

    pagina_valor = parametros.get('compromiso_pagina', '1')
    if (not pagina_valor.isascii() or not pagina_valor.isdecimal()
            or len(pagina_valor) > 9 or int(pagina_valor) < 1):
        raise BadRequest('Página de compromisos inválida.')
    filas = compromisos_de(usuario).select_related('funcionario', 'item__cargo')
    # L26b: el acceso desde el detalle del funcionario llega prefiltrado; el
    # filtro respeta el alcance del rol (identificador no amplía acceso).
    persona = identificador(parametros.get('funcionario', ''))
    if persona:
        filas = filas.filter(funcionario_id=persona)
    filas = filas.order_by('fecha_limite', 'pk')
    configuracion = cargar_configuracion()
    pagina = Paginator(filas, 20).get_page(int(pagina_valor))
    for compromiso in pagina:
        # Misma clasificación de plazo que el seguimiento del Tubo.
        compromiso.configuracion_alertas = configuracion
        compromiso.retirado = compromiso.estado == Solicitud.Estado.RETIRADO
    return {'compromisos': pagina, 'total': filas.count()}


def tubo(usuario, periodo, parametros):
    from .lectura_tubo import listado_tubo, seleccion_cargo
    from .seguimiento import validar_filtros
    validar_filtros(usuario, parametros)
    from django.core.paginator import Paginator

    cargo_id, cargos = seleccion_cargo(usuario, parametros)
    seccion = parametros.get('seccion')
    if seccion is None:
        seccion = 'realizadas' if any(parametros.get(k) for k in ('codigo', 'item', 'estado', 'funcionario', 'pagina')) else 'tubo'
    if seccion not in ('tubo', 'realizadas', 'mis', 'compromisos') or (seccion == 'mis' and usuario.rol != Rol.FUNCIONARIO):
        raise BadRequest('Sección inválida para este alcance.')
    globales = usuario.rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR)
    item = identificador(parametros.get('item', ''))
    funcionario = identificador(parametros.get('funcionario', ''))
    estado = parametros.get('estado', '')
    if estado not in ('', 'sin_evidencia', *Evidencia.Estado.values) or (globales and funcionario):
        raise BadRequest('Filtro inválido para este alcance.')
    comun = {'seccion': seccion, 'globales': globales, 'cargos': cargos,
             'f_cargo': str(cargo_id or ''), 'es_delegado': usuario.rol == Rol.DELEGADO,
             'filtrado': any(v for k, v in parametros.items() if k not in ('seccion', 'periodo'))}
    if usuario.rol == Rol.DELEGADO:
        # Acceso real a la cola de evidencias por verificar; nunca cuenta Solicitud.
        comun['pendientes_verificacion'] = bandeja_revision(usuario, 'evidencia').count()
    if seccion == 'tubo':
        from .seguimiento import contexto as contexto_seguimiento
        comun['seguimiento'] = contexto_seguimiento(usuario, parametros)
        return comun
    if seccion == 'compromisos':
        comun.update(contexto_compromisos(usuario, parametros))
        return comun
    base = en_periodo(listado_tubo(usuario, Actividad, cargo_id), periodo)
    if seccion == 'mis':
        base = base.filter(funcionario=usuario)
    else:
        # T7/S8: la pestaña publica toda actividad ingresada al Tubo aunque su
        # evidencia siga pendiente o sin entregar; el estado se muestra y filtra.
        base = base.filter(ingresa_agenda=True)
    # Todas las opciones parten del mismo queryset que las filas, nunca del catálogo global.
    items = list(base.order_by('item__nombre', 'item_id').values('item_id', 'item__nombre').distinct())
    funcionarios = [] if globales else list(base.order_by('funcionario__first_name', 'funcionario_id').values(
        'funcionario_id', 'funcionario__first_name', 'funcionario__last_name').distinct())
    estados = list(base.order_by().values_list('evidencia__estado', flat=True).distinct())
    codigo = parametros.get('codigo', '').strip().upper()
    filtrado = base
    if codigo:
        filtrado = filtrado.filter(codigo__icontains=codigo)
    if item:
        filtrado = filtrado.filter(item_id=item)
    if funcionario:
        filtrado = filtrado.filter(funcionario_id=funcionario)
    if estado:
        filtrado = filtrado.filter(evidencia__estado=None if estado == 'sin_evidencia' else estado)
    contexto = {'globales': globales, 'codigo': codigo,
                'cargos': cargos, 'f_cargo': str(cargo_id or ''),
                'filtrado': any(parametros.get(k) for k in ('codigo', 'item', 'estado', 'funcionario',
                                                           'solicitud_estado', 'solicitud_urgencia')) or 'cargo' in parametros,
                'historico_filtrado': any(parametros.get(k) for k in ('codigo', 'item', 'estado', 'funcionario', 'pagina')),
                'es_delegado': usuario.rol == Rol.DELEGADO,
                'items': items, 'funcionarios': funcionarios,
                'estados': [e or 'sin_evidencia' for e in estados],
                'f_item': str(item or ''), 'f_funcionario': str(funcionario or ''), 'f_estado': estado}
    if globales:
        contexto['conteos'] = conteos(filtrado)
        contexto['grupos'] = list(filtrado.values('item__nombre', 'evidencia__estado').annotate(
            numero=Count('pk')).order_by('item__nombre', 'evidencia__estado'))
    else:
        contexto['actividades'] = filtrado.select_related('funcionario', 'item__cargo', 'evidencia').order_by('-fecha', '-pk')
    contexto.update(comun)
    return contexto
