from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

import organizacion.models


class Migration(migrations.Migration):
    """S1, S4, S9: asignación a funcionario, respaldo privado y metas trimestrales.

    Los campos nuevos son opcionales para no tocar los registros históricos:
    conservan funcionario nulo y respaldo vacío.
    """

    dependencies = [
        ('organizacion', '0009_personas_directiva'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='felicitacionreclamo',
            name='funcionario',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name='felicitaciones_reclamos_asignadas',
                                    to=settings.AUTH_USER_MODEL, verbose_name='funcionario'),
        ),
        migrations.AddField(
            model_name='felicitacionreclamo',
            name='respaldo',
            field=models.FileField(blank=True, help_text='PDF, JPG o PNG hasta 5 MB. Obligatorio en felicitaciones.',
                                   upload_to=organizacion.models._ruta_respaldo,
                                   validators=[organizacion.models.validar_archivo_respaldo],
                                   verbose_name='respaldo formal'),
        ),
        migrations.CreateModel(
            name='MetaFelicitacionReclamo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('anio', models.PositiveIntegerField(verbose_name='año')),
                ('trimestre', models.PositiveSmallIntegerField(choices=[(1, 'Primer trimestre'), (2, 'Segundo trimestre'),
                                                                        (3, 'Tercer trimestre'), (4, 'Cuarto trimestre')],
                                                                verbose_name='trimestre')),
                ('meta_felicitaciones', models.IntegerField(default=0, verbose_name='meta de felicitaciones')),
                ('maximo_reclamos', models.IntegerField(default=0, verbose_name='máximo de reclamos deseados')),
                ('actualizado_en', models.DateTimeField(auto_now=True)),
                ('actualizado_por', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                                                      related_name='metas_felicitaciones_reclamos_actualizadas',
                                                      to=settings.AUTH_USER_MODEL)),
                ('funcionario', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                  related_name='metas_felicitaciones_reclamos',
                                                  to=settings.AUTH_USER_MODEL, verbose_name='funcionario')),
            ],
            options={
                'verbose_name': 'meta trimestral de felicitaciones y reclamos',
                'verbose_name_plural': 'metas trimestrales de felicitaciones y reclamos',
                'ordering': ('-anio', '-trimestre', 'funcionario__pk'),
                'constraints': [
                    models.UniqueConstraint(fields=('funcionario', 'anio', 'trimestre'),
                                            name='meta_felicitacion_reclamo_unica'),
                    models.CheckConstraint(condition=models.Q(('trimestre__gte', 1), ('trimestre__lte', 4)),
                                           name='meta_felicitacion_reclamo_trimestre_valido'),
                    models.CheckConstraint(condition=models.Q(('meta_felicitaciones__gte', 0)),
                                           name='meta_felicitacion_reclamo_felicitaciones_no_negativa'),
                    models.CheckConstraint(condition=models.Q(('maximo_reclamos__gte', 0)),
                                           name='meta_felicitacion_reclamo_reclamos_no_negativo'),
                ],
            },
        ),
    ]
