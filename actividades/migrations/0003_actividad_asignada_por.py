from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("actividades", "0002_evidencia_validacion"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [migrations.AddField(
        model_name="actividad", name="asignada_por",
        field=models.ForeignKey(
            blank=True, null=True, editable=False,
            on_delete=django.db.models.deletion.PROTECT,
            related_name="actividades_asignadas", to=settings.AUTH_USER_MODEL),
    )]
