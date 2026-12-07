from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from cuentas.permisos import es_administrador
from cuentas.models import Usuario
from cuentas.validadores import Rol
from cuentas.servicios import _identidad_serializada
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from .models import CategoriaOrganizacion, Delegacion, Cargo
from django.views.generic import CreateView, DeleteView, ListView, UpdateView
from django.views import View
from django.views.generic.detail import SingleObjectMixin
from django.urls import reverse_lazy
from django.http import HttpResponseRedirect
from django.contrib import messages
from django.contrib.messages.views import SuccessMessageMixin

from .formularios_categorias import CategoriaOrganizacionForm

class AdministradorOrganizacionMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Authorize before resolving catalog objects or processing forms."""

    def test_func(self):
        return es_administrador(self.request.user)

class GestionDelegacionMixin(AdministradorOrganizacionMixin):
    """Autorizar cada entrada y volver a comprobar dentro del bloqueo de escritura."""

    def test_func(self):
        actor = Usuario.objects.filter(pk=self.request.user.pk).first()
        return bool(actor and actor.is_active and actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR))

    def dispatch(self, request, *args, **kwargs):
        if request.method == 'POST' and request.user.is_authenticated:
            with _identidad_serializada(request.user) as vigente:
                if not vigente.is_active or vigente.rol not in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
                    raise PermissionDenied("La cuenta no está autorizada.")
                return super().dispatch(request, *args, **kwargs)
        return super().dispatch(request, *args, **kwargs)


class DelegacionListView(GestionDelegacionMixin, ListView):
    model=Delegacion
    template_name='organizacion/delegacion_list.html'
    context_object_name='delegaciones'

    def get_queryset(self):
        queryset = super().get_queryset().annotate(
            total_funcionarios=Count('usuarios', filter=Q(usuarios__rol=Rol.FUNCIONARIO))
        )
        q = self.request.GET.get('q', '').strip()
        estado = self.request.GET.get('estado', '')
        if q:
            queryset = queryset.filter(nombre__icontains=q)
        if estado in ('activo', 'inactivo'):
            queryset = queryset.filter(activa=estado == 'activo')
        return queryset

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto['q'] = self.request.GET.get('q', '').strip()
        contexto['f_estado'] = self.request.GET.get('estado', '')
        return contexto

class DelegacionCreateView(GestionDelegacionMixin, SuccessMessageMixin, CreateView):
    model=Delegacion
    success_message = 'Delegación «%(nombre)s» creada correctamente.'
    template_name='organizacion/delegacion_form.html'
    fields=['nombre','activa']
    success_url=reverse_lazy('organizacion:delegacion_list')

class DelegacionUpdateView(GestionDelegacionMixin, SuccessMessageMixin, UpdateView):
    model=Delegacion
    success_message = 'Delegación «%(nombre)s» actualizada correctamente.'
    template_name='organizacion/delegacion_form.html'
    fields=['nombre']
    success_url=reverse_lazy('organizacion:delegacion_list')

class DelegacionDeleteView(GestionDelegacionMixin, DeleteView):
    model=Delegacion
    success_url=reverse_lazy('organizacion:delegacion_list')
    http_method_names=['post']
    def form_valid(self, form):
        delegacion2 = self.get_object()
        delegacion2.desactivar()
        messages.success(self.request, f'Delegación «{delegacion2.nombre}» desactivada.')
        return HttpResponseRedirect(self.get_success_url())


class DelegacionActivarView(GestionDelegacionMixin, DeleteView):
    model=Delegacion
    success_url=reverse_lazy('organizacion:delegacion_list')
    http_method_names=['post']
    def form_valid(self, form):
        delegacion2 = self.get_object()
        delegacion2.activar()
        messages.success(self.request, f'Delegación «{delegacion2.nombre}» activada.')
        return HttpResponseRedirect(self.get_success_url())

# crear vistas para el modelo Cargo (cargo_list, cargo_create, cargo_update)

class CargoListView(AdministradorOrganizacionMixin, ListView):
    model=Cargo
    template_name='organizacion/cargo_list.html'
    context_object_name='cargos'

    def get_queryset(self):
        queryset = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        estado = self.request.GET.get('estado', '')
        if q:
            queryset = queryset.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q))
        if estado in ('activo', 'inactivo'):
            queryset = queryset.filter(activo=estado == 'activo')
        return queryset

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto['q'] = self.request.GET.get('q', '').strip()
        contexto['f_estado'] = self.request.GET.get('estado', '')
        return contexto


class CargoCreateView(AdministradorOrganizacionMixin, SuccessMessageMixin, CreateView):
    model=Cargo
    success_message = 'Cargo «%(nombre)s» creada correctamente.'
    template_name='organizacion/cargo_form.html'
    fields=['nombre','descripcion','activo']
    success_url=reverse_lazy('organizacion:cargo_list')


class CargoUpdateView(AdministradorOrganizacionMixin, SuccessMessageMixin, UpdateView):
    # El estado (activo) no se edita aquí: se cambia con los botones Activar / Desactivar.
    model=Cargo
    success_message = 'Cargo «%(nombre)s» actualizado correctamente.'
    template_name='organizacion/cargo_form.html'
    fields=['nombre','descripcion']
    success_url=reverse_lazy('organizacion:cargo_list')

class CargoDeleteView(AdministradorOrganizacionMixin, DeleteView):
    # No borra: desactiva el cargo. La confirmación se hace en la pantalla de editar.
    model=Cargo
    success_url=reverse_lazy('organizacion:cargo_list')
    http_method_names=['post']

    def form_valid(self, form):
        cargo2 = self.get_object()
        cargo2.desactivar()
        messages.success(self.request, f'Cargo «{cargo2.nombre}» desactivado.')
        return HttpResponseRedirect(self.get_success_url())

class CargoActivarView(AdministradorOrganizacionMixin, DeleteView):
    # Igual que la anterior, pero vuelve a activar el cargo.
    model=Cargo
    success_url=reverse_lazy('organizacion:cargo_list')
    http_method_names=['post']

    def form_valid(self, form):
        cargo2 = self.get_object()
        cargo2.activar()
        messages.success(self.request, f'Cargo «{cargo2.nombre}» activado.')
        return HttpResponseRedirect(self.get_success_url())


class CategoriaListView(AdministradorOrganizacionMixin, ListView):
    model = CategoriaOrganizacion
    template_name = 'organizacion/categoria_list.html'
    context_object_name = 'categorias'

    def get_queryset(self):
        queryset = super().get_queryset()
        q = self.request.GET.get('q', '').strip()
        estado = self.request.GET.get('estado', '')
        if q:
            queryset = queryset.filter(Q(nombre__icontains=q) | Q(descripcion__icontains=q))
        if estado in ('activo', 'inactivo'):
            queryset = queryset.filter(activa=estado == 'activo')
        return queryset

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update({'q': self.request.GET.get('q', '').strip(),
                         'f_estado': self.request.GET.get('estado', '')})
        return contexto


class CategoriaCreateView(AdministradorOrganizacionMixin, SuccessMessageMixin, CreateView):
    model = CategoriaOrganizacion
    form_class = CategoriaOrganizacionForm
    success_message = 'Categoría «%(nombre)s» creada correctamente.'
    template_name = 'organizacion/categoria_form.html'
    success_url = reverse_lazy('organizacion:categoria_list')


class CategoriaUpdateView(AdministradorOrganizacionMixin, SuccessMessageMixin, UpdateView):
    # El estado se cambia con los botones Activar / Desactivar, no en el formulario.
    model = CategoriaOrganizacion
    form_class = CategoriaOrganizacionForm
    success_message = 'Categoría «%(nombre)s» actualizada correctamente.'
    template_name = 'organizacion/categoria_form.html'
    success_url = reverse_lazy('organizacion:categoria_list')


class CategoriaEstadoMixin(AdministradorOrganizacionMixin, SingleObjectMixin, View):
    """Cambia el estado de la categoría sin borrarla nunca.

    El POST está escrito a mano para que el comportamiento no dependa de cómo
    resuelve Django el `form_valid` de `DeleteView`: acá no se borra nada.
    """

    model = CategoriaOrganizacion
    http_method_names = ['post']
    activa = None

    def post(self, request, *args, **kwargs):
        categoria = self.get_object()
        if self.activa:
            categoria.activar()
            messages.success(request, f'Categoría «{categoria.nombre}» activada.')
        else:
            categoria.desactivar()
            messages.success(request, f'Categoría «{categoria.nombre}» desactivada.')
        return HttpResponseRedirect(reverse_lazy('organizacion:categoria_list'))


class CategoriaDeleteView(CategoriaEstadoMixin):
    activa = False


class CategoriaActivarView(CategoriaEstadoMixin):
    activa = True
