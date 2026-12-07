"""Listado, alta, detalle, asignación, transiciones de estado y cierre de
inscripciones (S1-S7, S9, S10, RN-14).

El listado es la entrada al proceso y tiene el mismo alcance que el detalle:
Administrador y Coordinador ven todo, el Delegado su delegación y el Funcionario
solo las inscripciones que tiene asignadas o que registró bajo su asignación de
cierre (REQ-10, REQ-11, REQ-13). El detalle es la pantalla de trabajo: ofrece la
asignación al Delegado, las acciones de estado a quien puede ejecutarlas y la
constancia histórica del punto ya confirmado. Desde T3 de esta ronda el Delegado
también puede quitar la anulación y volver al estado anterior que registre la
auditoría (S2, S5): es una acción propia, con su propia ruta POST. Cada acción es un POST con
redirección al detalle, que informa el resultado con un mensaje; las
validaciones reales viven en ``beneficios.entregas``, ``beneficios.asignaciones``
y ``beneficios.cierres``, no en la vista.

Desde T1 del cierre por asignación, el punto del beneficio se decide al cerrar la
asignación de inscripciones (:mod:`beneficios.cierres`) y no por cada menor
entregado: la ruta de confirmación por inscripción se retiró y lo ya confirmado
se conserva solo como historial.

Con el flujo de cobertura encendido (``BENEFICIOS_FLUJO_DELEGACION``), el alta
pide el alcance del beneficio y lo escribe con su cobertura (S1), la inscripción
queda vinculada a la cobertura de su delegación (S3) y el Delegado suma en su
cobertura los cargos y Funcionarios que pueden inscribir (S2) desde la pantalla
de habilitación. En ese flujo el Funcionario inscribe en el beneficio que hoy lo
habilita, sin asignación de cierre, y la ficha no ofrece validar, entregar ni
asignar porque son tareas del Funcionario fuera del SGR (S5). El listado y el
reporte solo ofrecen beneficios con cobertura en el alcance del actor: un
beneficio histórico sin cobertura no se infiere. Apagado, todas estas pantallas
conservan su comportamiento anterior.

Desde T4 el Delegado cierra manualmente la inscripción de su cobertura desde
:func:`cierre_cobertura`: la pantalla ofrece un ítem por cargo participante y el
servicio escribe el cierre y una actividad por Funcionario autor, con la
delegación y la selección comprobadas de nuevo en el servidor. Sin el flujo
encendido la ruta no existe y el listado no la ofrece.
"""

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from urllib.parse import urlencode
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from actividades.permisos import exigir_roles
from cuentas.validadores import Rol
from organizacion.comunitarias import actor_vigente
from organizacion.models import Delegacion

from . import (cierre_cobertura as servicio_cierre_cobertura, cierres, coberturas,
               consultas, duplicados, entregas, reportes)
from .asignaciones import (MENSAJE_ASIGNACION_FUERA_DEL_FLUJO,
                           MENSAJE_SIN_ASIGNACION, asignar_funcionario)
from .coberturas import COBERTURA_AJENA, COBERTURA_NO_EXISTE
from .formularios import (FormularioAsignacion, FormularioAsignacionCierre,
                          FormularioCierreCobertura, FormularioFestividad,
                          FormularioHabilitacion, FormularioInscripcion)
from .models import (SIN_HABILITACION, AsignacionCierre, CoberturaDelegacion,
                     Festividad, Inscripcion)
from .privacidad import puede_ver_rut_completo, rut_visible

#: Roles del alta directa, sin asignación de cierre (S5, RN-17). El Funcionario
#: inscribe solo bajo su asignación de cierre abierta (S1, S2) y esa excepción se
#: resuelve en la vista, no en esta tupla.
ROLES_QUE_CREAN = (Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO)
#: Roles con acceso al reporte agregado (REQ-12, REQ-13): el Funcionario no.
ROLES_QUE_VEN_REPORTE = (Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO)
#: Cabecera con la que el listado pide el contenido para su panel lateral.
#: No es un permiso ni una ruta: solo elige la respuesta sin la navegación.
CABECERA_PANEL = 'X-Beneficios-Panel'


