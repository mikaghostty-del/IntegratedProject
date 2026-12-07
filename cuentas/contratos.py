"""Datos compartidos de usuarios, sin dependencias de formularios ni servicios."""

CAMPOS_USUARIO = ("email", "first_name", "last_name", "rol", "delegacion", "cargo", "is_active")
CAMPOS_ESTADO = CAMPOS_USUARIO + ("password", "version_sesion", "is_staff", "is_superuser")


def estado_usuario(usuario):
    """Capturar valores y claves foráneas antes de modificar la instancia."""
    return tuple(getattr(usuario, usuario._meta.get_field(campo).attname) for campo in CAMPOS_ESTADO)
