"""Reglas de identidad reutilizables, sin consultas ni escrituras de datos."""

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db.models import TextChoices


class Rol(TextChoices):
    ADMINISTRADOR = "Administrador", "Administrador"
    COORDINADOR = "Coordinador", "Coordinador"
    DELEGADO = "Delegado", "Delegado"
    FUNCIONARIO = "Funcionario", "Funcionario"


def normalizar_correo(valor):
    """Aplicar strip y lower de Python a la dirección completa antes de validarla."""
    if not isinstance(valor, str) or not valor.strip():
        raise ValidationError({"email": "El correo es obligatorio."})
    correo = valor.strip().lower()
    if len(correo) > 254:
        raise ValidationError({"email": "El correo no puede superar 254 caracteres."})
    try:
        validate_email(correo)
    except ValidationError:
        raise ValidationError({"email": "Ingrese un correo válido."}) from None
    return correo


def normalizar_nombre(valor, campo="nombre"):
    if not isinstance(valor, str) or not valor.strip():
        raise ValidationError({campo: "El nombre es obligatorio y no puede contener solo espacios."})
    nombre = valor.strip()
    if len(nombre) > 150:
        raise ValidationError({campo: "El nombre no puede superar 150 caracteres."})
    return nombre


def validar_asignaciones(rol, delegacion_id, cargo_id):
    """Validar presencia y cardinalidad; la existencia de las FK corresponde al ORM."""
    errores = {}
    if rol not in Rol.values:
        errores["rol"] = "Seleccione exactamente uno de los cuatro roles permitidos."
    for campo, valor in (("delegacion", delegacion_id), ("cargo", cargo_id)):
        if isinstance(valor, (list, tuple, set, dict)):
            errores[campo] = "Solo se admite una referencia por usuario."
    if rol in (Rol.DELEGADO, Rol.FUNCIONARIO) and delegacion_id is None:
        errores["delegacion"] = "Este rol requiere una delegación."
    if rol == Rol.FUNCIONARIO and cargo_id is None:
        errores["cargo"] = "El rol Funcionario requiere un cargo."
    if errores:
        raise ValidationError(errores)


def validar_booleanos(datos):
    for campo in ("is_staff", "is_superuser", "is_active", "contrasena_temporal"):
        if campo in datos and type(datos[campo]) is not bool:
            raise ValidationError({campo: "Utilice un valor booleano explícito: True o False."})
