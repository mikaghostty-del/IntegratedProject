"""Copia inicial de la plantilla del período abierto a cada funcionario compatible (S6, S7).

Migración de datos, atómica y sin DDL. Antes de escribir una sola fila valida la
plantilla de origen con el contrato vigente de ``MetaItem``: cantidad positiva,
ponderación entre 1 y 100 y suma por cargo/delegación/período de hasta 100 %. Si algún
grupo no lo cumple, falla con el detalle y no normaliza, no omite grupos y no borra ni
modifica filas anteriores. Reutiliza las fechas reales del período abierto (nunca copia a
períodos cerrados) y no atribuye autor humano: ``actualizado_por`` queda nulo.
"""
from collections import defaultdict

from django.core.exceptions import ValidationError
from django.db import migrations


def copiar(apps, schema_editor):
    """Copia cantidades y ponderaciones exactas, sin repartirlas entre compañeros.

    Es idempotente por la clave única (funcionario, ítem, período): repetirla no duplica
    filas ni sobrescribe ajustes posteriores.
    """
    alias = schema_editor.connection.alias
    Periodo = apps.get_model('indicadores', 'Periodo')
    MetaItem = apps.get_model('indicadores', 'MetaItem')
    Asignacion = apps.get_model('indicadores', 'AsignacionMetaFuncionario')
    Usuario = apps.get_model('cuentas', 'Usuario')
    Cargo = apps.get_model('organizacion', 'Cargo')

    abiertos = list(Periodo.objects.using(alias).filter(abierto=True)
                    .values_list('pk', flat=True))
    if not abiertos:
        return  # sin período abierto no hay punto de partida que copiar

    plantillas = defaultdict(list)
    pesos = defaultdict(int)
    errores = []
    for meta in (MetaItem.objects.using(alias).filter(periodo_id__in=abiertos)
                 .values('pk', 'item_id', 'periodo_id', 'objetivo', 'peso',
                         'item__cargo_id', 'item__delegacion_id').order_by('pk')):
        grupo = (meta['periodo_id'], meta['item__cargo_id'], meta['item__delegacion_id'])
        if meta['objetivo'] < 1:
            errores.append(f"la meta {meta['pk']} tiene cantidad {meta['objetivo']} "
                           'y debe ser mayor que 0')
        if not 1 <= meta['peso'] <= 100:
            errores.append(f"la meta {meta['pk']} tiene ponderación {meta['peso']} "
                           'fuera del rango 1-100')
        pesos[grupo] += meta['peso']
        plantillas[(meta['item__cargo_id'], meta['item__delegacion_id'])].append(meta)
    errores.extend(
        f'las metas del período {periodo}, cargo {cargo} y delegación {delegacion} '
        f'suman {total} y no pueden pasar de 100'
        for (periodo, cargo, delegacion), total in sorted(pesos.items()) if total > 100)
    if errores:
        raise ValidationError('No se puede copiar la plantilla del período abierto: '
                              + '; '.join(errores) + '.')

    # Mismo criterio que la copia explícita: un cargo inactivo conserva su historial,
    # pero no recibe asignaciones nuevas.
    cargos_activos = set(Cargo.objects.using(alias).filter(activo=True)
                        .values_list('pk', flat=True))
    personas = Usuario.objects.using(alias).filter(
        is_active=True, rol='Funcionario').values('pk', 'cargo_id', 'delegacion_id')
    for persona in personas:
        if persona['cargo_id'] not in cargos_activos:
            continue
        for meta in plantillas.get((persona['cargo_id'], persona['delegacion_id']), ()):
            Asignacion.objects.using(alias).get_or_create(
                funcionario_id=persona['pk'], item_id=meta['item_id'],
                periodo_id=meta['periodo_id'],
                defaults={'objetivo': meta['objetivo'], 'peso': meta['peso']})


class Migration(migrations.Migration):

    atomic = True

    dependencies = [
        ('indicadores', '0002_asignacion_meta_funcionario'),
        # Dependencia concreta con las columnas de identidad que lee la copia:
        # rol, delegación y cargo del Usuario canónico.
        ('cuentas', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(copiar, migrations.RunPython.noop, atomic=True),
    ]
