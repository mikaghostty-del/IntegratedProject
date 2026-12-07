"""Catálogo comunitario: organizaciones, personas y vigencias (S1-S9).

Las escrituras sobre personas usan ``Persona`` y ``AsignacionDirectiva`` dentro
de la transacción y los bloqueos de ``_identidad_serializada`` + la organización
+ la persona. El historial no se borra: las vigencias se cierran con su término
efectivo y toda alta o cambio queda en la auditoría (S3, S9).
"""

from datetime import date, datetime
from urllib.parse import urlencode, urlparse

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from cuentas.models import ausencia_activa
from cuentas.servicios import _identidad_serializada
from cuentas.validadores import Rol
from .comunitarias import actor_vigente, objetivo_autorizado
from .formularios_comunitarias import (
    AsignacionDirectivaEdicionForm,
    AsignacionDirectivaForm,
    OrganizacionComunitariaForm,
    PersonaForm,
)
from .models import (
    AsignacionDirectiva,
    CargoDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
)
from .personas import (
    anotar_vencimientos,
    auditorias_de,
    filtrar_catalogo,
    normalizar_busqueda,
    organizaciones_vinculadas,
    secciones_de_directiva,
)


def _url_catalogo_segura(request, candidato):
    """Valida que la URL de retorno apunte solo al catálogo local (sin redirecciones abiertas)."""
    catalogo = reverse('organizacion:comunitaria_list')
    valor = (candidato or '').strip()
    if not valor or '\\' in valor:
        return catalogo
    if not url_has_allowed_host_and_scheme(
        valor,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return catalogo
    analizada = urlparse(valor)
    if analizada.scheme or analizada.netloc or analizada.path != catalogo:
        return catalogo
    return f'{catalogo}?{analizada.query}' if analizada.query else catalogo


def _retorno_catalogo_desde_request(request):
    """Obtiene una URL segura de regreso al catálogo desde POST o GET."""
    return _url_catalogo_segura(request, request.POST.get('next') or request.GET.get('next'))


def _url_ficha_con_retorno(request, organizacion_pk, url_retorno=None):
    """Construye la URL de la ficha conservando el retorno seguro al catálogo si existe."""
    ficha = reverse('organizacion:comunitaria_detail', kwargs={'pk': organizacion_pk})
    catalogo = reverse('organizacion:comunitaria_list')
    retorno = _url_catalogo_segura(request, url_retorno) if url_retorno is not None else _retorno_catalogo_desde_request(request)
    if retorno != catalogo:
        return f'{ficha}?{urlencode({"next": retorno})}'
    return ficha


@login_required
def lista(request):
    actor = actor_vigente(request.user)
    esta_ausente = bool(actor.rol == Rol.FUNCIONARIO and ausencia_activa(actor))
    organizaciones = anotar_vencimientos(
        OrganizacionComunitaria.objects.select_related('delegacion').all())
    q = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', '')
    delegacion = request.GET.get('delegacion', '')
    categoria = request.GET.get('categoria', '')
    persona = request.GET.get('persona', '').strip()
    cargo = request.GET.get('cargo', '')
    if cargo not in CargoDirectiva.values:
        cargo = ''
    proximo = request.GET.get('proximo') == '1'
    categorias = CategoriaOrganizacion.objects.all()
    if q:
        termino = normalizar_busqueda(q)
        pks_q = [
            pk for pk, nombre, pj, reg_dir in organizaciones.values_list(
                'pk', 'nombre', 'numero_registro_pj', 'registro_directorio'
            )
            if termino in normalizar_busqueda(nombre)
            or termino in normalizar_busqueda(pj)
            or termino in normalizar_busqueda(reg_dir)
        ]
        organizaciones = organizaciones.filter(pk__in=pks_q)
    if estado in ('activo', 'inactivo'):
        organizaciones = organizaciones.filter(activa=estado == 'activo')
    if delegacion.isdigit():
        organizaciones = organizaciones.filter(delegacion_id=delegacion)
    if categoria == 'sin_clasificar':
        organizaciones = organizaciones.filter(categoria__isnull=True)
    elif categoria.isdigit():
        organizaciones = organizaciones.filter(categoria_id=categoria)
    organizaciones = filtrar_catalogo(
        organizaciones, texto_persona=persona, cargo=cargo, proximo=proximo)
    pagina = Paginator(organizaciones, 50).get_page(request.GET.get('page'))
    filtros_adicionales = sum(
        1 for valor in (persona, cargo, estado, categoria, delegacion, proximo) if valor
    )
    hay_filtros = bool(q or filtros_adicionales)
    consulta_actual = request.GET.urlencode()
    catalogo = reverse('organizacion:comunitaria_list')
    url_retorno = f'{catalogo}?{consulta_actual}' if consulta_actual else catalogo
    return render(request, 'organizacion/comunitaria_list.html', {
        'esta_ausente': esta_ausente,
        'organizaciones': pagina, 'pagina': pagina, 'delegaciones': Delegacion.objects.all(),
        'categorias': categorias, 'q': q, 'estado': estado, 'delegacion': delegacion,
        'categoria': categoria, 'persona': persona, 'cargo': cargo, 'proximo': proximo,
        'cargos': CargoDirectiva.choices, 'actor': actor,
        'filtros_adicionales': filtros_adicionales,
        'hay_filtros': hay_filtros,
        'total_resultados': pagina.paginator.count,
        'url_retorno': url_retorno,
    })


def _puede_editar(actor, organizacion):
    """Administrador y Coordinador editan todo; Delegado y Funcionario, su delegación."""
    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
        return organizacion.delegacion_id == actor.delegacion_id
    return True


def _contexto_organizacion(organizacion, actor, form_directiva=None, *, abrir_alta=False, url_volver_catalogo=None):
    """Contexto de la ficha: directiva abierta, contactos, historial y auditoría (S3, S6, S9)."""
    contexto = secciones_de_directiva(organizacion)
    _anotar_organizaciones_compartidas(contexto['directiva'] + contexto['contactos'])
    catalogo = reverse('organizacion:comunitaria_list')
    retorno = url_volver_catalogo or catalogo
    next_param = retorno if retorno != catalogo else ''
    contexto.update({
        'organizacion': organizacion,
        'actor': actor,
        'puede_editar': _puede_editar(actor, organizacion),
        'form_directiva': form_directiva or AsignacionDirectivaForm(organizacion=organizacion),
        'auditorias': auditorias_de(organizacion),
        'abrir_alta': abrir_alta,
        'url_volver_catalogo': retorno,
        'next_param': next_param,
    })
    return contexto


def _anotar_organizaciones_compartidas(asignaciones):
    """Cuenta las organizaciones vinculadas a cada persona para avisar el contacto compartido (L6)."""
    personas = [asignacion.persona_id for asignacion in asignaciones]
    totales = dict(AsignacionDirectiva.objects.filter(persona_id__in=personas)
                   .values_list('persona_id')
                   .annotate(total=Count('organizacion_id', distinct=True)))
    for asignacion in asignaciones:
        asignacion.persona.organizaciones_compartidas = totales.get(asignacion.persona_id, 1)


def _organizacion_autorizada(request, pk, *, bloqueo=False):
    actor = actor_vigente(request.user, escritura=True, bloqueo=bloqueo)
    if bloqueo:
        organizacion = objetivo_autorizado(actor, pk)
    else:
        organizacion = get_object_or_404(OrganizacionComunitaria, pk=pk)
        if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO) and organizacion.delegacion_id != actor.delegacion_id:
            raise PermissionDenied('La organización pertenece a otra delegación.')
    return actor, organizacion


