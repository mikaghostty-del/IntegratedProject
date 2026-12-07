"""Metas por cargo (ponderadores y objetivo de cada ítem): lectura del avance y escritura acotada.

El Delegado rellena ponderador y meta de cada ítem de su delegación y cargo; el avance sale de las
evidencias aprobadas del período. Los ítems se crean y editan en el mantenedor de Ítems.
"""
from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count

from agenda.cumplimiento import cumplimiento_item, nivel, redondear
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion
from .models import Item, MetaItem, Periodo
from .permisos import actor_activo

CIEN = 100


def avances_por_item(delegacion_id, cargo, periodo):
    """Evidencias aprobadas por ítem dentro del período (todo el cargo de la delegación)."""
    from actividades.models import Actividad
    filas = (Actividad.puntuables(Actividad.objects.filter(
        item__delegacion_id=delegacion_id, item__cargo=cargo,
        fecha__gte=periodo.fecha_inicio, fecha__lte=periodo.fecha_fin))
        .values('item_id').annotate(n=Count('pk')))
    return {f['item_id']: f['n'] for f in filas}


def items_del_grupo(delegacion_id, cargo):
    return Item.objects.filter(delegacion_id=delegacion_id, cargo=cargo).order_by('nombre', 'pk')


def metas_del_periodo(items, periodo):
    return {m.item_id: m for m in MetaItem.objects.filter(item__in=items, periodo=periodo)}


class FormularioMetas(forms.Form):
    """Un par de campos (ponderador, meta) por ítem activo; se pueden rellenar siempre que el período esté abierto."""

    def __init__(self, items, metas, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = list(items)
        self.metas = metas
        for item in self.items:
            meta = metas.get(item.pk)
            self.fields[f'peso_{item.pk}'] = forms.IntegerField(
                required=False, min_value=1, max_value=100, label='Ponderador',
                initial=meta.peso if meta else None,
                widget=forms.NumberInput(attrs={'class': 'num', 'placeholder': '%', 'aria-label': f'Ponderador de {item.nombre}'}))
            self.fields[f'objetivo_{item.pk}'] = forms.IntegerField(
                required=False, min_value=1, max_value=2147483647, label='Meta',
                initial=meta.objetivo if meta else None,
                widget=forms.NumberInput(attrs={'class': 'num', 'placeholder': 'meta', 'aria-label': f'Meta del trimestre de {item.nombre}'}))

    def clean(self):
        datos = super().clean()
        if self.errors:
            return datos
        valores = {}
        for item in self.items:
            peso, objetivo = datos.get(f'peso_{item.pk}'), datos.get(f'objetivo_{item.pk}')
            if peso is None and objetivo is None:
                if item.pk in self.metas:
                    raise ValidationError(f'«{item.nombre}» ya tiene meta en este período: no se puede dejar vacía.')
                continue
            if peso is None or objetivo is None:
                raise ValidationError(f'Complete el ponderador y la meta de «{item.nombre}».')
            valores[item.pk] = (peso, objetivo)
        if not valores:
            raise ValidationError('Complete al menos un ítem.')
        editables = {i.pk for i in self.items}
        fijas = sum(m.peso for iid, m in self.metas.items() if iid not in editables)  # ítems inactivos con meta
        suma = sum(p for p, _ in valores.values()) + fijas
        if suma != CIEN:
            raise ValidationError(f'Los ponderadores deben sumar exactamente 100 % (ahora suman {suma} %).')
        self.valores = valores
        return datos


def actor_de_metas(usuario, delegacion=None):
    """Quién gestiona las metas y en qué delegación: el Delegado en la suya; el Administrador en la que elija."""
    if usuario.is_authenticated and usuario.rol == Rol.ADMINISTRADOR:
        actor_activo(usuario, Rol.ADMINISTRADOR)
        if delegacion is None or not delegacion.activa:
            raise ValidationError('Elija una delegación activa.')
        return delegacion
    return actor_activo(usuario, Rol.DELEGADO).delegacion


@transaction.atomic
def guardar_metas(usuario, cargo, periodo, valores, delegacion=None):
    """Crea o actualiza la meta de cada ítem indicado. Todo se valida junto y un error lo revierte."""
    delegacion = actor_de_metas(usuario, delegacion)
    cargo = Cargo.objects.get(pk=cargo.pk)
    periodo = Periodo.objects.select_for_update().get(pk=periodo.pk)
    if not cargo.activo or not periodo.abierto:
        raise ValidationError('El cargo debe estar activo y el período abierto.')
    items = {i.pk: i for i in Item.objects.select_for_update().filter(
        pk__in=valores, delegacion_id=delegacion.pk, cargo=cargo, activo=True)}
    if set(items) != set(valores):
        raise ValidationError('Hay ítems inexistentes, inactivos o de otra delegación.')
    guardadas = []
    for item_id, (peso, objetivo) in valores.items():
        meta = MetaItem.objects.filter(item_id=item_id, periodo=periodo).first() or MetaItem(item=items[item_id], periodo=periodo)
        meta.peso, meta.objetivo = peso, objetivo
        meta.clean_fields()
        meta.save()
        guardadas.append(meta)
    for meta in guardadas:  # con el estado final ya guardado, redistribuir 40/60 a 70/30 no da falsos excesos
        meta.full_clean()


def armar_filas(delegacion, cargo, periodo, formulario=None):
    """Filas de la tabla: valores guardados, avance, % de cumplimiento y aporte ponderado."""
    items = list(items_del_grupo(delegacion.pk, cargo))
    metas = metas_del_periodo(items, periodo) if periodo else {}
    avances = avances_por_item(delegacion.pk, cargo, periodo) if periodo else {}
    filas, total_peso, total_ponderado = [], 0, 0
    for item in items:
        meta = metas.get(item.pk)
        avance = avances.get(item.pk, 0)
        porcentaje, ponderado = cumplimiento_item(meta.peso, meta.objetivo, avance) if meta else (0, 0)
        total_peso += meta.peso if meta else 0
        total_ponderado += ponderado
        filas.append({
            'item': item, 'meta': meta, 'avance': avance, 'porcentaje': porcentaje,
            'pct': redondear(porcentaje), 'nivel': nivel(porcentaje), 'ponderado': ponderado,
            'campo_peso': formulario[f'peso_{item.pk}'] if formulario and item.activo else None,
            'campo_objetivo': formulario[f'objetivo_{item.pk}'] if formulario and item.activo else None,
        })
    return filas, total_peso, total_ponderado