@exigir_roles(Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO)
@require_http_methods(['GET', 'POST'])
def inscribir(request):
    """Pantalla de alta directa y alta del Funcionario bajo su cierre (S1, RN-17).

    Administración, Coordinación y Delegación inscriben como siempre. El
    Funcionario entra por su asignación de cierre abierta o, con el flujo por
    cobertura encendido, por el beneficio que hoy lo habilita; sin ninguna de las
    dos el rechazo es el mismo 403 de antes, también por URL directa.
    """
    actor = actor_vigente(request.user)
    flujo = consultas.flujo_delegacion_activo()
    if actor.rol == Rol.FUNCIONARIO:
        if flujo:
            if not CoberturaDelegacion.habilitadas_para(actor).exists():
                raise PermissionDenied(SIN_HABILITACION)
        elif not cierres.asignaciones_abiertas(actor).exists():
            raise PermissionDenied(cierres.MENSAJE_SIN_ASIGNACION)
    if request.method == 'POST':
        if (actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO)
                and 'delegacion' in request.POST
                and request.POST['delegacion'] != str(actor.delegacion_id)):
            # Igual que en organizaciones comunitarias: la delegación del POST no
            # puede cambiar el alcance de la cuenta que inscribe.
            raise PermissionDenied('No puede inscribir en otra delegación.')
        form = FormularioInscripcion(request.POST, actor=actor)
        if form.is_valid():
            try:
                inscripcion = form.guardar(actor=actor)
            except ValidationError as error:
                if 'RUT ya ingresado' in ' '.join(error.messages):
                    duplicados.registrar_desde_formulario(form, actor=actor)
                    form.add_error('rut', 'RUT ya ingresado.')
                else:
                    form.add_error(None, ' '.join(error.messages))
            except IntegrityError:
                # Otra alta simultánea del mismo RUT ganó la carrera: el intento
                # rechazado queda registrado igual, fuera de la transacción.
                duplicados.registrar_desde_formulario(form, actor=actor)
                form.add_error('rut', 'RUT ya ingresado.')
            else:
                messages.success(
                    request, f'Inscripción {inscripcion.codigo} registrada correctamente.')
                return redirect('beneficios:inscripcion_crear')
        elif form.duplicado_detectado:
            # El duplicado se detecta al validar y el alta no llega a escribir: el
            # intento se guarda aquí para que el rechazo deje constancia (RN-01).
            duplicados.registrar_desde_formulario(form, actor=actor)
    else:
        form = FormularioInscripcion(actor=actor)
    return render(request, 'beneficios/inscripcion_form.html',
                  {'form': form, 'actor': actor})


@exigir_roles(Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO)
@require_http_methods(['GET'])
def listado(request):
    """Inscripciones al alcance del actor, con filtros y búsqueda (REQ-10, REQ-11).

    El listado muestra el RUT enmascarado y no expone el folio RSH: el RUT
    completo queda en el detalle y solo para Administración, el Delegado de esa
    delegación y quien registró la inscripción (REQ-13, sección 3).
    """
    actor = actor_vigente(request.user)
    if 'festividad_buscar' in request.GET:
        return _ir_a_festividad(request, actor)
    filtros = consultas.leer_filtros(request.GET)
    pedidos = dict(filtros)
    activas = _festividades_activas()
    visibles = list(consultas.festividades_visibles(actor))
    # Se visualiza una festividad a la vez. Sin una elección válida se abre la
    # que concentra más inscripciones del alcance; ante empate, la que está en
    # ventana de inscripción y, después, la más reciente.
    if visibles and not any(filtros['festividad'] == str(f.pk) for f in visibles):
        filtros['festividad'] = str(_festividad_por_omision(actor, visibles, activas).pk)
    inscripciones = consultas.filtrar(inscripciones_visibles(actor), filtros)
    pagina = Paginator(inscripciones, 25).get_page(request.GET.get('page'))
    contexto = {
        'actor': actor,
        'pagina': pagina,
        'total_resultados': pagina.paginator.count,
        # Lo que la persona eligió; la festividad por omisión no cuenta como filtro.
        'hay_filtros': consultas.hay_filtros(pedidos),
        'filtros': filtros,
        # Cifras y festividad destacada de la cabecera: salen de la misma consulta
        # ya acotada al rol y a los filtros, sin datos nuevos.
        'resumen': _resumen(inscripciones),
        'alcance_resumen': _alcance_del_resumen(actor),
        'festividad_resumen': _festividad_destacada(filtros, activas),
        'festividades_activas': len(activas),
        'festividad_en_ventana': any(filtros['festividad'] == str(f.pk) for f in activas),
        'hay_filtro_festividad': pedidos['festividad'].isdigit(),
        # La ficha de una fila no se precarga: llega al panel lateral solo
        # después de que la persona elige «Ver detalle» (S1).
        'puede_crear': _puede_crear(actor),
        'puede_ver_reporte': actor.rol in ROLES_QUE_VEN_REPORTE,
        'puede_ver_cierres': actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO),
        # La habilitación de la inscripción es del Delegado, y solo existe con
        # el flujo de cobertura encendido (S2).
        'puede_habilitar': (consultas.flujo_delegacion_activo()
                            and actor.rol == Rol.DELEGADO),
        # El cierre por cobertura es del Delegado y solo existe con el flujo
        # encendido (S4): apagado, el listado conserva su enlace histórico.
        'puede_cerrar_cobertura': (consultas.flujo_delegacion_activo()
                                   and actor.rol == Rol.DELEGADO),
    }
    contexto.update(consultas.opciones(actor))
    contexto['selector_festividades'] = _selector_festividades(
        request.GET, filtros, contexto['festividades'], activas)
    return render(request, 'beneficios/inscripcion_listado.html', contexto)


def _festividad_por_omision(actor, visibles, activas):
    """Festividad que abre el listado cuando no se eligió una."""
    cantidades = dict(inscripciones_visibles(actor).order_by()
                      .values_list('festividad_id').annotate(total=Count('pk')))
    en_ventana = {f.pk for f in activas}
    # ``visibles`` ya viene de la más reciente a la más antigua: max conserva
    # la primera ante un empate completo.
    return max(visibles, key=lambda f: (cantidades.get(f.pk, 0), f.pk in en_ventana))