def _asignacion_de_la_organizacion(organizacion, asignacion_id, *, bloqueo=False):
    """Asignación de la organización de la URL; una referencia ajena no existe (S9)."""
    consulta = (AsignacionDirectiva.objects.select_for_update() if bloqueo
                else AsignacionDirectiva.objects)
    registro = consulta.filter(pk=asignacion_id, organizacion=organizacion).first()
    if registro is None:
        raise Http404
    return registro


def _persona_de_la_organizacion(organizacion, persona_id, *, bloqueo=False):
    """Persona vinculada a la organización de la URL; una referencia ajena no existe (S9)."""
    if not organizacion.asignaciones.filter(persona_id=persona_id).exists():
        raise Http404
    consulta = Persona.objects.select_for_update() if bloqueo else Persona.objects
    registro = consulta.filter(pk=persona_id).first()
    if registro is None:
        raise Http404
    return registro


def _agregar_errores(form, error):
    """Vuelca en el formulario los errores de validación del modelo."""
    if hasattr(error, 'message_dict'):
        for campo, mensajes in error.message_dict.items():
            form.add_error(campo if campo in form.fields else None, mensajes)
    else:
        form.add_error(None, error.messages)


def _texto_errores(error):
    """Mensaje legible de una validación del modelo o de una fecha inválida."""
    if hasattr(error, 'message_dict'):
        return ' '.join(mensaje for mensajes in error.message_dict.values()
                        for mensaje in mensajes)
    if hasattr(error, 'messages'):
        return ' '.join(error.messages)
    return str(error)


