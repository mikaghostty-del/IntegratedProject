"""Filtros de lectura para decisiones de la propia delegación."""
from django import forms

from cuentas.models import Usuario
from indicadores.models import Item, Periodo
from organizacion.models import Cargo


class OpcionFuncionario(forms.ModelChoiceField):
    def label_from_instance(self, usuario):
        return usuario.get_full_name() or usuario.email


class OpcionItem(forms.ModelChoiceField):
    def label_from_instance(self, item):
        return f'{item.nombre} — {item.cargo.nombre} · ID {item.pk}'


class FiltrosHistorialValidaciones(forms.Form):
    periodo = forms.ModelChoiceField(
        label='Período de actividad', queryset=Periodo.objects.none(), required=False,
        empty_label='Todos los períodos')
    cargo = forms.ModelChoiceField(
        label='Cargo del ítem', queryset=Cargo.objects.none(), required=False,
        empty_label='Todos los cargos')
    item = OpcionItem(
        label='Ítem', queryset=Item.objects.none(), required=False,
        empty_label='Todos los ítems')
    funcionario = OpcionFuncionario(
        label='Funcionario', queryset=Usuario.objects.none(), required=False,
        empty_label='Todos en mi delegación')
    resultado = forms.ChoiceField(
        label='Resultado', required=False,
        choices=[('', 'Todos los resultados'), ('aprobada', 'Aprobada'), ('rechazada', 'Rechazada')])

    def __init__(self, *args, registros, **kwargs):
        super().__init__(*args, **kwargs)
        base = registros.order_by()
        self.fields['periodo'].queryset = Periodo.objects.order_by('-fecha_inicio', '-pk')
        self.fields['cargo'].queryset = Cargo.objects.filter(
            pk__in=base.values('evidencia__actividad__item__cargo_id')).order_by('nombre', 'pk')
        self.fields['item'].queryset = Item.objects.filter(
            pk__in=base.values('evidencia__actividad__item_id')).select_related('cargo').order_by(
                'nombre', 'cargo__nombre', 'pk')
        self.fields['funcionario'].queryset = Usuario.objects.filter(
            pk__in=base.values('evidencia__actividad__funcionario_id')).order_by(
                'first_name', 'last_name', 'pk')

    def aplicar(self, registros):
        datos = self.cleaned_data
        periodo = datos['periodo']
        if periodo:
            registros = registros.filter(
                evidencia__actividad__fecha__gte=periodo.fecha_inicio,
                evidencia__actividad__fecha__lte=periodo.fecha_fin)
        if datos['cargo']:
            registros = registros.filter(evidencia__actividad__item__cargo=datos['cargo'])
        if datos['item']:
            registros = registros.filter(evidencia__actividad__item=datos['item'])
        if datos['funcionario']:
            registros = registros.filter(evidencia__actividad__funcionario=datos['funcionario'])
        if datos['resultado']:
            registros = registros.filter(resultado=datos['resultado'])
        return registros
