from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("actividades", "0005_solicitudes_futuras"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CupoDiario",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("dia", models.DateField()),
                ("usados", models.PositiveSmallIntegerField(default=0)),
                ("funcionario", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to=settings.AUTH_USER_MODEL)),
            ],
            options={"constraints": [
                models.UniqueConstraint(fields=("funcionario", "dia"), name="cupo_funcionario_dia"),
                models.CheckConstraint(condition=models.Q(usados__lte=7), name="cupo_maximo_siete"),
            ]},
        ),
    ]
