from django import forms

from .felicitaciones_reclamos import MENSAJE_FUNCIONARIO
from .models import FelicitacionReclamo


def _funcionarios(actor):
    from actividades.selectores import funcionarios_asignables

    return funcionarios_asignables(actor)


class FelicitacionReclamoForm(forms.ModelForm):
    class Meta:
        model = FelicitacionReclamo
        fields = ('tipo', 'fecha', 'asunto', 'descripcion', 'procedencia', 'funcionario', 'respaldo')
        widgets = {
            'fecha': forms.DateInput(attrs={'type': 'date'}),
            'respaldo': forms.ClearableFileInput(attrs={'accept': '.pdf,.jpg,.jpeg,.png'}),
        }

    def __init__(self, actor, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # El Delegado asigna solo a Funcionarios activos de su delegación activa.
        campo = self.fields['funcionario']
        campo.queryset = _funcionarios(actor)
        campo.required = True
        campo.empty_label = 'Seleccione un funcionario'
        campo.error_messages['invalid_choice'] = MENSAJE_FUNCIONARIO
        campo.error_messages['required'] = 'Este campo es obligatorio.'
        self.fields['respaldo'].required = False
        self.fields['respaldo'].help_text = 'PDF, JPG o PNG hasta 5 MB. Obligatorio para felicitaciones.'

    def clean(self):
        datos = super().clean()
        tipo = datos.get('tipo')
        respaldo = datos.get('respaldo')
        if tipo == FelicitacionReclamo.Tipo.FELICITACION and not respaldo:
            self.add_error('respaldo', 'Adjunte el respaldo formal en PDF, JPG o PNG.')
        if tipo == FelicitacionReclamo.Tipo.RECLAMO and respaldo:
            self.add_error('respaldo', 'El respaldo formal solo aplica a felicitaciones.')
        return datos
