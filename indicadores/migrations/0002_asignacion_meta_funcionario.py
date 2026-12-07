"""Asignación de metas por funcionario: creación del esquema (S1-S3).

Solo esquema. La copia inicial de la plantilla del período abierto vive en
``0003_copiar_metas_periodo_abierto``, como migración de datos atómica y separada, para
que un fallo de validación pueda revertirse sin mezclar DDL en MySQL.
"""
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('indicadores', '0001_initial'),
        # Dependencia concreta con las columnas de identidad que usa el esquema:
        # rol, delegación y cargo del Usuario canónico.
        ('cuentas', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='AsignacionMetaFuncionario',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('objetivo', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='cantidad exigida')),
                ('peso', models.PositiveIntegerField(validators=[django.core.validators.MinValueValidator(1)], verbose_name='ponderación individual')),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
                ('actualizado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones_metas_actualizadas', to=settings.AUTH_USER_MODEL, verbose_name='actualizado por')),
                ('funcionario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones_metas', to=settings.AUTH_USER_MODEL, verbose_name='funcionario')),
                ('item', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones_funcionarios', to='indicadores.item', verbose_name='ítem')),
                ('periodo', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones_funcionarios', to='indicadores.periodo', verbose_name='período')),
            ],
            options={
                'verbose_name': 'asignación de meta por funcionario',
                'verbose_name_plural': 'asignaciones de metas por funcionario',
                'ordering': ('periodo_id', 'funcionario_id', 'item_id'),
                'constraints': [
                    models.UniqueConstraint(fields=('funcionario', 'item', 'periodo'), name='asignacion_meta_funcionario_unica', violation_error_message='Este funcionario ya tiene una meta de este ítem en este período.'),
                    models.CheckConstraint(condition=models.Q(('objetivo__gte', 1)), name='asignacion_meta_funcionario_objetivo_positivo'),
                    models.CheckConstraint(condition=models.Q(('peso__gte', 1), ('peso__lte', 100)), name='asignacion_meta_funcionario_peso_valido'),
                ],
            },
        ),
    ]
