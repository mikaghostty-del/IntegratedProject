"""Escrituras acotadas; las metas históricas y actividades nunca se reemplazan."""
from django.core.exceptions import ValidationError
from django.db import transaction
from cuentas.validadores import Rol
from organizacion.models import Cargo
from .formularios import FilasMetas
from .models import Item, MetaItem, Periodo
from .permisos import actor_activo
from .selectores import metas_del_grupo


@transaction.atomic
def guardar_pauta(usuario, cargo, periodo, datos):
    actor = actor_activo(usuario, Rol.DELEGADO)
    cargo = Cargo.objects.get(pk=cargo.pk)
    periodo = Periodo.objects.select_for_update().get(pk=periodo.pk)
    if not cargo.activo or not periodo.abierto:
        raise ValidationError('El cargo debe estar activo y el período abierto.')
    filas = FilasMetas(datos, prefix='filas')
    if not filas.is_valid():
        raise ValidationError('Revise las filas de la pauta.')
    propuestas = [f.cleaned_data for f in filas if f.cleaned_data]
    actuales = {m.pk: m for m in metas_del_grupo(actor, cargo, periodo).select_for_update()}
    ids = [f['meta'] for f in propuestas if f.get('meta') is not None]
    if len(ids) != len(set(ids)) or set(ids) != set(actuales):
        raise ValidationError('Debe enviar todas las metas actuales del grupo, sin referencias ajenas.')
    resultado = []
    for fila in propuestas:
        meta = actuales.get(fila.get('meta'))
        if meta is not None and not meta.item.activo:
            raise ValidationError('La pauta contiene un ítem inactivo.')
        if meta is not None and meta.item.nombre != fila['nombre']:
            raise ValidationError('El nombre de un ítem existente no se puede cambiar desde la pauta.')
        if meta is None:
            item = Item(nombre=fila['nombre'], cargo=cargo, delegacion=actor.delegacion)
            item.full_clean()
            item.save()
            meta = MetaItem(item=item, periodo=periodo)
        meta.peso = fila['peso']
        meta.objetivo = fila['objetivo']
        meta.clean_fields()
        meta.save()
        resultado.append(meta)
    # Validar el estado final permite redistribuir 40/60 a 70/30 sin falsos
    # excesos temporales. Un error revierte toda la transacción.
    for meta in resultado:
        meta.full_clean()


@transaction.atomic
def gestionar_periodo(usuario, accion, formulario, identificador=None):
    actor_activo(usuario, Rol.ADMINISTRADOR)
    list(Periodo.objects.select_for_update().values_list('pk', flat=True))
    if accion == 'crear':
        periodo = formulario.save(commit=False)
    elif accion in ('abrir', 'cerrar', 'renombrar'):
        try:
            periodo = Periodo.objects.get(pk=identificador)
        except (Periodo.DoesNotExist, ValueError, TypeError):
            raise ValidationError('Seleccione un período válido.') from None
        if accion == 'renombrar':
            if not formulario.is_valid():
                raise ValidationError([str(e) for errores in formulario.errors.values() for e in errores])
            periodo.nombre = formulario.cleaned_data['nombre']
            # No escribir fechas ni estado al corregir una etiqueta histórica.
            periodo.save(update_fields=['nombre'])
            return
        periodo.abierto = accion == 'abrir'
    else:
        raise ValidationError('Acción no admitida.')
    periodo.full_clean()
    periodo.save()
