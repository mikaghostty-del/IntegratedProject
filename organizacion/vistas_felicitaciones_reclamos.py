import os

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_http_methods, require_safe

from agenda.reconocimientos_selectores import alertas_reclamos

from indicadores.models import Periodo

from .felicitaciones_reclamos import (CAMPOS, actor_vigente, crear, funcionario_asignable,
                                      personas_filtrables, registros_visibles)
from .formularios_felicitaciones_reclamos import FelicitacionReclamoForm


@login_required
@require_safe
def lista(request):
    actor = actor_vigente(request.user)
    q = request.GET.get('q', '').strip()
    registros = registros_visibles(actor)
    if q:
        registros = registros.filter(Q(asunto__icontains=q) | Q(descripcion__icontains=q) | Q(procedencia__icontains=q))
    # Filtro personal opcional: solo dentro de lo que el actor ya puede ver.
    personas = personas_filtrables(actor)
    pedido = request.GET.get('funcionario', '').strip()
    elegida = None
    if pedido.isdecimal():
        elegida = next((persona for persona in personas if persona.pk == int(pedido)), None)
        if elegida is None:
            raise Http404('La persona pedida no está en el alcance autorizado.')
        registros = registros.filter(funcionario=elegida)
    # El período de evaluación se arrastra solo como contexto de navegación.
    periodo = None
    anotado = request.GET.get('periodo', '').strip()
    if anotado.isdecimal():
        periodo = Periodo.objects.filter(pk=int(anotado)).first()
    def _consulta(claves):
        return urlencode({clave: valor for clave, valor in claves if valor})

    funcionario_ctx = elegida.pk if elegida else ''
    periodo_ctx = periodo.pk if periodo else ''
    consulta = _consulta((('q', q), ('funcionario', funcionario_ctx), ('periodo', periodo_ctx)))
    contexto = _consulta((('funcionario', funcionario_ctx), ('periodo', periodo_ctx)))
    pagina = Paginator(registros, 25).get_page(request.GET.get('page'))
    # El recorrido (persona, búsqueda, página y período) viaja a la referencia trimestral como
    # contexto de navegación validado: la referencia sigue agrupando por trimestre calendario.
    referencia = _consulta((('funcionario', funcionario_ctx), ('periodo', periodo_ctx),
                            ('q', q), ('page', pagina.number if pagina.number > 1 else '')))
    return render(request, 'organizacion/felicitacion_reclamo_list.html',
                  {'actor': actor, 'pagina': pagina, 'q': q, 'personas': personas,
                   'elegida': elegida, 'periodo': periodo, 'consulta': consulta,
                   'contexto': contexto, 'referencia': referencia,
                   'alertas': alertas_reclamos(actor)})


@login_required
@require_safe
def detalle(request, pk):
    actor = actor_vigente(request.user)
    registro = get_object_or_404(registros_visibles(actor), pk=pk)
    # Vuelta al listado conservando persona, período, búsqueda y página del recorrido.
    pagina = request.GET.get('page', '').strip()
    vuelta = urlencode({clave: valor for clave, valor in (
        ('funcionario', registro.funcionario_id or ''), ('periodo', request.GET.get('periodo', '')),
        ('q', request.GET.get('q', '')), ('page', pagina if pagina.isdecimal() else '')) if valor})
    volver = reverse('organizacion:felicitacion_reclamo_list') + (f'?{vuelta}' if vuelta else '')
    return render(request, 'organizacion/felicitacion_reclamo_detail.html',
                  {'registro': registro, 'volver': volver})


@login_required
@require_safe
def respaldo(request, pk):
    """Respaldo privado: solo se entrega a quien puede ver el registro, nunca por MEDIA público."""
    actor = actor_vigente(request.user)
    registro = get_object_or_404(registros_visibles(actor), pk=pk)
    if not registro.respaldo:
        raise Http404('El registro no tiene respaldo adjunto.')
    extension = os.path.splitext(registro.respaldo.name)[1].lower()
    return FileResponse(registro.respaldo.open('rb'), as_attachment=False, filename=f'respaldo{extension}')


@login_required
@require_http_methods(['GET', 'POST'])
def formulario(request):
    vigente = actor_vigente(request.user, escritura=True)
    # Preselección solo por GET validado: el POST sigue siendo la autoridad.
    inicial = {}
    if request.method != 'POST':
        pedido = request.GET.get('funcionario', '')
        if pedido.isdecimal():
            try:
                inicial['funcionario'] = funcionario_asignable(vigente, int(pedido))
            except ValidationError:
                inicial = {}
    form = FelicitacionReclamoForm(vigente, request.POST if request.method == 'POST' else None,
                                   request.FILES or None, initial=inicial)
    if request.method == 'POST':
        # Un input de archivo vacío viaja como respaldo='' en multipart (transporte del navegador,
        # no un campo forjado); un respaldo con texto sigue siendo un campo no permitido.
        forjados = set(request.POST) - CAMPOS - {'csrfmiddlewaretoken', 'respaldo'}
        if any(request.POST.getlist('respaldo')):
            forjados.add('respaldo')
        if forjados or set(request.FILES) - {'respaldo'}:
            form.is_valid()
            form.add_error(None, 'Se enviaron campos no permitidos.')
        elif form.is_valid():
            datos = {campo: form.cleaned_data[campo] for campo in CAMPOS}
            try:
                registro = crear(request.user, datos, form.cleaned_data.get('respaldo'))
            except ValidationError as error:
                form.add_error(None, error)
            else:
                messages.success(request, 'Registro guardado correctamente.')
                # El período de evaluación viaja como contexto de navegación validado hasta el
                # detalle del registro realmente creado: la persona creada sigue siendo la del POST.
                anotado = request.GET.get('periodo', '').strip()
                vuelta = ''
                if anotado.isdecimal() and Periodo.objects.filter(pk=int(anotado)).exists():
                    vuelta = '?' + urlencode({'periodo': int(anotado)})
                return redirect(reverse('organizacion:felicitacion_reclamo_detail',
                                        args=[registro.pk]) + vuelta)
    vuelta = urlencode({clave: valor for clave, valor in (
        ('funcionario', request.GET.get('funcionario', '')),
        ('periodo', request.GET.get('periodo', ''))) if valor})
    volver = reverse('organizacion:felicitacion_reclamo_list') + (f'?{vuelta}' if vuelta else '')
    return render(request, 'organizacion/felicitacion_reclamo_form.html',
                  {'form': form, 'volver': volver})