def _ir_a_festividad(request, actor):
    """Traduce el nombre escrito en el buscador a la festividad visible que coincide.

    Vacío vuelve a la festividad por omisión; un nombre parcial toma la primera
    festividad visible que lo contiene. Sin coincidencia se avisa y no se filtra.
    """
    texto = request.GET.get('festividad_buscar', '').strip()[:150].lower()
    destino = {campo: valor for campo, valor in request.GET.items()
               if campo not in ('festividad', 'festividad_buscar', 'page') and valor}
    if texto:
        visibles = list(consultas.festividades_visibles(actor))
        elegida = (next((f for f in visibles if str(f).lower() == texto), None)
                   or next((f for f in visibles if texto in str(f).lower()), None))
        if elegida is None:
            messages.warning(request, 'No hay una festividad que coincida con lo escrito.')
        else:
            destino['festividad'] = elegida.pk
    url = reverse('beneficios:inscripcion_listado')
    return redirect(f'{url}?{urlencode(destino)}' if destino else url)


def _selector_festividades(parametros, filtros, festividades, activas):
    """Opciones del buscador de festividad, sin perder los demás filtros.

    Cada enlace conserva la búsqueda, delegación, estado y rango de edad, y
    vuelve a la primera página porque cambia el conjunto listado.
    """
    base = {campo: valor for campo, valor in parametros.items()
            if campo not in ('festividad', 'page') and valor}
    en_ventana = {festividad.pk for festividad in activas}

    def enlace(valor):
        consulta = dict(base, festividad=valor) if valor else base
        return '?' + urlencode(consulta) if consulta else '?'

    opciones = []
    for festividad in festividades:
        opciones.append({'nombre': str(festividad), 'url': enlace(str(festividad.pk)),
                         'activa': filtros['festividad'] == str(festividad.pk),
                         'en_ventana': festividad.pk in en_ventana})
    return opciones


def _puede_crear(actor):
    """Alta disponible: dirección y coordinación siempre; el Funcionario con cierre.

    Con el flujo por cobertura el Funcionario no depende de una asignación de
    cierre, sino de estar habilitado en al menos un beneficio (CA-03).
    """
    if actor.rol in ROLES_QUE_CREAN:
        return True
    if actor.rol == Rol.FUNCIONARIO:
        if consultas.flujo_delegacion_activo():
            return CoberturaDelegacion.habilitadas_para(actor).exists()
        return cierres.asignaciones_abiertas(actor).exists()
    return False


def _resumen(inscripciones):
    """Cifras de la cabecera sobre la consulta ya acotada y filtrada (REQ-10, REQ-13).

    Son estados reales del modelo más las altas del día y el avance del proceso:
    una consulta agregada sobre el mismo alcance del listado, para que las cifras
    de la cabecera y la tabla no puedan discrepar. El avance es un porcentaje
    calculado, no un valor de ejemplo, y desaparece cuando no hay inscripciones.
    """
    conteos = inscripciones.aggregate(
        total=Count('pk'),
        hoy=Count('pk', filter=Q(creado_en__date=timezone.localdate())),
        validadas=Count('pk', filter=Q(estado=Inscripcion.Estado.VALIDADA)),
        entregadas=Count('pk', filter=Q(estado=Inscripcion.Estado.ENTREGADA)),
        anuladas=Count('pk', filter=Q(estado=Inscripcion.Estado.ANULADA)))
    entregadas_o_validadas = conteos['validadas'] + conteos['entregadas']
    conteos['avance'] = (round(entregadas_o_validadas * 100 / conteos['total'], 1)
                         if conteos['total'] else None)
    return conteos


def _festividades_activas():
    """Festividades vigentes hoy: activas y dentro de su ventana de inscripción."""
    hoy = timezone.localdate()
    return list(Festividad.objects.filter(
        activa=True,
        apertura_inscripcion__lte=hoy,
        cierre_inscripcion__gte=hoy,
    ).order_by('-anio', 'nombre'))


def _festividad_destacada(filtros, activas):
    """Festividad que la cabecera puede destacar sin inventar una activa.

    Con filtro de festividad se muestra la filtrada, aunque no esté en ventana:
    es la que acota las cifras. Sin filtro solo se destaca una festividad activa
    cuando es la única; con varias o con ninguna se informa ese estado en vez de
    elegir una y confundir sus cifras con las de todo el listado.
    """
    if filtros['festividad'].isdigit():
        return Festividad.objects.filter(pk=int(filtros['festividad'])).first()
    return activas[0] if len(activas) == 1 else None


def _alcance_del_resumen(actor):
    """Texto que declara sobre qué se cuentan las cifras del encabezado (REQ-13)."""
    if actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        return 'todas las delegaciones'
    if actor.rol == Rol.DELEGADO:
        return f'la delegación {actor.delegacion.nombre}'
    return 'solo las inscripciones asignadas a tu cuenta'


