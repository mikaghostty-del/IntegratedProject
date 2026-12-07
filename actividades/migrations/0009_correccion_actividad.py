from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ('actividades', '0008_elegibilidad_puntaje'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='CorreccionActividad',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('motivo', models.TextField()),
                ('estado', models.CharField(choices=[('solicitada', 'Solicitada'), ('enviada', 'Enviada'), ('aprobada', 'Aprobada; espera puntaje'), ('resuelta', 'Resuelta')], default='solicitada', max_length=10)),
                ('solicitada_en', models.DateTimeField(auto_now_add=True)),
                ('datos_originales', models.JSONField(default=dict)),
                ('foto_original', models.CharField(max_length=500)),
                ('actividad', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='correcciones', to='actividades.actividad')),
                ('actor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='correcciones_solicitadas', to=settings.AUTH_USER_MODEL)),
            ],
            options={'constraints': [models.UniqueConstraint(condition=models.Q(('estado__in', ['solicitada', 'enviada', 'aprobada'])), fields=('actividad',), name='una_correccion_activa')]},
        ),
        migrations.CreateModel(
            name='VersionCorreccion',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('foto', models.CharField(max_length=500)),
                ('creada_en', models.DateTimeField(auto_now_add=True)),
                ('actor', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
                ('correccion', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='versiones', to='actividades.correccionactividad')),
            ],
        ),
        migrations.AlterField(
            model_name='cambioactividad', name='accion',
            field=models.CharField(choices=[('registrada', 'Actividad registrada'), ('asignada', 'Actividad asignada'), ('modificada', 'Datos modificados'), ('evidencia_entregada', 'Evidencia entregada'), ('evidencia_corregida', 'Evidencia corregida'), ('aprobada', 'Evidencia aprobada'), ('rechazada', 'Evidencia rechazada'), ('puntaje', 'Decisión de puntaje'), ('solicitud_correccion', 'Corrección solicitada')], max_length=24),
        ),
    ]
