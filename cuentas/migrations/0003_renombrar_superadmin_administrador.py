"""Renombrar el rol sin alterar identidades, permisos ni versiones de sesión."""

from django.db import migrations, models


def renombrar_administrador(apps, schema_editor):
    Usuario = apps.get_model("cuentas", "Usuario")
    Usuario.objects.using(schema_editor.connection.alias).filter(
        rol="Superadmin",
    ).update(rol="Administrador")


def restaurar_superadmin(apps, schema_editor):
    Usuario = apps.get_model("cuentas", "Usuario")
    Usuario.objects.using(schema_editor.connection.alias).filter(
        rol="Administrador",
    ).update(rol="Superadmin")


class Migration(migrations.Migration):
    dependencies = [
        ("cuentas", "0002_usuario_version_sesion"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="usuario", name="usuario_rol_valido",
        ),
        migrations.AlterField(
            model_name="usuario", name="rol",
            field=models.CharField(
                "rol", max_length=13,
                choices=[
                    ("Administrador", "Administrador"), ("Coordinador", "Coordinador"),
                    ("Delegado", "Delegado"), ("Funcionario", "Funcionario"),
                ],
            ),
        ),
        migrations.RunPython(renombrar_administrador, restaurar_superadmin),
        migrations.AddConstraint(
            model_name="usuario",
            constraint=models.CheckConstraint(
                condition=models.Q(rol__in=[
                    "Administrador", "Coordinador", "Delegado", "Funcionario",
                ]),
                name="usuario_rol_valido",
                violation_error_message="El rol debe pertenecer al contrato de identidad.",
            ),
        ),
    ]