def inscripciones_visibles(actor):
    """Alcance de lectura del detalle: el de la delegación o el propio (REQ-13).

    El Funcionario ve lo que tiene asignado y también lo que registró bajo su
    asignación de cierre o en una cobertura: son los menores que él cargó, no
    datos de otra cuenta.
    """
    consulta = Inscripcion.objects.select_related(
        'persona', 'festividad', 'delegacion', 'rango_edad', 'tramo_rsh',
        'agrupacion', 'creado_por', 'funcionario_asignado', 'asignado_por',
        'asignacion_cierre', 'cobertura')
    if actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        return consulta
    if actor.rol == Rol.DELEGADO:
        return consulta.filter(delegacion_id=actor.delegacion_id)
    return consulta.filter(Q(funcionario_asignado_id=actor.pk)
                           | Q(asignacion_cierre__funcionario_id=actor.pk)
                           | Q(creado_por_id=actor.pk))


def obtener_inscripcion(actor, pk):
    """404 si no existe; 403 si existe pero queda fuera del alcance del actor."""
    inscripcion = inscripciones_visibles(actor).filter(pk=pk).first()
    if inscripcion is None:
        if Inscripcion.objects.filter(pk=pk).exists():
            raise PermissionDenied('La inscripción no está a su alcance.')
        raise Http404('La inscripción no existe.')
    return inscripcion


def _pasos_del_proceso(inscripcion, auditorias):
    """Los tres hitos visibles del proceso, con su fecha y su responsable.

    El avance termina en la entrega (S2): el punto del beneficio no es un paso
    del proceso porque se decide al cerrar la asignación de inscripciones,
    fuera de la ficha. Lo confirmado con el flujo anterior se sigue leyendo en
    su tarjeta de historial y no se presenta como una etapa de este recorrido.

    Un hito que no ocurrió queda pendiente: el detalle no adelanta estados ni
    muestra marcas de verificación que el sistema no registre. La validación se
    lee de la auditoría, que es la constancia real del cambio de estado.
    """
    validada = next((registro for registro in auditorias
                     if registro.estado_nuevo == Inscripcion.Estado.VALIDADA.label),
                    None)
    entrega = inscripcion if inscripcion.tiene_entrega() else None
    pasos = [
        {'nombre': 'Inscrita', 'hecho': True,
         'fecha': inscripcion.creado_en,
         'responsable': inscripcion.creado_por.get_full_name()},
        {'nombre': 'Validada',
         'hecho': inscripcion.estado in (Inscripcion.Estado.VALIDADA,
                                         Inscripcion.Estado.ENTREGADA),
         'fecha': validada.fecha if validada else None,
         # La auditoría sobrevive a la baja de la cuenta: sin actor no se
         # inventa un responsable.
         'responsable': (validada.actor.get_full_name()
                         if validada and validada.actor else '')},
        {'nombre': 'Entregada', 'hecho': bool(entrega),
         'fecha': entrega.entregado_en if entrega else None,
         'responsable': (entrega.entregado_por.get_full_name()
                         if entrega and entrega.entregado_por else '')},
    ]
    actual = next((paso['nombre'] for paso in pasos if not paso['hecho']), None)
    for paso in pasos:
        paso['actual'] = paso['nombre'] == actual
    return pasos


def contexto_detalle(actor, inscripcion, form=None):
    # La acción de asignar se ofrece solo al Delegado de esa delegación y
    # mientras la inscripción siga vigente (RN-18).
    puede_asignar = (actor.rol == Rol.DELEGADO
                     and actor.delegacion_id == inscripcion.delegacion_id
                     and inscripcion.permite_asignar())
    if puede_asignar and form is None:
        form = FormularioAsignacion(inscripcion=inscripcion)
    # Las acciones de estado se muestran solo a quien puede ejecutarlas ahora.
    destinos = entregas.destinos_disponibles(inscripcion, actor)
    auditorias = entregas.auditorias_de(inscripcion)
    return {'inscripcion': inscripcion,
            'form_asignacion': form if puede_asignar else None,
            'puede_validar': Inscripcion.Estado.VALIDADA in destinos,
            'puede_entregar': Inscripcion.Estado.ENTREGADA in destinos,
            'puede_anular': Inscripcion.Estado.ANULADA in destinos,
            # Quitar la anulación es una acción propia: su destino lo decide la
            # auditoría y se ofrece solo al Delegado de la delegación (S5).
            'puede_desanular': entregas.puede_desanular(inscripcion, actor),
            'rut_visible': rut_visible(actor, inscripcion),
            've_rut_completo': puede_ver_rut_completo(actor, inscripcion),
            'auditorias': auditorias,
            'pasos': _pasos_del_proceso(inscripcion, auditorias)}


def _pide_panel(request):
    """True si el listado pide el contenido para abrirlo en su panel lateral."""
    return request.headers.get(CABECERA_PANEL) == '1'


