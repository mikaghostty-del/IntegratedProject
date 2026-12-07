from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('actividades', '0006_cupo_diario')]
    operations = [
        migrations.AddField(model_name='solicitud', name='territorio',
                            field=models.CharField('Territorio', max_length=200, blank=True, default='')),
        migrations.AddField(model_name='solicitud', name='origen',
                            field=models.CharField('Origen', max_length=20, blank=True, default='',
                                                   choices=[('interna_municipal', 'Interna municipal'),
                                                            ('externa_comunidad', 'Externa de la comunidad')])),
        migrations.AddField(model_name='solicitud', name='area_persona',
                            field=models.CharField('Área / persona', max_length=200, blank=True, default='')),
    ]
