from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpResponseRedirect, JsonResponse
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, ListView, UpdateView
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import DatabaseError
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from types import SimpleNamespace

from actividades.selectores import funcionarios_asignables, items_asignables
from cuentas.validadores import Rol
from organizacion.models import Cargo
from .formularios import FormularioAsignaciones, FilasMetas, ItemFormulario, PeriodoFormulario, PeriodoNombreFormulario, SeleccionPauta
from .models import Item, Periodo
from organizacion.models import Delegacion
from .ponderaciones import FormularioMetas, actor_de_metas, armar_filas, guardar_metas, items_del_grupo, metas_del_periodo
from .asignaciones import (MENSAJE_FUNCIONARIO, _alcance, leer_asignaciones,
                           guardar_asignaciones, copiar_asignaciones_iniciales)
from agenda.cumplimiento import total_filas as _total_filas, nivel as _nivel, redondear as _redondear, porcentaje_item as _porcentaje_item
from agenda.selectores import filas_propias
from .permisos import actor_activo
from .selectores import metas_del_grupo
from .servicios import gestionar_periodo, guardar_pauta


@login_required
@require_http_methods(['GET', 'POST'])
def pautas(request):
    actor = actor_activo(request.user, Rol.DELEGADO)
    seleccion = SeleccionPauta(request.POST if request.method == 'POST' else request.GET or None)
    filas = FilasMetas(prefix='filas')
    error = None
    valido = seleccion.is_valid()
    if request.method == 'POST':
        filas = FilasMetas(request.POST, prefix='filas')
        try:
            if (request.POST.get('accion') != 'guardar' or 'delegacion' in request.POST
                    or not valido or not filas.is_valid()):
                raise ValidationError('Revise el cargo, período y las filas de la pauta.')
            guardar_pauta(actor, **seleccion.cleaned_data, datos=request.POST)
            messages.success(request, 'Pauta guardada correctamente.')
            return redirect('indicadores:pautas')
        except ValidationError as exc:
            error = ' '.join(exc.messages)
        except DatabaseError:
            error = 'Conflicto al guardar; recargue y vuelva a intentar.'
    elif valido:
        filas = FilasMetas(prefix='filas', initial=[{'meta': m.pk, 'nombre': m.item.nombre,
            'peso': m.peso, 'objetivo': m.objetivo}
            for m in metas_del_grupo(actor, **seleccion.cleaned_data)])
    return render(request, 'indicadores/gestion_pautas.html',
        {'seleccion': seleccion, 'filas': filas, 'error': error}, status=400 if error else 200)


@login_required
@require_http_methods(['GET', 'POST'])
def periodos(request):
    actor_activo(request.user, Rol.ADMINISTRADOR)
    accion = request.POST.get('accion') if request.method == 'POST' else None
    formulario = PeriodoFormulario(request.POST if accion == 'crear' else None)
    nombre_formulario = PeriodoNombreFormulario(request.POST if accion == 'renombrar' else None)
    error = None
    if request.method == 'POST':
        accion = request.POST.get('accion')
        try:
            if accion == 'crear' and not formulario.is_valid():
                raise ValidationError([str(e) for errores in formulario.errors.values() for e in errores])
            gestionar_periodo(request.user, accion,
                nombre_formulario if accion == 'renombrar' else formulario, request.POST.get('periodo'))
            texto = {'crear': 'Período creado correctamente.', 'abrir': 'Período abierto.',
                     'cerrar': 'Período cerrado.', 'renombrar': 'Nombre del período actualizado.'}
            if accion in texto:
                messages.success(request, texto[accion])
            consulta = request.GET.urlencode()
            return redirect(request.path + ('?' + consulta if consulta else ''))
        except ValidationError as exc:
            error = ' '.join(exc.messages)
        except DatabaseError:
            error = 'Conflicto al guardar; recargue y vuelva a intentar.'
    q = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', '')
    periodos = Periodo.objects.order_by('-fecha_inicio')
    if q:
        periodos = periodos.filter(nombre__icontains=q)
    if estado in ('abierto', 'cerrado'):
        periodos = periodos.filter(abierto=estado == 'abierto')
    return render(request, 'indicadores/gestion_periodos.html', {'formulario': formulario,
        'periodos': periodos, 'q': q, 'f_estado': estado, 'error': error}, status=400 if error else 200)


