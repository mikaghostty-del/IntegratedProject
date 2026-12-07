# Generated for Sistema SGR - Registro de Ausencias

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cuentas', '0005_permisos_felicitaciones_reclamos'),
    ]

    operations = [
        migrations.CreateModel(
            name='Ausencia',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('motivo', models.CharField(choices=[('vacaciones', 'Vacaciones'), ('licencia_medica', 'Licencia médica'), ('dia_administrativo', 'Día administrativo')], max_length=25, verbose_name='motivo')),
                ('fecha_inicio', models.DateField(verbose_name='fecha de inicio')),
                ('dias', models.PositiveIntegerField(default=1, verbose_name='días ausente')),
                ('observaciones', models.TextField(blank=True, max_length=500, verbose_name='observaciones')),
                ('creado_en', models.DateTimeField(auto_now_add=True, verbose_name='registrado en')),
                ('funcionario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='ausencias', to=settings.AUTH_USER_MODEL, verbose_name='funcionario')),
                ('registrado_por', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='ausencias_registradas', to=settings.AUTH_USER_MODEL, verbose_name='registrado por')),
            ],
            options={
                'verbose_name': 'ausencia',
                'verbose_name_plural': 'ausencias',
                'ordering': ('-fecha_inicio', '-creado_en'),
            },
        ),
        migrations.AddConstraint(
            model_name='ausencia',
            constraint=models.CheckConstraint(condition=models.Q(motivo__in=['vacaciones', 'licencia_medica', 'dia_administrativo']), name='ausencia_motivo_valido'),
        ),
        migrations.AddConstraint(
            model_name='ausencia',
            constraint=models.CheckConstraint(condition=models.Q(dias__gte=1), name='ausencia_dias_minimo_uno'),
        ),
    ]