def _fecha_efectiva(texto):
    """Término efectivo informado al cerrar; vacío significa hoy (S5)."""
    texto = (texto or '').strip()
    if not texto:
        return date.today()
    try:
        return datetime.strptime(texto, '%Y-%m-%d').date()
    except ValueError:
        raise ValueError('Indique una fecha de término efectiva válida.') from None


@login_required
def detalle(request, pk):
    actor = actor_vigente(request.user)
    organizacion = get_object_or_404(
        OrganizacionComunitaria.objects.select_related('delegacion'), pk=pk)
    return render(request, 'organizacion/comunitaria_detail.html',
                  _contexto_organizacion(
                      organizacion, actor,
                      url_volver_catalogo=_retorno_catalogo_desde_request(request),
                  ))


@login_required
@require_POST
def directiva_crear(request, pk):
    """Alta de una asignación o contacto; reutiliza la persona por RUT (S1, S2, S4)."""
    url_volver = _retorno_catalogo_desde_request(request)
    with _identidad_serializada(request.user):
        actor, organizacion = _organizacion_autorizada(request, pk, bloqueo=True)
        form = AsignacionDirectivaForm(request.POST, organizacion=organizacion)
        if form.is_valid():
            try:
                # El punto de guardado aísla el rechazo de la base por RUT duplicado:
                # el motor marca la transacción como fallida al lanzar el
                # IntegrityError y, sin este punto de guardado, la ficha no podría
                # volver a consultarse para mostrar el aviso en el formulario.
                with transaction.atomic():
                    persona, asignacion, reutilizada = form.guardar(actor=actor)
            except IntegrityError:
                form.add_error('rut', 'Ya existe una persona con ese RUT.')
            except ValidationError as error:
                _agregar_errores(form, error)
            else:
                messages.success(request, 'Contacto agregado a la organización.' if asignacion.es_contacto
                                 else 'Persona agregada a la directiva.')
                if reutilizada:
                    messages.info(request, (
                        f'Se reutilizó la persona con RUT {persona.rut} ({persona.nombre}); '
                        'su contacto es compartido por todas las organizaciones vinculadas.'))
                return redirect(_url_ficha_con_retorno(request, organizacion.pk, url_volver))
        return render(request, 'organizacion/comunitaria_detail.html',
                      _contexto_organizacion(
                          organizacion, actor, form,
                          abrir_alta=True,
                          url_volver_catalogo=url_volver,
                      ), status=200)


