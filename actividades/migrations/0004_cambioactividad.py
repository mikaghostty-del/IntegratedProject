from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('actividades', '0003_actividad_asignada_por'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='CambioActividad',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('accion', models.CharField(choices=[('registrada', 'Actividad registrada'), ('asignada', 'Actividad asignada'), ('modificada', 'Datos modificados'), ('evidencia_entregada', 'Evidencia entregada'), ('evidencia_corregida', 'Evidencia corregida'), ('aprobada', 'Evidencia aprobada'), ('rechazada', 'Evidencia rechazada')], max_length=24)),
                ('detalle', models.JSONField(blank=True, default=dict)),
                ('registrado_en', models.DateTimeField(auto_now_add=True)),
                ('actividad', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='cambios', to='actividades.actividad')),
                ('usuario', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name='cambios_en_actividades', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'verbose_name': 'cambio de actividad',
                'verbose_name_plural': 'cambios de actividades',
                'ordering': ['-registrado_en', '-pk'],
            },
        ),
        migrations.AddIndex(
            model_name='cambioactividad',
            index=models.Index(fields=['actividad', 'registrado_en'], name='act_cambio_act_fecha_idx'),
        ),
    ]