def _respuesta_detalle(request, actor, inscripcion, form=None):
    """Respuesta del detalle, compartida por la página y por el panel (S1).

    La página completa la arma ``inscripcion_detalle.html``; con la cabecera del
    panel la respuesta es solo ``_detalle_contenido.html`` más los avisos flash,
    que en la página completa pinta ``base.html``. El contenido es el mismo y el
    template también, así que un cambio de datos no puede quedar solo en una de
    las dos superficies. Incluye datos del menor: nunca se guarda en caché.
    """
    contexto = contexto_detalle(actor, inscripcion, form)
    if _pide_panel(request):
        respuesta = HttpResponse(
            render_to_string('includes/_mensajes.html', request=request)
            + render_to_string('beneficios/_detalle_contenido.html', contexto,
                               request=request))
    else:
        respuesta = render(request, 'beneficios/inscripcion_detalle.html', contexto)
    respuesta['Cache-Control'] = 'private, no-store'
    return respuesta


@exigir_roles(Rol.ADMINISTRADOR, Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO)
@require_http_methods(['GET'])
def detalle(request, pk):
    """Datos de la inscripción, su estado y la asignación actual."""
    actor = actor_vigente(request.user)
    inscripcion = obtener_inscripcion(actor, pk)
    return _respuesta_detalle(request, actor, inscripcion)


@exigir_roles(Rol.DELEGADO)
@require_POST
def asignar(request, pk):
    """Asignación desde el detalle; los demás roles reciben 403 por URL directa."""
    actor = actor_vigente(request.user)
    inscripcion = obtener_inscripcion(actor, pk)
    if not inscripcion.permite_asignar():
        messages.error(request, (
            MENSAJE_ASIGNACION_FUERA_DEL_FLUJO if inscripcion.tiene_cobertura()
            else MENSAJE_SIN_ASIGNACION))
        return redirect('beneficios:inscripcion_detalle', pk=inscripcion.pk)
    form = FormularioAsignacion(request.POST, inscripcion=inscripcion)
    if form.is_valid():
        try:
            asignar_funcionario(
                inscripcion, funcionario=form.cleaned_data['funcionario'], actor=actor)
        except ValidationError as error:
            form.add_error('funcionario', ' '.join(error.messages))
        else:
            messages.success(request, (
                f'Inscripción {inscripcion.codigo} asignada a '
                f'{form.cleaned_data["funcionario"].get_full_name()}.'))
            return redirect('beneficios:inscripcion_detalle', pk=inscripcion.pk)
    return _respuesta_detalle(request, actor, inscripcion, form)


def _aplicar_transicion(request, pk, accion, mensaje):
    """POST/redirect/GET común a validar, entregar, anular y desanular.

    El actor y su alcance se comprueban en el servicio: fuera de la delegación
    o fuera de la asignación el rechazo es 403, también por URL directa. Un
    cambio de estado que la secuencia no admite se informa en el detalle, sin
    alterar el registro. El mensaje de éxito puede nombrar el estado resultante
    —lo usa el regreso al estado anterior— y las acciones de siempre conservan
    su texto intacto.
    """
    actor = actor_vigente(request.user)
    inscripcion = obtener_inscripcion(actor, pk)
    try:
        aplicada = accion(inscripcion, actor=actor)
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
    else:
        messages.success(request, mensaje.format(
            codigo=inscripcion.codigo, estado=aplicada.estado_visible()))
    return redirect('beneficios:inscripcion_detalle', pk=inscripcion.pk)


@exigir_roles(Rol.DELEGADO, Rol.FUNCIONARIO)
@require_POST
def validar(request, pk):
    """Validar: Delegado de la delegación o Funcionario asignado (S7, L23)."""
    return _aplicar_transicion(
        request, pk, entregas.validar, 'Inscripción {codigo} validada.')


@exigir_roles(Rol.DELEGADO, Rol.FUNCIONARIO)
@require_POST
def entregar(request, pk):
    """Registrar la entrega con marca, fecha y responsable (S9, RN-23)."""
    return _aplicar_transicion(
        request, pk, entregas.entregar, 'Inscripción {codigo}: entrega registrada.')


@exigir_roles(Rol.DELEGADO)
@require_POST
def anular(request, pk):
    """Anular una inscripción sin entrega; exclusivo del Delegado (L22)."""
    return _aplicar_transicion(
        request, pk, entregas.anular, 'Inscripción {codigo} anulada.')


@exigir_roles(Rol.DELEGADO)
@require_POST
def desanular(request, pk):
    """Quitar la anulación y volver al estado anterior auditado (S2, S5, L2).

    Solo el Delegado de la delegación, por POST con CSRF y desde el detalle o su
    panel: es la misma ruta para las dos superficies, así que el panel no tiene
    un endpoint propio. El destino —Inscrita o Validada— lo decide
    :func:`beneficios.entregas.desanular` con el historial, no el POST.
    """
    return _aplicar_transicion(
        request, pk, entregas.desanular,
        'Inscripción {codigo} vuelve a «{estado}».')


