from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('actividades', '0007_campos_municipales')]

    operations = [
        migrations.AddField(model_name='actividad', name='tipo_declarado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('ejecucion', 'Ejecución'), ('preparacion', 'Preparación')], default='', max_length=12, verbose_name='Tipo de gestión')),
        migrations.AddField(model_name='actividad', name='beneficiario_declarado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('otro', 'Otra persona'), ('delegado', 'Delegado')], default='', max_length=8, verbose_name='Beneficiario')),
        migrations.AddField(model_name='actividad', name='tipo_confirmado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('ejecucion', 'Ejecución'), ('preparacion', 'Preparación')], default='', max_length=12)),
        migrations.AddField(model_name='actividad', name='beneficiario_confirmado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('otro', 'Otra persona'), ('delegado', 'Delegado')], default='', max_length=8)),
        migrations.AddField(model_name='actividad', name='puntuar', field=models.BooleanField(blank=True, default=None, null=True)),
        migrations.AddField(model_name='actividad', name='revision_puntaje', field=models.PositiveIntegerField(default=1)),
        migrations.AddField(model_name='solicitud', name='tipo_declarado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('ejecucion', 'Ejecución'), ('preparacion', 'Preparación')], default='', max_length=12, verbose_name='Tipo de gestión')),
        migrations.AddField(model_name='solicitud', name='beneficiario_declarado', field=models.CharField(blank=True, choices=[('', 'Sin declarar'), ('otro', 'Otra persona'), ('delegado', 'Delegado')], default='', max_length=8, verbose_name='Beneficiario')),
        migrations.AlterField(model_name='cambioactividad', name='accion', field=models.CharField(choices=[('registrada', 'Actividad registrada'), ('asignada', 'Actividad asignada'), ('modificada', 'Datos modificados'), ('evidencia_entregada', 'Evidencia entregada'), ('evidencia_corregida', 'Evidencia corregida'), ('aprobada', 'Evidencia aprobada'), ('rechazada', 'Evidencia rechazada'), ('puntaje', 'Decisión de puntaje')], max_length=24)),
    ]