@login_required
def directiva_editar(request, pk, asignacion):
    """Edición de una asignación abierta; el contacto se edita por separado (S3, S9)."""
    url_volver = _retorno_catalogo_desde_request(request)
    url_ficha = _url_ficha_con_retorno(request, pk, url_volver)
    next_param = url_volver if url_volver != reverse('organizacion:comunitaria_list') else ''
    if request.method != 'POST':
        actor, organizacion = _organizacion_autorizada(request, pk)
        registro = _asignacion_de_la_organizacion(organizacion, asignacion)
        if registro.fecha_termino_efectiva:
            messages.error(request, 'La asignación está cerrada: registre una nueva '
                                    'asignación para un reemplazo.')
            return redirect(url_ficha)
        return render(request, 'organizacion/comunitaria_directiva_form.html', {
            'organizacion': organizacion, 'asignacion': registro, 'titulo': 'Editar asignación',
            'form': AsignacionDirectivaEdicionForm(instance=registro),
            'url_ficha': url_ficha, 'next_param': next_param})
    with _identidad_serializada(request.user):
        actor, organizacion = _organizacion_autorizada(request, pk, bloqueo=True)
        registro = _asignacion_de_la_organizacion(organizacion, asignacion, bloqueo=True)
        if registro.fecha_termino_efectiva:
            messages.error(request, 'La asignación está cerrada: registre una nueva '
                                    'asignación para un reemplazo.')
            return redirect(url_ficha)
        form = AsignacionDirectivaEdicionForm(request.POST, instance=registro)
        if form.is_valid():
            try:
                form.save(actor=actor)
            except ValidationError as error:
                _agregar_errores(form, error)
            else:
                messages.success(request, 'Asignación actualizada.')
                return redirect(url_ficha)
        return render(request, 'organizacion/comunitaria_directiva_form.html', {
            'organizacion': organizacion, 'asignacion': registro, 'titulo': 'Editar asignación',
            'form': form, 'url_ficha': url_ficha, 'next_param': next_param}, status=200)


@login_required
@require_POST
def directiva_cerrar(request, pk, asignacion):
    """Cierra la vigencia con el término efectivo; el registro no se borra (S3, S9)."""
    url_volver = _retorno_catalogo_desde_request(request)
    with _identidad_serializada(request.user):
        actor, organizacion = _organizacion_autorizada(request, pk, bloqueo=True)
        registro = _asignacion_de_la_organizacion(organizacion, asignacion, bloqueo=True)
        if registro.fecha_termino_efectiva:
            messages.error(request, 'La asignación ya está cerrada; no se puede volver a cerrar.')
        else:
            try:
                registro.cerrar(_fecha_efectiva(request.POST.get('fecha_efectiva', '')), actor=actor)
            except (ValidationError, ValueError) as error:
                messages.error(request, _texto_errores(error))
            else:
                messages.success(request, 'Vigencia cerrada. La asignación se conserva en el historial.')
    return redirect(_url_ficha_con_retorno(request, organizacion.pk, url_volver))


@login_required
def persona_editar(request, pk, persona):
    """Edita el contacto compartido desde cualquier organización vinculada (L6, L7, S9)."""
    url_volver = _retorno_catalogo_desde_request(request)
    url_ficha = _url_ficha_con_retorno(request, pk, url_volver)
    next_param = url_volver if url_volver != reverse('organizacion:comunitaria_list') else ''
    if request.method != 'POST':
        actor, organizacion = _organizacion_autorizada(request, pk)
        registro = _persona_de_la_organizacion(organizacion, persona)
        return render(request, 'organizacion/comunitaria_directiva_form.html', {
            'organizacion': organizacion, 'persona': registro, 'titulo': 'Editar contacto',
            'compartida': organizaciones_vinculadas(registro).count() > 1,
            'form': PersonaForm(instance=registro),
            'url_ficha': url_ficha, 'next_param': next_param})
    with _identidad_serializada(request.user):
        actor, organizacion = _organizacion_autorizada(request, pk, bloqueo=True)
        registro = _persona_de_la_organizacion(organizacion, persona, bloqueo=True)
        form = PersonaForm(request.POST, instance=registro)
        if form.is_valid():
            try:
                # Igual que en el alta, el punto de guardado permite capturar el
                # rechazo de unicidad de la base y seguir usando la transacción
                # para volver a mostrar el formulario (L4).
                with transaction.atomic():
                    guardada = form.save(actor=actor)
            except IntegrityError:
                form.add_error('rut', 'Ya existe una persona con ese RUT.')
            except ValidationError as error:
                _agregar_errores(form, error)
            else:
                messages.success(request, 'Datos de la persona actualizados.')
                if organizaciones_vinculadas(guardada).count() > 1:
                    messages.info(request, 'El contacto es compartido: los cambios se aplican '
                                           'a todas las organizaciones vinculadas.')
                return redirect(url_ficha)
        return render(request, 'organizacion/comunitaria_directiva_form.html', {
            'organizacion': organizacion, 'persona': registro, 'titulo': 'Editar contacto',
            'compartida': organizaciones_vinculadas(registro).count() > 1, 'form': form,
            'url_ficha': url_ficha, 'next_param': next_param}, status=200)


