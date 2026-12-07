from django import forms

from .models import ReglaAlerta


class ReglaAlertaForm(forms.ModelForm):
    class Meta:
        model = ReglaAlerta
        fields = ('nombre', 'tipo', 'dias_anticipacion', 'prioridad')
        labels = {'dias_anticipacion': 'Anticipación (días)'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields['tipo'].disabled = True

    def clean_tipo(self):
        tipo = self.cleaned_data['tipo']
        if ReglaAlerta.objects.filter(tipo=tipo).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya existe una regla de este tipo, incluso si está inactiva. Edite o reactive la regla existente.')
        return tipo

    def clean(self):
        datos = super().clean()
        protegidos = {'activa', 'actualizado_por', 'actualizado_en', 'delegacion',
                      'rol', 'is_staff', 'is_superuser'}
        if protegidos.intersection(self.data):
            self.add_error(None, 'No se permite enviar campos protegidos.')
        if self.instance.pk and 'tipo' in self.data:
            valores = self.data.getlist('tipo') if hasattr(self.data, 'getlist') else [self.data['tipo']]
            if any(valor != self.instance.tipo for valor in valores):
                self.add_error('tipo', 'El tipo no se puede cambiar.')
        if datos.get('tipo') == ReglaAlerta.Tipo.VENCIDA and datos.get('dias_anticipacion') not in (None, 0):
            self.add_error('dias_anticipacion', 'La regla vencida debe tener anticipación de 0 días.')
        return datos
