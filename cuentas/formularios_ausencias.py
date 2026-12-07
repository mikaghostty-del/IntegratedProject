"""Formularios para el registro y gestión de ausencias."""
from datetime import date
from django import forms
from django.core.exceptions import ValidationError

from .models import Ausencia, Usuario
from .validadores import Rol


class AusenciaForm(forms.ModelForm):
    class Meta:
        model = Ausencia
        fields = ['funcionario', 'motivo', 'fecha_inicio', 'dias', 'observaciones']
        widgets = {
            'fecha_inicio': forms.DateInput(attrs={'type': 'date'}),
            'dias': forms.NumberInput(attrs={'min': 1, 'max': 365, 'step': 1}),
            'observaciones': forms.Textarea(attrs={'rows': 3, 'placeholder': 'Detalles adicionales u observaciones (opcional)...'}),
        }
        labels = {
            'funcionario': 'Funcionario',
            'motivo': 'Motivo de ausencia',
            'fecha_inicio': 'Fecha de inicio',
            'dias': 'Cantidad de días ausente',
            'observaciones': 'Observaciones',
        }

    def __init__(self, *args, actor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.initial.get('fecha_inicio'):
            self.initial['fecha_inicio'] = date.today()
        if not self.initial.get('dias'):
            self.initial['dias'] = 1

        funcionarios = Usuario.objects.filter(rol=Rol.FUNCIONARIO, is_active=True).select_related('cargo', 'delegacion').order_by('first_name', 'last_name')
        if actor and actor.rol == Rol.DELEGADO:
            funcionarios = funcionarios.filter(delegacion_id=actor.delegacion_id)
        
        self.fields['funcionario'].queryset = funcionarios
        self.fields['funcionario'].empty_label = 'Seleccione un funcionario'
        self.fields['funcionario'].label_from_instance = (
            lambda u: f"{u.get_full_name() or u.email} — {u.cargo.nombre if u.cargo else 'Sin cargo'}"
        )
        self.actor = actor

    def clean_funcionario(self):
        funcionario = self.cleaned_data.get('funcionario')
        if not funcionario:
            raise ValidationError('Debe seleccionar un funcionario.')
        if funcionario.rol != Rol.FUNCIONARIO:
            raise ValidationError('Solo se pueden registrar ausencias para funcionarios.')
        if self.actor and self.actor.rol == Rol.DELEGADO:
            if funcionario.delegacion_id != self.actor.delegacion_id:
                raise ValidationError('Solo puede registrar ausencias para funcionarios de su delegación.')
        return funcionario

    def clean_dias(self):
        dias = self.cleaned_data.get('dias')
        if not dias or dias < 1:
            raise ValidationError('El número de días debe ser al menos 1.')
        return dias