@exigir_roles(*ROLES_QUE_CREAN)
@require_http_methods(['GET', 'POST'])
def alta_festividad(request):
    """Alta de la festividad que define el beneficio y su alcance (REQ-02, S1).

    Administración, Coordinación y Delegación crean la festividad; el
    Funcionario no alcanza ni por URL directa. Las reglas de ventana, evento,
    cupo y nombre único por año las aplica el modelo. Con el flujo de cobertura
    encendido el alta pide además el alcance y lo escribe en la misma
    transacción; el Delegado sigue a la habilitación de su nueva cobertura.
    """
    actor = actor_vigente(request.user)
    flujo = consultas.flujo_delegacion_activo()
    if request.method == 'POST':
        form = FormularioFestividad(request.POST, actor=actor, con_alcance=flujo)
        if form.is_valid():
            if not flujo:
                form.save()
                return redirect('beneficios:inscripcion_crear')
            try:
                festividad = coberturas.crear_festividad(
                    actor=actor, alcance=form.alcance_efectivo(),
                    **form.datos_del_alta())
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                cobertura = _cobertura_propia(festividad, actor)
                if cobertura is not None:
                    messages.success(request, (
                        f'Beneficio {festividad} creado: habilite quién puede '
                        'inscribir en su delegación.'))
                    return redirect(f'{reverse("beneficios:habilitaciones")}'
                                    f'?cobertura={cobertura.pk}')
                return redirect('beneficios:inscripcion_crear')
    else:
        form = FormularioFestividad(actor=actor, con_alcance=flujo)
    return render(request, 'beneficios/festividad_form.html', {
        'actor': actor, 'form': form,
    })


def _cobertura_propia(festividad, actor):
    """Cobertura que el Delegado acaba de crear para su delegación, si la hay."""
    if actor.rol != Rol.DELEGADO:
        return None
    return festividad.coberturas.filter(
        delegacion_id=actor.delegacion_id).first()


@exigir_roles(Rol.DELEGADO)
@require_http_methods(['GET', 'POST'])
def habilitaciones(request):
    """Habilitación de la inscripción por cargo y/o Funcionario (S2).

    Solo el Delegado, y solo en las coberturas de su delegación: la ruta no
    ofrece otra y el servicio lo vuelve a comprobar. El GET muestra lo ya
    habilitado y el POST suma fuentes antes de redirigir, así que recargar la
    página no repite la escritura. Sin el flujo de cobertura encendido no hay
    coberturas que habilitar y la pantalla no existe.
    """
    if not consultas.flujo_delegacion_activo():
        raise Http404('La habilitación de inscripción no está disponible.')
    actor = actor_vigente(request.user)
    disponibles = consultas.coberturas_visibles(actor)
    pedida = _cobertura_pedida(request)
    seleccionada = (obtener_cobertura(actor, pedida) if pedida is not None
                    else _unica_cobertura(disponibles))
    inicial = {'cobertura': seleccionada.pk} if seleccionada is not None else None
    if request.method == 'POST':
        form = FormularioHabilitacion(request.POST, actor=actor,
                                      coberturas=disponibles, initial=inicial)
        if form.is_valid():
            try:
                coberturas.agregar_habilitaciones(
                    form.cleaned_data['cobertura'], actor=actor,
                    cargos=form.cleaned_data['cargos'],
                    funcionarios=form.cleaned_data['funcionarios'])
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                messages.success(request, _mensaje_habilitacion(form.cleaned_data))
                return redirect(f'{reverse("beneficios:habilitaciones")}'
                                f'?cobertura={form.cleaned_data["cobertura"].pk}')
            seleccionada = form.cleaned_data.get('cobertura') or seleccionada
    else:
        form = FormularioHabilitacion(actor=actor, coberturas=disponibles,
                                      initial=inicial)
    return render(request, 'beneficios/habilitaciones.html', {
        'actor': actor,
        'form': form,
        'coberturas': disponibles,
        'seleccionada': seleccionada,
        'habilitaciones_cargo': _habilitaciones_cargo(seleccionada),
        'habilitaciones_funcionario': _habilitaciones_funcionario(seleccionada),
        'funcionarios_autorizados': (coberturas.funcionarios_habilitados(seleccionada)
                                     if seleccionada is not None else []),
    })


def obtener_cobertura(actor, pk):
    """404 si la cobertura no existe; 403 si es de otra delegación (S2)."""
    cobertura = consultas.coberturas_visibles(actor).filter(pk=pk).first()
    if cobertura is None:
        if CoberturaDelegacion.objects.filter(pk=pk).exists():
            raise PermissionDenied(COBERTURA_AJENA)
        raise Http404(COBERTURA_NO_EXISTE)
    return cobertura


def _cobertura_pedida(request):
    """Identificador de cobertura de la ruta; ``None`` si falta o no es numérico."""
    valor = (request.POST.get('cobertura') if request.method == 'POST'
             else request.GET.get('cobertura')) or ''
    valor = valor.strip()
    return int(valor) if valor.isdigit() else None


def _unica_cobertura(disponibles):
    """La única cobertura del alcance, si hay exactamente una; si no, ninguna."""
    return disponibles.first() if disponibles.count() == 1 else None


def _habilitaciones_cargo(cobertura):
    """Cargos habilitados en la cobertura ya elegida, en orden de nombre."""
    if cobertura is None:
        return []
    return (cobertura.habilitaciones_cargo.select_related('cargo')
            .order_by('cargo__nombre', 'pk'))


