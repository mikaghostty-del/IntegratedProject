# Generated for Sistema SGR - Actualización de motivos de ausencia

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('cuentas', '0006_ausencia'),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='ausencia',
            name='ausencia_motivo_valido',
        ),
        migrations.AlterField(
            model_name='ausencia',
            name='motivo',
            field=models.CharField(
                choices=[
                    ('vacaciones', 'Vacaciones'),
                    ('licencia_medica', 'Licencia médica'),
                    ('dia_administrativo', 'Día administrativo'),
                    ('dia_libre', 'Día libre'),
                    ('otro', 'Otro...'),
                ],
                max_length=25,
                verbose_name='motivo',
            ),
        ),
        migrations.AddConstraint(
            model_name='ausencia',
            constraint=models.CheckConstraint(
                condition=models.Q(
                    motivo__in=[
                        'vacaciones',
                        'licencia_medica',
                        'dia_administrativo',
                        'dia_libre',
                        'otro',
                    ]
                ),
                name='ausencia_motivo_valido',
            ),
        ),
    ]
