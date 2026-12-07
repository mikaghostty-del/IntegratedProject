"""Altas técnicas de Django con rol explícito y validación compartida."""

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import models

from .validadores import normalizar_correo, validar_booleanos


class ConsultaUsuario(models.QuerySet):
    """Bloquear atajos públicos que omitan la revocación de sesiones."""

    campos_protegidos = frozenset({"is_active", "version_sesion"})

    def update(self, **kwargs):
        self._validar_campos_masivos(kwargs)
        return super().update(**kwargs)

    def bulk_update(self, objs, fields, batch_size=None):
        self._validar_campos_masivos(fields)
        return super().bulk_update(objs, fields, batch_size=batch_size)

    def _validar_campos_masivos(self, campos):
        if self.campos_protegidos.intersection(campos):
            raise ValidationError("El estado activo y la versión de sesión no admiten cambios masivos.")

    def _actualizar_estado(self, *, activo, version):
        # Solo Usuario.save utiliza este acceso interno tras filtrar el estado observado.
        return super().update(is_active=activo, version_sesion=version)


class GestorUsuario(BaseUserManager.from_queryset(ConsultaUsuario)):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return normalizar_correo(email)

    def get_by_natural_key(self, username):
        try:
            correo = normalizar_correo(username)
        except ValidationError:
            raise self.model.DoesNotExist from None
        return self.get(email=correo)

    def _crear_usuario(self, email, password, datos):
        validar_booleanos(datos)
        if "rol" not in datos:
            raise ValidationError({"rol": "El alta requiere un rol explícito."})
        if not isinstance(password, str) or not password:
            raise ValidationError({"password": "La contraseña es obligatoria."})
        usuario = self.model(email=self.normalize_email(email), **datos)
        # Normalizar identificación antes de comparar similitud de contraseña.
        usuario.normalizar_identidad()
        validate_password(password, usuario)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra_fields):
        validar_booleanos(extra_fields)
        for campo in ("is_staff", "is_superuser"):
            if extra_fields.get(campo, False):
                raise ValidationError({campo: "create_user no admite privilegios técnicos."})
            extra_fields.setdefault(campo, False)
        return self._crear_usuario(email, password, extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        validar_booleanos(extra_fields)
        for campo in ("is_staff", "is_superuser"):
            if extra_fields.get(campo, True) is not True:
                raise ValidationError({campo: "create_superuser requiere el valor True."})
            extra_fields.setdefault(campo, True)
        # Las banderas técnicas nunca determinan el rol del producto.
        return self._crear_usuario(email, password, extra_fields)