# ----------------------------------------------------------------------------- mantenedor de Ítems
class GestorItemsMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Administra ítems el Administrador (todas las delegaciones) y el Delegado activo (solo la suya)."""

    def test_func(self):
        usuario = self.request.user
        if not usuario.is_active:
            return False
        if usuario.rol == Rol.ADMINISTRADOR:
            return True
        return usuario.rol == Rol.DELEGADO and bool(usuario.delegacion_id) and usuario.delegacion.activa

    def items_visibles(self):
        consulta = Item.objects.select_related('cargo', 'delegacion')
        if self.request.user.rol == Rol.ADMINISTRADOR:
            return consulta
        return consulta.filter(delegacion_id=self.request.user.delegacion_id)


class ItemListView(GestorItemsMixin, ListView):
    template_name = 'indicadores/items_lista.html'
    context_object_name = 'items'

    def get_queryset(self):
        consulta = self.items_visibles()
        q = self.request.GET.get('q', '').strip()
        cargo = self.request.GET.get('cargo', '')
        estado = self.request.GET.get('estado', '')
        if q:
            consulta = consulta.filter(nombre__icontains=q)
        if cargo.isdecimal():
            consulta = consulta.filter(cargo_id=int(cargo))
        if estado in ('activo', 'inactivo'):
            consulta = consulta.filter(activo=estado == 'activo')
        return consulta.order_by('delegacion__nombre', 'cargo__nombre', 'nombre', 'pk')

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(cargos=Cargo.objects.order_by('nombre'), q=self.request.GET.get('q', ''),
                        f_cargo=self.request.GET.get('cargo', ''), f_estado=self.request.GET.get('estado', ''),
                        es_admin=self.request.user.rol == Rol.ADMINISTRADOR)
        return contexto


class PanelItemMixin:
    """Adapta los mismos formularios y permisos para el panel de metas."""

    def es_panel(self):
        return self.request.headers.get('X-Metas-Panel') == '1'

    def render_to_response(self, context, **response_kwargs):
        if not self.es_panel():
            return super().render_to_response(context, **response_kwargs)
        form = context['form']
        item = getattr(self, 'object', None)
        datos = self.request.POST if self.request.method == 'POST' else self.request.GET
        cargo = item.cargo if item else Cargo.objects.filter(pk=datos.get('cargo') if str(datos.get('cargo', '')).isdecimal() else None, activo=True).first()
        delegacion = (item.delegacion if item else self.request.user.delegacion if self.request.user.rol == Rol.DELEGADO
                      else Delegacion.objects.filter(pk=datos.get('delegacion') if str(datos.get('delegacion', '')).isdecimal() else None, activa=True).first())
        return render(self.request, 'indicadores/_item_panel.html', {
            'form': form, 'item': item, 'cargo': cargo, 'delegacion': delegacion,
        }, status=400 if form.is_bound else 200)

    def form_valid(self, form):
        if not self.es_panel():
            return super().form_valid(form)
        self.object = form.save()
        return JsonResponse({'ok': True})


class ItemCreateView(GestorItemsMixin, PanelItemMixin, SuccessMessageMixin, CreateView):
    template_name = 'indicadores/items_form.html'
    form_class = ItemFormulario
    success_url = reverse_lazy('indicadores:items')
    success_message = 'Ítem «%(nombre)s» creado correctamente.'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'usuario': self.request.user}

    def get_initial(self):
        cargo = self.request.GET.get('cargo', '')
        initial = {'cargo': int(cargo)} if cargo.isdecimal() else {}
        delegacion = self.request.GET.get('delegacion', '')
        if self.es_panel() and delegacion.isdecimal():
            initial['delegacion'] = int(delegacion)
        return initial


class ItemUpdateView(GestorItemsMixin, PanelItemMixin, SuccessMessageMixin, UpdateView):
    template_name = 'indicadores/items_form.html'
    form_class = ItemFormulario
    success_url = reverse_lazy('indicadores:items')
    success_message = 'Ítem «%(nombre)s» actualizado correctamente.'

    def get_queryset(self):
        return self.items_visibles()

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'usuario': self.request.user}


class ItemEstadoView(GestorItemsMixin, DeleteView):
    """Desactiva o activa un ítem; nunca lo borra, porque sus metas y actividades conservan el historial."""
    http_method_names = ['post']
    success_url = reverse_lazy('indicadores:items')
    activar = False

    def get_queryset(self):
        return self.items_visibles()

    def form_valid(self, form):
        item = self.get_object()
        item.activo = self.activar
        item.save(update_fields=['activo'])
        if self.request.headers.get('X-Metas-Panel') == '1':
            return JsonResponse({'ok': True})
        messages.success(self.request, f'Ítem «{item.nombre}» {"activado" if self.activar else "desactivado"}.')
        return HttpResponseRedirect(self.get_success_url())


# ----------------------------------------------------------------------------- metas por cargo (Delegado y Administrador)
@login_required
@require_http_methods(['GET', 'POST'])
def metas(request):
    es_admin = request.user.rol == Rol.ADMINISTRADOR
    if es_admin:
        actor_activo(request.user, Rol.ADMINISTRADOR)
    else:
        actor_activo(request.user, Rol.DELEGADO)
    datos = request.POST if request.method == 'POST' else request.GET
    accion = datos.get('accion', 'guardar')
    vista = ('plantilla' if (request.method == 'POST' and accion in ('', 'guardar'))
             or (request.method == 'GET' and datos.get('vista') == 'plantilla') else 'funcionario')
    busqueda = (datos.get('q') or request.GET.get('q', '')).strip()[:120]
    delegaciones = list(Delegacion.objects.filter(activa=True).order_by('nombre')) if es_admin else []
    if es_admin:
        delegacion = next((d for d in delegaciones if str(d.pk) == datos.get('delegacion', '')),
                          delegaciones[0] if delegaciones else None)
    else:
        delegacion = request.user.delegacion       # el Delegado trabaja siempre en la suya
    persona_id = datos.get('funcionario', '')
    funcionario = None
    if persona_id.isdecimal() and delegacion:
        autorizadas = list(funcionarios_asignables(
            SimpleNamespace(delegacion_id=delegacion.pk)))
        funcionario = next((p for p in autorizadas if str(p.pk) == persona_id), None)
        if funcionario is None:
            raise PermissionDenied(MENSAJE_FUNCIONARIO)   # persona ajena o inactiva
    cargos = list(Cargo.objects.filter(activo=True).order_by('nombre'))
    cargo = next((c for c in cargos if str(c.pk) == datos.get('cargo', '')), cargos[0] if cargos else None)
    if funcionario is not None:
        # El cargo se deriva de la persona validada, no de un parámetro suelto.
        cargo = next((c for c in cargos if c.pk == funcionario.cargo_id), None)
    seleccion = datos.get('periodo', '')
    abiertos = list(Periodo.objects.filter(abierto=True)[:2])
    periodo = (Periodo.objects.filter(pk=int(seleccion)).first() if seleccion.isdecimal()
               else (abiertos[0] if len(abiertos) == 1 else None))
    editable = bool(delegacion and cargo and periodo and periodo.abierto)
    formulario = error = None
    referencias, error_referencias = [], None
    if funcionario and periodo:
        from .metas_reconocimientos import (filas_reconocimientos, formulario_reconocimientos,
                                            guardar_reconocimientos)
        guardar = request.method == 'POST' and datos.get('accion') == 'guardar_reconocimientos'
        form_ref = formulario_reconocimientos(funcionario, periodo, datos if guardar else None)
        if guardar:
            try:
                if not periodo.abierto:
                    raise ValidationError('El período está cerrado: solo lectura.')
                if not form_ref.is_valid():
                    raise ValidationError([m for errores in form_ref.errors.values() for m in errores])
                guardar_reconocimientos(funcionario, delegacion, periodo, form_ref.cleaned_data)
                messages.success(request, 'Metas de felicitaciones y reclamos guardadas.')
                return redirect(f'{reverse("indicadores:metas")}?periodo={periodo.pk}'
                                f'&funcionario={funcionario.pk}'
                                + (f'&delegacion={delegacion.pk}' if es_admin else '')
                                + '#metas-reconocimientos')
            except ValidationError as exc:
                error_referencias = ' '.join(exc.messages)
            except DatabaseError:
                error_referencias = 'Conflicto al guardar; recargue y vuelva a intentar.'
        referencias = filas_reconocimientos(funcionario, periodo, form_ref)
    if delegacion and cargo and periodo:
        items = list(items_del_grupo(delegacion.pk, cargo))
        items_activos = [i for i in items if i.activo]
        if editable:
            formulario = FormularioMetas(items_activos, metas_del_periodo(items, periodo),
                                         request.POST if request.method == 'POST' else None)
        # Sólo la pauta guarda la plantilla: las acciones individuales no la sobrescriben.
        if request.method == 'POST' and request.POST.get('accion', 'guardar') in ('', 'guardar'):
            try:
                if not editable:
                    raise ValidationError('Solo se pueden editar las metas de un período abierto.')
                if not formulario.is_valid():
                    raise ValidationError([e for errores in formulario.errors.values() for e in errores])
                guardar_metas(request.user, cargo, periodo, formulario.valores, delegacion)
                messages.success(request, f'Metas de «{cargo.nombre}» guardadas correctamente.')
                destino = f'{reverse("indicadores:metas")}?cargo={cargo.pk}&periodo={periodo.pk}'
                return redirect(destino + (f'&delegacion={delegacion.pk}' if es_admin else '')
                                + (f'&funcionario={funcionario.pk}' if funcionario else '') + '&vista=plantilla')
            except ValidationError as exc:
                error = ' '.join(exc.messages)
            except DatabaseError:
                error = 'Conflicto al guardar; recargue y vuelva a intentar.'
    hay = bool(delegacion and cargo)
    # La copia masiva vive aquí desde que la vista de asignaciones se retiró.
    if (request.method == 'POST' and request.POST.get('accion') == 'copiar_faltantes' and hay and periodo):
        try:
            if not periodo.abierto:
                raise ValidationError('El período está cerrado: solo lectura.')
            creadas = copiar_asignaciones_iniciales(
                request.user, periodo, delegacion=delegacion if es_admin else None)
            completados = len({fila.funcionario_id for fila in creadas})
            messages.success(request, (
                f'Se completaron las asignaciones faltantes de {completados} funcionario(s) '
                'de esta delegación.' if completados
                else 'No hubo cambios: todos los funcionarios ya tenían asignaciones.'))
            persona_post = (request.POST.get('funcionario') or '').strip()
            return redirect(f'{reverse("indicadores:metas")}?cargo={cargo.pk}&periodo={periodo.pk}'
                            + (f'&funcionario={persona_post}' if persona_post.isdecimal() else '')
                            + (f'&delegacion={delegacion.pk}' if es_admin else '') + '#ind-tabla')
        except ValidationError as exc:
            error = ' '.join(exc.messages)
        except DatabaseError:
            error = 'Conflicto al guardar; recargue y vuelva a intentar.'
    filas, total_peso, total = armar_filas(delegacion, cargo, periodo, formulario) if hay else ([], 0, 0)
    # Sección individual: personas del cargo con sus asignaciones del período (solo lectura aquí).
    personas_ind, filas_ind, funcionario_ind, total_ind, actualizado = [], [], None, 0, None
    cumplimiento = None
    resultados = 0
    if hay and periodo:
        from django.db.models import Count, Max, Sum
        from .models import AsignacionMetaFuncionario
        autorizadas = list(funcionarios_asignables(_alcance(delegacion)))
        pedido = request.POST.get('funcionario') or request.GET.get('funcionario', '')
        # La persona explícita manda sobre un cargo viejo: su cargo se deriva de ella.
        elegido = next((p for p in autorizadas if str(p.pk) == pedido), None)
        if pedido.isdecimal() and elegido is None:
            raise PermissionDenied(MENSAJE_FUNCIONARIO)   # persona fuera de alcance
        funcionario_ind = elegido
        cargo_fichas = (elegido.cargo_id or cargo.pk) if elegido else cargo.pk
        personas_ind = [p for p in autorizadas if p.cargo_id == cargo_fichas]
        if busqueda:
            from organizacion.personas import normalizar_busqueda
            palabras = normalizar_busqueda(busqueda).split()
            personas_ind = [p for p in personas_ind
                            if all(t in normalizar_busqueda(p.get_full_name()) for t in palabras)]
        resultados = len(personas_ind)
        if elegido and elegido not in personas_ind:
            personas_ind = [elegido] + personas_ind   # la persona elegida siempre se muestra
        resumen = {fila['funcionario_id']: fila for fila in AsignacionMetaFuncionario.objects
                   .filter(periodo=periodo, funcionario__in=personas_ind)
                   .values('funcionario_id').annotate(n=Count('id'), peso=Sum('peso'))}
        propias = filas_propias(list(personas_ind), periodo) if personas_ind else {}
        personas_ind = [SimpleNamespace(
            persona=p, metas=resumen.get(p.pk, {}).get('n', 0),
            peso=resumen.get(p.pk, {}).get('peso', 0) or 0,
            logro=_redondear(_total_filas(propias.get(p.pk, []))),
            nivel=_nivel(_redondear(_total_filas(propias.get(p.pk, []))))) for p in personas_ind]
        def _campo(fila, nombre, defecto=None):
            return fila.get(nombre, defecto) if isinstance(fila, dict) else getattr(fila, nombre, defecto)
        if elegido:
            from agenda.reconocimientos_selectores import ajuste_de_conteos
            conteos = {clave: fila['cantidad'] for clave, fila in
                       zip(('felicitaciones', 'reclamos'), referencias, strict=True)}
            cumplimiento = ajuste_de_conteos(_total_filas(propias.get(elegido.pk, [])), conteos)
            cumplimiento['nivel'] = _nivel(cumplimiento['puntaje'])
            cumplimiento['total'] = _redondear(cumplimiento['puntaje'])
            base = {_campo(fila, 'item').pk: fila for fila in filas if _campo(fila, 'meta')}
            asignadas = {a.item_id: a for a in leer_asignaciones(
                request.user, elegido, periodo, delegacion=delegacion if es_admin else None)}
            items_ind = list(items_asignables(_alcance(delegacion)).filter(cargo_id=cargo_fichas))
            cumplidas = {fila.item.pk: fila for fila in propias.get(elegido.pk, [])}
            for item_id, fila_base in base.items():
                a = asignadas.get(item_id)
                meta_base = _campo(fila_base, 'meta')
                c = cumplidas.get(item_id)
                pct = int(_porcentaje_item(c.avance, c.meta)) if c else 0
                filas_ind.append(SimpleNamespace(
                    item=_campo(fila_base, 'item'), objetivo=(a.objetivo if a else None), peso=(a.peso if a else None),
                    base_objetivo=meta_base.objetivo, base_peso=meta_base.peso,
                    ajustada=bool(a and (a.objetivo != meta_base.objetivo or a.peso != meta_base.peso)),
                    avance=(c.avance if c else 0), objetivo_ejecutado=(int(c.meta) if c else None),
                    pct=pct, ponderado=(float(c.ponderado) if c else 0), nivel=_nivel(pct),
                    estado=('Completada' if pct >= 100 else ('En progreso' if pct else 'Sin avance')),
                    fija=not _campo(fila_base, 'item').activo))
            total_ind = sum(f.peso or 0 for f in filas_ind)
            if request.method == 'POST' and request.POST.get('accion') in ('guardar_individual', 'restablecer'):
                try:
                    if not periodo.abierto:
                        raise ValidationError('El período está cerrado: solo lectura.')
                    if request.POST.get('accion') == 'restablecer':
                        # Vuelve a la pauta del cargo: sólo ítems activos con valores en la plantilla.
                        valores = {f.item.pk: (f.base_peso, f.base_objetivo) for f in filas_ind
                                   if f.item.activo and f.base_objetivo and f.base_peso}
                        if not valores:
                            raise ValidationError('La pauta del cargo no tiene valores para restablecer.')
                        guardar_asignaciones(request.user, elegido, periodo, valores,
                                             delegacion=delegacion if es_admin else None)
                        messages.success(request, f'Asignaciones de {elegido.get_full_name()} '
                                                  'restablecidas desde la pauta del cargo.')
                    else:
                        # El formulario real arma el conjunto y el servicio suma los pesos fijos.
                        formulario_ind = FormularioAsignaciones(items_ind, asignadas, request.POST)
                        if not formulario_ind.is_valid():
                            raise ValidationError([m for errores in formulario_ind.errors.values() for m in errores])
                        guardar_asignaciones(request.user, elegido, periodo, formulario_ind.valores,
                                             delegacion=delegacion if es_admin else None)
                        messages.success(request, f'Asignaciones de {elegido.get_full_name()} guardadas correctamente.')
                    return redirect(f'{reverse("indicadores:metas")}?cargo={cargo.pk}&periodo={periodo.pk}'
                                    f'&funcionario={elegido.pk}' + (f'&delegacion={delegacion.pk}' if es_admin else '')
                                    + '#ind-tabla')
                except ValidationError as exc:
                    error = ' '.join(exc.messages)
                except DatabaseError:
                    error = 'Conflicto al guardar; recargue y vuelva a intentar.'
            ultima = AsignacionMetaFuncionario.objects.filter(periodo=periodo, funcionario=elegido).aggregate(
                cuando=Max('actualizado_en'))
            if ultima['cuando']:
                quien = AsignacionMetaFuncionario.objects.filter(periodo=periodo, funcionario=elegido)                     .select_related('actualizado_por').order_by('-actualizado_en').first()
                actualizado = SimpleNamespace(cuando=ultima['cuando'],
                                              quien=(quien.actualizado_por.get_full_name() if quien and quien.actualizado_por else None))
    from agenda.cumplimiento import nivel, redondear
    plantilla = 'indicadores/_metas_contenido.html' if request.headers.get('X-Metas-Panel') == '1' and request.method == 'GET' else 'indicadores/metas_cargo.html'
    return render(request, plantilla, {
        'cargos': cargos, 'cargo': cargo, 'funcionario': funcionario, 'periodo': periodo,
        'periodos': Periodo.objects.order_by('-fecha_inicio'),
        'editable': editable, 'formulario': formulario, 'filas': filas, 'total_peso': total_peso,
        'total': total, 'total_pct': redondear(total), 'total_nivel': nivel(total), 'error': error,
        'delegacion': delegacion, 'delegaciones': delegaciones, 'es_admin': es_admin,
        'personas_ind': personas_ind, 'filas_ind': filas_ind, 'funcionario_ind': funcionario_ind,
        'vista': vista, 'busqueda': busqueda, 'resultados': resultados, 'cumplimiento': cumplimiento,
        'referencias': referencias, 'error_referencias': error_referencias,
        'total_ind': total_ind, 'editable_ind': bool(funcionario_ind and periodo and periodo.abierto), 'actualizado': actualizado, 'logro_ind': _redondear(_total_filas(propias.get(funcionario_ind.pk, []))) if funcionario_ind else 0},
        status=400 if error or error_referencias else 200)
