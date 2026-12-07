from django.db import migrations


def crear(apps, schema_editor):
    alias = schema_editor.connection.alias
    Grupo = apps.get_model('auth', 'Group')
    Permiso = apps.get_model('auth', 'Permission')
    Tipo = apps.get_model('contenttypes', 'ContentType')
    tipo, _ = Tipo.objects.using(alias).get_or_create(app_label='cuentas', model='usuario')
    lectura, _ = Permiso.objects.using(alias).get_or_create(content_type=tipo, codename='perfil_felicitaciones_lectura', defaults={'name': 'Consultar felicitaciones y reclamos según alcance'})
    creacion, _ = Permiso.objects.using(alias).get_or_create(content_type=tipo, codename='perfil_felicitaciones_creacion', defaults={'name': 'Registrar felicitaciones y reclamos de la delegación'})
    for rol in ('Administrador', 'Coordinador', 'Delegado', 'Funcionario'):
        grupo, _ = Grupo.objects.using(alias).get_or_create(name=f'Perfil: {rol}')
        grupo.permissions.add(lectura)
        if rol == 'Delegado':
            grupo.permissions.add(creacion)


class Migration(migrations.Migration):
    dependencies = [('cuentas', '0004_grupos_perfil')]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
