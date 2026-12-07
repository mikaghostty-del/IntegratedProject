"""Crear permisos antes de post_migrate y asociar perfiles existentes."""
from django.db import migrations

CAPACIDADES = {
    "usuarios": "Administrar usuarios globales", "delegados": "Administrar delegados",
    "funcionarios": "Administrar funcionarios de la delegación",
    "delegaciones": "Gestionar delegaciones", "cargos": "Gestionar cargos",
    "alertas": "Gestionar reglas de alertas",
    "comunitarias": "Consultar y gestionar organizaciones comunitarias según alcance",
    "indicadores": "Gestionar ítems y metas según alcance", "periodos": "Gestionar períodos",
    "actividades": "Gestionar actividades y solicitudes según alcance",
    "tableros": "Consultar tableros según alcance",
}
PERFILES = {
    "Administrador": ("usuarios", "delegaciones", "cargos", "alertas", "comunitarias", "indicadores", "periodos", "tableros"),
    "Coordinador": ("delegados", "delegaciones", "comunitarias", "tableros"),
    "Delegado": ("funcionarios", "comunitarias", "indicadores", "actividades", "tableros"),
    "Funcionario": ("comunitarias", "actividades", "tableros"),
}


def crear(apps, schema_editor):
    alias = schema_editor.connection.alias
    Usuario = apps.get_model("cuentas", "Usuario")
    Grupo = apps.get_model("auth", "Group")
    Permiso = apps.get_model("auth", "Permission")
    Tipo = apps.get_model("contenttypes", "ContentType")
    tipo, _ = Tipo.objects.using(alias).get_or_create(app_label="cuentas", model="usuario")
    for clave, descripcion in CAPACIDADES.items():
        Permiso.objects.using(alias).get_or_create(content_type=tipo, codename=f"perfil_{clave}", defaults={"name": descripcion})
    for rol, capacidades in PERFILES.items():
        grupo, _ = Grupo.objects.using(alias).get_or_create(name=f"Perfil: {rol}")
        grupo.permissions.add(*Permiso.objects.using(alias).filter(content_type=tipo, codename__in=[f"perfil_{c}" for c in capacidades]))
        for usuario in Usuario.objects.using(alias).filter(rol=rol).iterator():
            usuario.groups.add(grupo)


class Migration(migrations.Migration):
    dependencies = [("cuentas", "0003_renombrar_superadmin_administrador"), ("auth", "0012_alter_user_first_name_max_length"), ("contenttypes", "0002_remove_content_type_name")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