@login_required
def formulario(request, pk=None):
    actor = actor_vigente(request.user, escritura=True)
    if actor.rol == Rol.FUNCIONARIO and ausencia_activa(actor):
        raise PermissionDenied('Usted se encuentra en período de ausencia justificada. No puede registrar ni modificar organizaciones.')
    objeto = get_object_or_404(OrganizacionComunitaria, pk=pk) if pk else None
    if objeto and actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO) and objeto.delegacion_id != actor.delegacion_id:
        raise PermissionDenied('La organización pertenece a otra delegación.')
    url_volver = _retorno_catalogo_desde_request(request)
    if request.method != 'POST':
        form = OrganizacionComunitariaForm(instance=objeto, actor=actor)
    else:
        form = None
        try:
            with _identidad_serializada(request.user):
                actor = actor_vigente(request.user, escritura=True, bloqueo=True)
                objeto = objetivo_autorizado(actor, pk) if pk else None
                if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO) and 'delegacion' in request.POST and request.POST['delegacion'] != str(actor.delegacion_id):
                    raise PermissionDenied('No puede cambiar la delegación responsable.')
                form = OrganizacionComunitariaForm(request.POST, instance=objeto, actor=actor)
                if form.is_valid():
                    organizacion = form.save(commit=False)
                    if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
                        organizacion.delegacion_id = actor.delegacion_id
                    else:
                        delegacion = Delegacion.objects.select_for_update().filter(pk=organizacion.delegacion_id, activa=True).first()
                        if not delegacion:
                            form.add_error('delegacion', 'Seleccione una delegación activa.')
                    if not form.errors:
                        organizacion.save()
                        messages.success(request, 'Organización guardada correctamente.')
                        return redirect(url_volver)
        except IntegrityError:
            form.add_error('nombre', 'Ya existe una organización con ese nombre.')
        except ValidationError as error:
            if hasattr(error, 'error_dict') and 'clave_nombre' in error.error_dict:
                form.add_error('nombre', 'Ya existe una organización con ese nombre.')
            else:
                form.add_error(None, error)
    return render(request, 'organizacion/comunitaria_form.html', {
        'form': form, 'object': objeto, 'url_volver_catalogo': url_volver,
    })


@login_required
@require_POST
def estado(request, pk, activa):
    url_volver = _retorno_catalogo_desde_request(request)
    with _identidad_serializada(request.user):
        actor = actor_vigente(request.user, escritura=True, bloqueo=True)
        if actor.rol == Rol.FUNCIONARIO and ausencia_activa(actor):
            raise PermissionDenied('Usted se encuentra en período de ausencia justificada.')
        objeto = objetivo_autorizado(actor, pk)
        objeto.activa = activa
        objeto.save(update_fields=['activa'])
    messages.success(request, 'Estado de la organización actualizado.')
    if request.POST.get('volver') == 'ficha':
        return redirect(_url_ficha_con_retorno(request, objeto.pk, url_volver))
    return redirect(url_volver)