def _habilitaciones_funcionario(cobertura):
    """Funcionarios habilitados uno a uno en la cobertura elegida."""
    if cobertura is None:
        return []
    return (cobertura.habilitaciones_funcionario.select_related('funcionario')
            .order_by('funcionario__first_name', 'funcionario__last_name', 'pk'))


def _mensaje_habilitacion(datos):
    """Resumen del alta: cuántas fuentes de autorización se sumaron (S2)."""
    cargos = _cantidad(len(datos['cargos']), 'cargo', 'cargos')
    funcionarios = _cantidad(len(datos['funcionarios']), 'Funcionario',
                             'Funcionarios')
    return (f'Habilitación registrada en {datos["cobertura"]}: '
            f'{cargos} y {funcionarios}.')


def _cantidad(total, singular, plural):
    """Texto de una cantidad con su sustantivo en singular o plural."""
    return f'{total} {singular if total == 1 else plural}'


@exigir_roles(*ROLES_QUE_VEN_REPORTE)
@require_http_methods(['GET'])
def reporte(request):
    """Reporte agregado de una festividad, acotado al alcance del actor (REQ-12).

    El Funcionario no entra: el reporte es una lectura de proceso, no del trabajo
    asignado, y su rol recibe 403 también por URL directa. Administración y
    Coordinación ven todas las delegaciones y pueden acotar el reporte a una; el
    Delegado ve solo la suya y pedir otra responde 403. La salida son agregados,
    sin RUT, folio RSH, teléfono ni nombre del menor (sección 3).
    """
    actor = actor_vigente(request.user)
    delegacion_id = _delegacion_del_reporte(request, actor)
    festividad = _festividad_del_reporte(request, actor)
    contexto = {
        'actor': actor,
        'festividades': reportes.festividades_del_filtro(actor),
        'delegaciones': reportes.delegaciones_del_filtro(actor),
        'delegacion_seleccionada': (Delegacion.objects.filter(pk=delegacion_id).first()
                                    if delegacion_id is not None else None),
        'puede_filtrar_delegacion': actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR),
        'reporte': reportes.construir(festividad, delegacion_id=delegacion_id),
    }
    return render(request, 'beneficios/reporte.html', contexto)


def _delegacion_del_reporte(request, actor):
    """Delegación pedida, ya acotada al alcance del rol (REQ-13).

    El Delegado no elige: su reporte es el de su delegación, y pedir otra es 403
    aunque llegue por URL directa. Para Administración y Coordinación el parámetro
    es un filtro opcional del proceso completo.
    """
    pedida = (request.GET.get('delegacion') or '').strip()
    if actor.rol == Rol.DELEGADO:
        if pedida.isdigit() and int(pedida) != actor.delegacion_id:
            raise PermissionDenied('El reporte está acotado a su delegación.')
        return actor.delegacion_id
    return int(pedida) if pedida.isdigit() else None


def _festividad_del_reporte(request, actor):
    """Festividad del reporte, acotada a las que cubren el alcance del actor.

    Con el flujo de cobertura encendida, pedir por URL una festividad que existe
    pero no cubre el alcance del actor es 403, igual que pedir otra delegación:
    el reporte no expone cifras de un beneficio ajeno. Un identificador
    inexistente conserva su respuesta histórica: la pantalla queda sin cifras.
    """
    valor = (request.GET.get('festividad') or '').strip()
    festividad = reportes.festividad_seleccionada(valor, actor=actor)
    if (festividad is None and valor.isdigit()
            and Festividad.objects.filter(pk=int(valor)).exists()):
        raise PermissionDenied(
            'El reporte está acotado a las festividades de su alcance.')
    return festividad


# ------------------------------------------------------------ cierre por asignación

def asignaciones_cierre_visibles(actor):
    """Alcance de las asignaciones de cierre: la delegación o la propia (S1, S2)."""
    consulta = (AsignacionCierre.objects
                .select_related('festividad', 'delegacion', 'cargo',
                                'funcionario', 'item', 'actividad', 'cerrada_por')
                .annotate(total_inscripciones=Count('inscripciones')))
    if actor.rol == Rol.DELEGADO:
        return consulta.filter(delegacion_id=actor.delegacion_id)
    return consulta.filter(funcionario_id=actor.pk)


def obtener_asignacion(actor, pk):
    """404 si no existe; 403 si queda fuera del alcance del actor."""
    asignacion = asignaciones_cierre_visibles(actor).filter(pk=pk).first()
    if asignacion is None:
        if AsignacionCierre.objects.filter(pk=pk).exists():
            raise PermissionDenied(
                'La asignación de cierre no está a su alcance.')
        raise Http404('La asignación de cierre no existe.')
    return asignacion


