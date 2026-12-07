"""Retira solo la configuración trimestral de metas de felicitaciones y reclamos.

S3: las metas de trimestre salen del sistema junto con sus pantallas. La migración
elimina únicamente esa tabla de configuración: los registros de felicitaciones y
reclamos, sus respaldos, los permisos y las reglas de puntaje (+10/−30) y de alertas
no dependen de ella y se conservan intactos.
"""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('organizacion', '0012_merge_persona_felicitaciones'),
    ]

    operations = [
        migrations.DeleteModel(name='MetaFelicitacionReclamo'),
    ]
