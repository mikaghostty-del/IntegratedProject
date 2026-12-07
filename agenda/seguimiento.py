"""Additive operational read model; never contributes to goal calculations."""
from django.core.exceptions import BadRequest
from django.core.paginator import Paginator
from django.db.models import Count, OuterRef, Q, Subquery
from django.utils import timezone

from .lectura_tubo import listado_tubo, seleccion_cargo
from actividades.models import Solicitud
from actividades.alertas import cargar_configuracion, cierre_fuera_de_plazo, condiciones_plazo
from cuentas.validadores import Rol

URGENCIAS = (('vencida', 'Vencida'), ('por_vencer', 'Por vencer · hoy a 7 días'),
             ('en_plazo', 'En plazo'), ('realizado', 'Realizado · sin alerta'))


def validar_filtros(usuario, parametros):
    """Validaciones sin consultas, también para parámetros de pestañas inactivas."""
    estado = parametros.get('solicitud_estado', '')
    urgencia = parametros.get('solicitud_urgencia', '')
    pagina = parametros.get('solicitud_pagina', '1')
    if (estado not in ('', *Solicitud.Estado.values)
            or urgencia not in ('', *dict(URGENCIAS))
            or not pagina.isascii() or not pagina.isdecimal()
            or len(pagina) > 9 or int(pagina) < 1):
        raise BadRequest('Filtro de solicitudes inválido.')
    globales = usuario.rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR)
    busqueda = parametros.get('solicitud_busqueda', '').strip()
    territorio = parametros.get('solicitud_territorio', '').strip()
    area = parametros.get('solicitud_area', '').strip()
    origen = parametros.get('solicitud_origen', '')
    responsable = parametros.get('solicitud_funcionario', '')
    if origen not in ('', *Solicitud.Origen.values):
        raise BadRequest('Origen de solicitud inválido.')
    if globales and any((busqueda, territorio, area, origen, responsable)):
        # No permitir sondeos de identidad mediante agregados filtrados.
        raise BadRequest('Filtros privados no disponibles para este rol.')
    if responsable and (not responsable.isascii() or not responsable.isdecimal()
                        or len(responsable) > 9):
        raise BadRequest('Responsable de solicitud inválido.')


