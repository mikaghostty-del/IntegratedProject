from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('actividades', '0012_vinculo_comunal')]
    operations = [
        # T8, S9: territorio opcional aditivo en la actividad. Sin cambios en
        # datos existentes: los registros históricos quedan con el valor por
        # defecto vacío.
        migrations.AddField(model_name='actividad', name='territorio',
                            field=models.CharField('Territorio', max_length=200, blank=True, default='')),
    ]
