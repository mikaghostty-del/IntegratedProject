"""Vínculo comunal opcional para Actividad y Solicitud (T2, S1-S2).

Campos opcionales del catálogo comunal y la instantánea del nombre de la
organización con el que se registró. El texto manual de contacto, teléfono y
``junta_vecinos`` permanece intacto: queda como respaldo de los registros
históricos sin vínculo.
"""
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("actividades", "0011_evidenciacomplementaria"),
        ("organizacion", "0013_retiro_metas_trimestrales"),
    ]

    operations = [
        migrations.AddField(
            model_name="actividad",
            name="contacto_persona",
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="contactos_de_actividad",
                to="organizacion.persona", verbose_name="persona de contacto"),
        ),
        migrations.AddField(
            model_name="actividad",
            name="organizacion",
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="actividades_comunales",
                to="organizacion.organizacioncomunitaria",
                verbose_name="organización comunal"),
        ),
        migrations.AddField(
            model_name="actividad",
            name="organizacion_nombre",
            field=models.CharField(
                blank=True, default="",
                max_length=150,
                verbose_name="Nombre de la organización comunal"),
        ),
        migrations.AddField(
            model_name="solicitud",
            name="contacto_persona",
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="contactos_de_solicitud",
                to="organizacion.persona", verbose_name="persona de contacto"),
        ),
        migrations.AddField(
            model_name="solicitud",
            name="organizacion",
            field=models.ForeignKey(
                blank=True, null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="solicitudes_comunales",
                to="organizacion.organizacioncomunitaria",
                verbose_name="organización comunal"),
        ),
        migrations.AddField(
            model_name="solicitud",
            name="organizacion_nombre",
            field=models.CharField(
                blank=True, default="",
                max_length=150,
                verbose_name="Nombre de la organización comunal"),
        ),
    ]