def contexto(usuario, parametros):
    validar_filtros(usuario, parametros)
    estado = parametros.get('solicitud_estado', '')
    urgencia = parametros.get('solicitud_urgencia', '')
    pagina = parametros.get('solicitud_pagina', '1')
    globales = usuario.rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR)
    cargo_id, _ = seleccion_cargo(usuario, parametros)
    # S23d: los retirados abandonan el listado público del Tubo; siguen visibles
    # solo en «Mis compromisos», que usa otro alcance completo.
    base = listado_tubo(usuario, Solicitud, cargo_id).exclude(
        estado=Solicitud.Estado.RETIRADO)
    busqueda = parametros.get('solicitud_busqueda', '').strip()
    territorio = parametros.get('solicitud_territorio', '').strip()
    area = parametros.get('solicitud_area', '').strip()
    origen = parametros.get('solicitud_origen', '')
    responsable = parametros.get('solicitud_funcionario', '')
    funcionarios = None
    if not globales:
        from cuentas.models import Usuario
        funcionarios = Usuario.objects.filter(pk__in=base.values('funcionario_id')).order_by(
            'first_name', 'last_name', 'pk')
        if responsable and (not responsable.isascii() or not responsable.isdecimal()
                            or len(responsable) > 9
                            or not funcionarios.filter(pk=int(responsable)).exists()):
            raise BadRequest('Responsable de solicitud inválido.')
    configuracion = cargar_configuracion()
    condiciones = condiciones_plazo(configuracion, hoy=timezone.localdate())
    urgencias = tuple((valor, f'Por vencer · hoy a {configuracion.dias_anticipacion} días'
                       if valor == 'por_vencer' else etiqueta) for valor, etiqueta in URGENCIAS)
    avisos = base.aggregate(**{clave: Count('pk', filter=condicion)
                               for clave, condicion in condiciones.items()})
    realizadas = avisos['realizado']
    if busqueda:
        # La búsqueda completa con la instantánea de la organización: es un dato
        # por registro y el alcance ya está aplicado sobre ``base``.
        coincidencias = (Q(descripcion__icontains=busqueda) | Q(contacto__icontains=busqueda)
                         | Q(organizacion_nombre__icontains=busqueda))
        codigo = busqueda.upper().removeprefix('SOL-')
        if codigo.isascii() and codigo.isdecimal() and len(codigo) <= 18:
            coincidencias |= Q(pk=int(codigo))
        base = base.filter(coincidencias)
    if territorio:
        base = base.filter(territorio__icontains=territorio)
    if area:
        base = base.filter(area_persona__icontains=area)
    if origen:
        base = base.filter(origen=origen)
    if responsable:
        base = base.filter(funcionario_id=int(responsable))
    if estado:
        base = base.filter(estado=estado)
    if urgencia:
        base = base.filter(condiciones[urgencia])
    resultado = {'globales': globales, 'estado': estado, 'urgencia': urgencia,
                 # Retirado (S23d) queda fuera del seguimiento público: la opción
                 # del filtro no se ofrece para que no prometa resultados vacíos.
                 'estados': [opcion for opcion in Solicitud.Estado.choices
                             if opcion[0] != Solicitud.Estado.RETIRADO],
                 'urgencias': urgencias,
                 'configuracion': configuracion,
                 'avisos': avisos, 'realizadas': realizadas, 'total': base.count(),
                 'preservados': [(k, v) for k, valores in parametros.lists()
                                if k not in ('solicitud_estado', 'solicitud_urgencia', 'solicitud_pagina')
                                for v in valores]}
    if globales:
        # Only grouped scalar counts cross the global presentation boundary.
        conteos = dict(base.order_by().values_list('estado').annotate(n=Count('pk')))
        opciones = [opcion for opcion in Solicitud.Estado.choices
                    if opcion[0] != Solicitud.Estado.RETIRADO]
        resultado['por_estado'] = [(etiqueta, conteos.get(valor, 0))
                                   for valor, etiqueta in opciones]
        resultado['por_plazo'] = [(etiqueta, base.filter(condiciones[valor]).count())
                                  for valor, etiqueta in urgencias]
    else:
        resultado.update(busqueda=busqueda, territorio=territorio, area=area,
                         origen=origen, funcionario=responsable,
                         funcionarios=funcionarios, origenes=Solicitud.Origen.choices)
        from actividades.solicitudes import MovimientoSolicitud
        movimientos = MovimientoSolicitud.objects.filter(solicitud_id=OuterRef('pk'))
        if usuario.rol != Rol.DELEGADO:
            # El listado del equipo no habilita lectura de avances privados.
            movimientos = movimientos.filter(solicitud__funcionario_id=usuario.pk)
        movimientos = movimientos.order_by('-creada_en', '-pk')
        base = base.annotate(
            ultimo_avance=Subquery(movimientos.values('detalle')[:1]),
            ultimo_avance_fecha=Subquery(movimientos.values('creada_en')[:1]))
        filas = base.select_related('funcionario', 'item__cargo', 'actividad').order_by('fecha_limite', 'pk')
        resultado['pagina'] = Paginator(filas, 20).get_page(int(pagina))
        for solicitud in resultado['pagina']:
            solicitud.configuracion_alertas = configuracion
            # Misma visibilidad que el acceso al detalle, no la consulta de equipo.
            solicitud.cierre_fuera_de_plazo = (
                (usuario.rol == Rol.DELEGADO or solicitud.funcionario_id == usuario.pk)
                and cierre_fuera_de_plazo(solicitud)
            )
    return resultado