@exigir_roles(Rol.DELEGADO, Rol.FUNCIONARIO)
@require_http_methods(['GET', 'POST'])
def asignaciones_cierre(request):
    """Asignaciones de cierre y su cierre desde la pantalla (S1-S3).

    El Delegado ve las de su delegación y crea la asignación con el cargo como
    plantilla y un Funcionario individual; el Funcionario ve solo la suya y la
    usa para inscribir a los menores. Crear y cerrar siguen siendo del Delegado,
    también por URL directa: el servicio lo vuelve a comprobar.
    """
    actor = actor_vigente(request.user)
    form = None
    if request.method == 'POST' and actor.rol != Rol.DELEGADO:
        # El Funcionario consulta su asignación, no la crea: tampoco por POST.
        raise PermissionDenied(
            'Solo un Delegado activo crea asignaciones de cierre.')
    if actor.rol == Rol.DELEGADO:
        if request.method == 'POST':
            form = FormularioAsignacionCierre(request.POST, actor=actor)
            if form.is_valid():
                try:
                    asignacion = cierres.crear_asignacion(
                        actor=actor, **form.cleaned_data)
                except ValidationError as error:
                    form.add_error(None, ' '.join(error.messages))
                else:
                    messages.success(request, (
                        'Asignación de cierre creada para '
                        f'{asignacion.funcionario.get_full_name()}.'))
                    return redirect('beneficios:cierre_listado')
        else:
            form = FormularioAsignacionCierre(actor=actor)
    contexto = {
        'actor': actor,
        'form': form,
        'asignaciones': (asignaciones_cierre_visibles(actor)
                         .order_by('cerrada_en', '-festividad__anio',
                                   'festividad__nombre', 'pk')),
        'puede_crear': actor.rol == Rol.DELEGADO,
        'puede_cerrar': actor.rol == Rol.DELEGADO,
    }
    return render(request, 'beneficios/cierres.html', contexto)


@exigir_roles(Rol.DELEGADO)
@require_POST
def cerrar_cierre(request, pk):
    """El Delegado cierra la asignación y el sistema sube la actividad (S3)."""
    actor = actor_vigente(request.user)
    asignacion = obtener_asignacion(actor, pk)
    try:
        actividad = cierres.cerrar(asignacion, actor=actor)
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
    else:
        messages.success(request, (
            'Cierre registrado: la actividad '
            f'{actividad.codigo} quedó pendiente de revisión.'))
    return redirect('beneficios:cierre_listado')


# ------------------------------------------------------------- cierre por cobertura

@exigir_roles(Rol.DELEGADO)
@require_http_methods(['GET', 'POST'])
def cierre_cobertura(request):
    """Cierre de una cobertura con un ítem por cargo participante (S4, S6).

    Solo el Delegado y solo con el flujo encendido: apagado, la pantalla no
    existe y las rutas históricas conservan su comportamiento. El GET muestra
    las coberturas de su delegación, los autores reales y un ítem por cargo; el
    POST confirma el cierre y redirige a la misma cobertura, ya cerrada. El
    servicio comprueba de nuevo alcance, selección y autores, así que la vista
    no duplica reglas.
    """
    if not consultas.flujo_delegacion_activo():
        raise Http404('El cierre por cobertura no está disponible.')
    actor = actor_vigente(request.user)
    disponibles = consultas.coberturas_visibles(actor)
    pedida = _cobertura_pedida(request)
    seleccionada = (obtener_cobertura(actor, pedida) if pedida is not None
                    else _unica_cobertura(disponibles))
    form = None
    if request.method == 'POST':
        if seleccionada is None:
            messages.error(request, 'Seleccione el beneficio a cerrar.')
            return redirect('beneficios:cierre_cobertura')
        form = FormularioCierreCobertura(
            request.POST, cobertura=seleccionada)
        if form.is_valid():
            try:
                cierre = servicio_cierre_cobertura.cerrar(
                    seleccionada, actor=actor, items=form.items_efectivos())
            except ValidationError as error:
                form.add_error(None, ' '.join(error.messages))
            else:
                messages.success(request, _mensaje_cierre_cobertura(cierre))
                return redirect(
                    f'{reverse("beneficios:cierre_cobertura")}'
                    f'?cobertura={seleccionada.pk}')
    elif seleccionada is not None:
        form = FormularioCierreCobertura(cobertura=seleccionada)
    contexto = {
        'actor': actor,
        'coberturas': disponibles,
        'seleccionada': seleccionada,
        'cierre': (servicio_cierre_cobertura.cierre_de(seleccionada)
                   if seleccionada is not None else None),
        'participantes': (servicio_cierre_cobertura.autores(seleccionada)
                          if seleccionada is not None else []),
        'cargos': (servicio_cierre_cobertura.cargos_participantes(seleccionada)
                   if seleccionada is not None else []),
        'inscripciones': (servicio_cierre_cobertura.inscripciones_de(seleccionada)
                          .count() if seleccionada is not None else 0),
        'form': form,
    }
    if contexto['cierre'] is not None:
        contexto['actividades_cierre'] = (
            contexto['cierre'].funcionarios
            .select_related('funcionario', 'item', 'actividad')
            .order_by('funcionario__first_name', 'funcionario__last_name', 'pk'))
    return render(request, 'beneficios/cierre_cobertura.html', contexto)


def _mensaje_cierre_cobertura(cierre):
    """Aviso del cierre con lo que realmente se creó (CA-05, CA-06)."""
    actividades = cierre.funcionarios.count()
    return (f'Cierre registrado en {cierre.cobertura}: '
            f'{_cantidad(actividades, "actividad", "actividades")} con '
            'constancia pendiente de revisión en Actividades.')
