from django import forms
from django.forms import BaseFormSet, formset_factory
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion
from .models import Item, Periodo


class SeleccionPauta(forms.Form):
    cargo = forms.ModelChoiceField(queryset=Cargo.objects.filter(activo=True))
    periodo = forms.ModelChoiceField(queryset=Periodo.objects.filter(abierto=True))


class FilaMeta(forms.Form):
    meta = forms.IntegerField(required=False, min_value=1, widget=forms.HiddenInput)
    nombre = forms.CharField(max_length=60)
    objetivo = forms.IntegerField(min_value=1, max_value=2147483647)
    peso = forms.IntegerField(min_value=1, max_value=100)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.initial.get('meta') or (self.is_bound and self.data.get(self.add_prefix('meta'))):
            # readonly conserva el valor en POST; el servicio valida su identidad.
            self.fields['nombre'].widget.attrs['readonly'] = True


class GrupoMetas(BaseFormSet):
    def clean(self):
        if any(self.errors):
            return
        filas = [f.cleaned_data for f in self.forms if f.cleaned_data]
        nombres = [f['nombre'].casefold() for f in filas]
        if len(nombres) != len(set(nombres)):
            raise forms.ValidationError('Los nombres deben ser únicos sin distinguir mayúsculas.')
        if sum(f['peso'] for f in filas) != 100:
            raise forms.ValidationError('Los pesos deben sumar exactamente 100.')


FilasMetas = formset_factory(FilaMeta, formset=GrupoMetas, extra=1, max_num=100, validate_max=True)


class FormularioAsignaciones(forms.Form):
    """Un par de campos por ítem activo: cantidad exigida y ponderación individual.

    Los ítems inactivos no se envían: el servicio suma su ponderación guardada como fija y
    exige que el conjunto completo sume exactamente 100 %. Esa suma la valida el servicio,
    que también revierte todo el conjunto si falla, así que la pantalla no duplica la regla.
    """

    def __init__(self, items, asignaciones, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = list(items)
        self.asignaciones = asignaciones
        for item in self.items:
            asignacion = asignaciones.get(item.pk)
            self.fields[f'peso_{item.pk}'] = forms.IntegerField(
                required=False, min_value=1, max_value=100, label='Ponderación individual',
                initial=asignacion.peso if asignacion else None,
                widget=forms.NumberInput(attrs={
                    'class': 'num', 'placeholder': '%',
                    'aria-label': f'Ponderación individual de {item.nombre}'}))
            self.fields[f'objetivo_{item.pk}'] = forms.IntegerField(
                required=False, min_value=1, max_value=2147483647,
                label='Cantidad exigida',
                initial=asignacion.objetivo if asignacion else None,
                widget=forms.NumberInput(attrs={
                    'class': 'num', 'placeholder': 'cantidad',
                    'aria-label': f'Cantidad exigida de {item.nombre}'}))

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        valores = {}
        for item in self.items:
            peso, cantidad = datos.get(f'peso_{item.pk}'), datos.get(f'objetivo_{item.pk}')
            if peso is None and cantidad is None:
                if item.pk in self.asignaciones:
                    raise forms.ValidationError(
                        f'«{item.nombre}» ya tiene asignación en este período: no se puede dejar vacía.')
                continue
            if peso is None or cantidad is None:
                raise forms.ValidationError(
                    f'Complete la ponderación y la cantidad de «{item.nombre}».')
            valores[item.pk] = (peso, cantidad)
        if not valores:
            raise forms.ValidationError('Complete al menos un ítem.')
        self.valores = valores
        return datos


class PeriodoNombreFormulario(forms.Form):
    nombre = forms.CharField(label='Nombre del período', max_length=60)


class PeriodoFormulario(forms.ModelForm):
    class Meta:
        model = Periodo
        fields = ['nombre', 'fecha_inicio', 'fecha_fin', 'abierto']
        widgets = {campo: forms.DateInput(attrs={'type': 'date'})
                   for campo in ('fecha_inicio', 'fecha_fin')}


class ItemFormulario(forms.ModelForm):
    """Alta y edición de ítems. El Delegado trabaja siempre en su delegación; el Administrador elige la delegación.

    El cargo y la delegación no se cambian al editar: así el historial de actividades y metas conserva su sentido.
    """
    delegacion = forms.ModelChoiceField(queryset=Delegacion.objects.filter(activa=True), required=False)

    class Meta:
        model = Item
        fields = ['nombre', 'cargo']

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        self.fields['cargo'].queryset = Cargo.objects.filter(activo=True).order_by('nombre')
        self.fields['nombre'].widget.attrs['maxlength'] = 60
        if self.instance.pk:
            del self.fields['cargo'], self.fields['delegacion']
        elif usuario.rol == Rol.DELEGADO:
            del self.fields['delegacion']
            self.instance.delegacion = usuario.delegacion      # antes de validar el modelo
        else:
            self.fields['delegacion'].required = True

    def clean(self):
        datos = super().clean()
        nombre = (datos.get('nombre') or '').strip()
        if self.instance.pk:
            cargo, delegacion = self.instance.cargo, self.instance.delegacion
        else:
            cargo = datos.get('cargo')
            delegacion = datos.get('delegacion') or self.instance.delegacion_id and self.instance.delegacion
        if nombre and cargo and delegacion:
            repetido = Item.objects.filter(cargo=cargo, delegacion=delegacion, nombre__iexact=nombre)
            if repetido.exclude(pk=self.instance.pk).exists():
                raise forms.ValidationError('Ya existe un ítem con ese nombre en este cargo y delegación.')
        return datos

    def _post_clean(self):
        if not self.instance.pk and self.fields.get('delegacion') is not None and self.cleaned_data.get('delegacion'):
            self.instance.delegacion = self.cleaned_data['delegacion']
        super()._post_clean()
