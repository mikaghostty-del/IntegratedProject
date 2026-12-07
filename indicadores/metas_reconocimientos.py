from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction

from agenda.reconocimientos_selectores import conteos_por_grupo
from cuentas.models import Usuario
from cuentas.validadores import Rol

from .models import MetaReconocimientos, Periodo


class FormularioMetaReconocimientos(forms.Form):
    minimo_felicitaciones = forms.IntegerField(
        label='Mínimo de felicitaciones', min_value=1, max_value=2147483647, required=False)
    maximo_reclamos = forms.IntegerField(
        label='Máximo de reclamos', min_value=0, max_value=2147483647, required=False)


def formulario_reconocimientos(funcionario, periodo, datos=None):
    valores = MetaReconocimientos.objects.filter(funcionario=funcionario, periodo=periodo).values(
        'minimo_felicitaciones', 'maximo_reclamos').first()
    return FormularioMetaReconocimientos(datos, initial=valores)


def filas_reconocimientos(funcionario, periodo, formulario):
    par = (funcionario.pk, funcionario.delegacion_id)
    conteos = conteos_por_grupo([par], periodo)[par]
    filas = []
    for nombre, campo, clave, tipo in (
        ('Felicitaciones', 'minimo_felicitaciones', 'felicitaciones', 'Mínimo'),
        ('Reclamos', 'maximo_reclamos', 'reclamos', 'Máximo'),
    ):
        objetivo = formulario.initial.get(campo)
        cantidad = conteos[clave]
        if objetivo is None:
            estado = 'Sin objetivo'
        elif tipo == 'Mínimo':
            estado = 'Mínimo alcanzado' if cantidad >= objetivo else 'Mínimo pendiente'
        else:
            estado = 'Dentro del máximo' if cantidad <= objetivo else 'Máximo superado'
        filas.append(dict(nombre=nombre, campo=formulario[campo], tipo=tipo,
                          cantidad=cantidad, objetivo=objetivo, estado=estado))
    return filas


@transaction.atomic
def guardar_reconocimientos(funcionario, delegacion, periodo, valores):
    if not Periodo.objects.select_for_update().get(pk=periodo.pk).abierto:
        raise ValidationError('El período está cerrado: solo lectura.')
    if not Usuario.objects.select_for_update().filter(
        pk=funcionario.pk, delegacion=delegacion, rol=Rol.FUNCIONARIO, is_active=True,
    ).exists():
        raise ValidationError('El funcionario ya no está disponible en esta delegación.')
    metas = MetaReconocimientos.objects.filter(funcionario=funcionario, periodo=periodo)
    if any(valor is not None for valor in valores.values()):
        metas.update_or_create(funcionario=funcionario, periodo=periodo, defaults=valores)
    else:
        metas.delete()
