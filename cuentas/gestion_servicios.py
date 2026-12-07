"""Mutaciones acotadas con identidad y objetivo revalidados bajo bloqueo."""
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from .contratos import CAMPOS_USUARIO, estado_usuario
from .gestion_permisos import AMBITOS, exigir_ambito, objetivo_en_ambito
from .models import Usuario
from .servicios import ConflictoUsuario, _identidad_serializada


def guardar_usuario(actor, ambito, datos, pk=None, estado_original=None):
    with _identidad_serializada(actor) as vigente:
        exigir_ambito(vigente, ambito)
        usuario = objetivo_en_ambito(vigente, ambito, pk) if pk is not None else None
        if usuario and estado_usuario(usuario) != estado_original:
            raise ConflictoUsuario("La cuenta cambió. Recargue antes de reintentar.")
        campos = set(CAMPOS_USUARIO) - {"rol", "is_active"}
        if ambito == "funcionarios":
            campos.remove("delegacion")
        if set(datos) - (campos | {"contrasena1", "contrasena2"}):
            raise ValidationError("Se enviaron campos no permitidos.")
        if not campos.issubset(datos):
            raise ValidationError("Complete todos los datos de la cuenta.")
        clave = datos.get("contrasena1", "")
        if clave != datos.get("contrasena2", ""):
            raise ValidationError("Las contraseñas deben coincidir.")
        valores = {campo: datos[campo] for campo in campos}
        if ambito == "funcionarios":
            valores["delegacion"] = vigente.delegacion
        if usuario is None:
            if not clave:
                raise ValidationError("La contraseña es obligatoria.")
            return Usuario.objects.create_user(password=clave, rol=AMBITOS[ambito][1],
                                               is_active=True, contrasena_temporal=True, **valores)
        for campo, valor in valores.items():
            setattr(usuario, campo, valor)
        usuario.normalizar_identidad()
        campos_actualizar = list(valores)
        if clave:
            validate_password(clave, usuario)
            usuario.set_password(clave)
            usuario.contrasena_temporal = True
            campos_actualizar.extend(["password", "contrasena_temporal"])
        usuario.save(update_fields=campos_actualizar)
        return usuario


def cambiar_estado(actor, ambito, pk, activo):
    with _identidad_serializada(actor) as vigente:
        exigir_ambito(vigente, ambito)
        usuario = objetivo_en_ambito(vigente, ambito, pk)
        if type(activo) is not bool:
            raise ValidationError("El estado activo debe ser un valor booleano.")
        usuario.is_active = activo
        usuario.save(update_fields=["is_active"])
        return usuario
