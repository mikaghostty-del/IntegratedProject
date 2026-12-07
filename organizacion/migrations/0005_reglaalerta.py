from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def sembrar_reglas(apps, schema_editor):
    Regla = apps.get_model('organizacion', 'ReglaAlerta')
    Regla.objects.using(schema_editor.connection.alias).bulk_create([
        Regla(nombre='Solicitud por vencer', tipo='por_vencer', dias_anticipacion=7, prioridad='advertencia', activa=True),
        Regla(nombre='Solicitud vencida', tipo='vencida', dias_anticipacion=0, prioridad='critica', activa=True),
    ])


class Migration(migrations.Migration):
    dependencies = [('organizacion', '0004_perfil_organizacion_comunitaria'),
                    migrations.swappable_dependency(settings.AUTH_USER_MODEL)]

    operations = [
        migrations.CreateModel(
            name='ReglaAlerta',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=150)),
                ('tipo', models.CharField(choices=[('por_vencer', 'Por vencer'), ('vencida', 'Vencida')], max_length=10, unique=True)),
                ('dias_anticipacion', models.PositiveIntegerField(default=0)),
                ('prioridad', models.CharField(choices=[('advertencia', 'Advertencia'), ('critica', 'Crítica')], max_length=11)),
                ('activa', models.BooleanField(default=True)),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
                ('actualizado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='reglas_alerta_actualizadas', to=settings.AUTH_USER_MODEL)),
            ],
            options={'constraints': [
                models.CheckConstraint(condition=models.Q(tipo__in=['por_vencer', 'vencida']), name='regla_alerta_tipo_valido'),
                models.CheckConstraint(condition=models.Q(prioridad__in=['advertencia', 'critica']), name='regla_alerta_prioridad_valida'),
                models.CheckConstraint(condition=models.Q(dias_anticipacion__gte=0), name='regla_alerta_dias_no_negativos'),
                models.CheckConstraint(condition=~models.Q(tipo='vencida') | models.Q(dias_anticipacion=0), name='regla_alerta_vencida_dias_cero'),
            ]},
        ),
        migrations.RunPython(sembrar_reglas, migrations.RunPython.noop),
    ]
