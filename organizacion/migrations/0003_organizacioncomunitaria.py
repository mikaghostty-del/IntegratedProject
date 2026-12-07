from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('organizacion', '0002_campos_mantenimiento')]

    operations = [
        migrations.CreateModel(
            name='OrganizacionComunitaria',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('nombre', models.CharField(max_length=150, verbose_name='nombre')),
                ('clave_nombre', models.CharField(editable=False, max_length=64, unique=True)),
                ('activa', models.BooleanField(default=True)),
                ('delegacion', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='organizaciones_comunitarias', to='organizacion.delegacion')),
            ],
            options={'verbose_name': 'organización comunitaria', 'verbose_name_plural': 'organizaciones comunitarias', 'ordering': ('nombre', 'pk')},
        ),
    ]
