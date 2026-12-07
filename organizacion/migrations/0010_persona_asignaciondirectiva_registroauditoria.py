"""Personas, asignaciones con vigencia y auditoría, preservando la directiva existente."""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def preservar_directiva(apps, schema_editor):
    """Copia la directiva existente sin inventar RUT ni fusionar nombres iguales.

    Cada fila de ``PersonaDirectiva`` se convierte en una ``Persona`` preservada
    con ``rut`` vacío y en una asignación titular sin fechas conocidas. La tabla
    anterior no se modifica: la interfaz vigente la sigue usando hasta la T2.
    Se conservan nombre, teléfono y correo tal como estaban, y cada preservación
    queda registrada en la auditoría sin duplicar datos personales.
    """
    PersonaDirectiva = apps.get_model('organizacion', 'PersonaDirectiva')
    Persona = apps.get_model('organizacion', 'Persona')
    AsignacionDirectiva = apps.get_model('organizacion', 'AsignacionDirectiva')
    RegistroAuditoria = apps.get_model('organizacion', 'RegistroAuditoria')
    for anterior in PersonaDirectiva.objects.order_by('pk').iterator():
        persona = Persona.objects.create(
            rut='', nombre=anterior.nombre, telefono=anterior.telefono or '',
            email=anterior.email or '', preservada=True)
        AsignacionDirectiva.objects.create(
            persona_id=persona.pk, organizacion_id=anterior.organizacion_id,
            cargo=anterior.cargo, tipo='titular', preservada=True)
        RegistroAuditoria.objects.create(
            modelo='persona', objeto_id=persona.pk, accion='preservacion',
            detalle={'origen': 'persona_directiva', 'origen_id': anterior.pk,
                     'campos_sin_completar': ['rut', 'fecha_inicio']})


class Migration(migrations.Migration):

    dependencies = [
        ('organizacion', '0009_personas_directiva'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Persona',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('rut', models.CharField(blank=True, max_length=12, verbose_name='RUT')),
                ('nombre', models.CharField(max_length=150, verbose_name='nombre')),
                ('telefono', models.CharField(blank=True, max_length=30, verbose_name='teléfono')),
                ('email', models.EmailField(blank=True, max_length=254, verbose_name='email')),
                ('preservada', models.BooleanField(default=False, editable=False, verbose_name='preservada de la directiva anterior')),
            ],
            options={
                'verbose_name': 'persona',
                'verbose_name_plural': 'personas',
                'ordering': ('nombre', 'pk'),
                'constraints': [models.UniqueConstraint(condition=models.Q(('rut', ''), _negated=True), fields=('rut',), name='persona_rut_unico')],
            },
        ),
        migrations.CreateModel(
            name='AsignacionDirectiva',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('cargo', models.CharField(blank=True, choices=[('presidente', 'Presidente'), ('vicepresidente', 'Vicepresidente'), ('secretario', 'Secretario'), ('tesorero', 'Tesorero'), ('director', 'Director')], max_length=20, verbose_name='cargo')),
                ('tipo', models.CharField(blank=True, choices=[('titular', 'Titular'), ('suplente', 'Suplente')], max_length=10, verbose_name='tipo')),
                ('fecha_inicio', models.DateField(blank=True, null=True, verbose_name='fecha de inicio')),
                ('fecha_termino_prevista', models.DateField(blank=True, null=True, verbose_name='término previsto')),
                ('fecha_termino_efectiva', models.DateField(blank=True, null=True, verbose_name='término efectivo')),
                ('respaldo_fecha', models.DateField(blank=True, null=True, verbose_name='fecha del respaldo documental')),
                ('respaldo_referencia', models.CharField(blank=True, help_text='Acta, certificado o documento que acredita la directiva; la carga de archivos queda para una etapa posterior.', max_length=200, verbose_name='referencia del respaldo documental')),
                ('preservada', models.BooleanField(default=False, editable=False, verbose_name='preservada de la directiva anterior')),
                ('organizacion', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones', to='organizacion.organizacioncomunitaria', verbose_name='organización')),
                ('persona', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='asignaciones', to='organizacion.persona', verbose_name='persona')),
            ],
            options={
                'verbose_name': 'asignación de directiva o contacto',
                'verbose_name_plural': 'asignaciones de directiva o contacto',
                'ordering': ('organizacion', 'cargo', 'fecha_inicio', 'pk'),
                'constraints': [models.CheckConstraint(condition=models.Q(('tipo__in', ['', 'titular', 'suplente'])), name='asignacion_tipo_valido'), models.CheckConstraint(condition=models.Q(('cargo__in', ['', 'presidente', 'vicepresidente', 'secretario', 'tesorero', 'director'])), name='asignacion_cargo_valido'), models.CheckConstraint(condition=models.Q(models.Q(('cargo', ''), ('tipo', '')), models.Q(models.Q(('cargo', ''), _negated=True), models.Q(('tipo', ''), _negated=True)), _connector='OR'), name='asignacion_cargo_tipo_juntos'), models.CheckConstraint(condition=models.Q(('fecha_inicio__isnull', True), ('fecha_termino_prevista__isnull', True), ('fecha_termino_prevista__gte', models.F('fecha_inicio')), _connector='OR'), name='asignacion_termino_previsto_valido'), models.CheckConstraint(condition=models.Q(('fecha_inicio__isnull', True), ('fecha_termino_efectiva__isnull', True), ('fecha_termino_efectiva__gte', models.F('fecha_inicio')), _connector='OR'), name='asignacion_termino_efectivo_valido')],
            },
        ),
        migrations.CreateModel(
            name='RegistroAuditoria',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('modelo', models.CharField(max_length=40, verbose_name='modelo')),
                ('objeto_id', models.PositiveBigIntegerField(verbose_name='identificador del objeto')),
                ('accion', models.CharField(choices=[('creacion', 'Creación'), ('modificacion', 'Modificación'), ('preservacion', 'Preservación de migración')], max_length=15, verbose_name='acción')),
                ('detalle', models.JSONField(blank=True, default=dict, help_text='Contexto del cambio: registra nombres de campos, nunca valores personales.', verbose_name='detalle')),
                ('fecha', models.DateTimeField(auto_now_add=True, verbose_name='fecha')),
                ('actor', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='auditorias_organizacion', to=settings.AUTH_USER_MODEL, verbose_name='responsable')),
            ],
            options={
                'verbose_name': 'registro de auditoría',
                'verbose_name_plural': 'registros de auditoría',
                'ordering': ('-fecha', '-pk'),
                'constraints': [models.CheckConstraint(condition=models.Q(('accion__in', ['creacion', 'modificacion', 'preservacion'])), name='auditoria_accion_valida')],
            },
        ),
        migrations.RunPython(preservar_directiva, migrations.RunPython.noop),
    ]
