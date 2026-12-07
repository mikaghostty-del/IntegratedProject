from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('organizacion', '0005_reglaalerta'), migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name='FelicitacionReclamo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tipo', models.CharField(choices=[('felicitacion', 'Felicitación'), ('reclamo', 'Reclamo')], max_length=12)),
                ('fecha', models.DateField()),
                ('asunto', models.CharField(max_length=150)),
                ('descripcion', models.TextField(max_length=5000)),
                ('procedencia', models.CharField(max_length=255)),
                ('creado_en', models.DateTimeField(auto_now_add=True)),
                ('creado_por', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='felicitaciones_reclamos_creados', to=settings.AUTH_USER_MODEL)),
                ('delegacion', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='felicitaciones_reclamos', to='organizacion.delegacion')),
            ],
            options={'ordering': ('-fecha', '-pk'), 'constraints': [models.CheckConstraint(condition=models.Q(tipo__in=['felicitacion', 'reclamo']), name='felicitacion_reclamo_tipo_valido')]},
        ),
    ]
