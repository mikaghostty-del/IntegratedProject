from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('organizacion', '0003_organizacioncomunitaria')]

    operations = [
        migrations.AddField(
            model_name='organizacioncomunitaria', name='tipo',
            field=models.CharField(blank=True, choices=[('', 'Sin clasificar'), ('adulto_mayor', 'Adulto mayor'), ('deportiva', 'Deportiva'), ('centro_madres', 'Centro de madres'), ('cultural', 'Cultural'), ('juvenil', 'Juvenil'), ('comite', 'Comité'), ('otra_funcional', 'Otra funcional')], max_length=30, verbose_name='tipo'),
        ),
        migrations.AddField(model_name='organizacioncomunitaria', name='domicilio_legal', field=models.CharField(blank=True, max_length=255, verbose_name='domicilio legal')),
        migrations.AddField(model_name='organizacioncomunitaria', name='socios_activos', field=models.PositiveIntegerField(blank=True, null=True, verbose_name='socios activos')),
        migrations.AddField(model_name='organizacioncomunitaria', name='fecha_constitucion', field=models.DateField(blank=True, null=True, verbose_name='fecha constit.')),
        migrations.AddField(model_name='organizacioncomunitaria', name='numero_registro_pj', field=models.CharField(blank=True, max_length=100, verbose_name='Nº REG. P.J.')),
        migrations.AddField(model_name='organizacioncomunitaria', name='fecha_inscripcion', field=models.DateField(blank=True, null=True, verbose_name='fecha inscripc en reg.')),
        migrations.AddField(model_name='organizacioncomunitaria', name='registro_directorio', field=models.CharField(blank=True, max_length=100, verbose_name='REG. DIR. Nº')),
    ]
