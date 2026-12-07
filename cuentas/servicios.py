"""Mutaciones autorizadas y serializadas del CRUD, sin altas de privilegios técnicos."""

from contextlib import contextmanager

from django.contrib.admin.models import LogEntry
from django.contrib.auth.password_validation import validate_password
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.db.models import F, Q
from django.utils.crypto import constant_time_compare

from .contratos import CAMPOS_USUARIO, estado_usuario
from .models import Usuario
from .permisos import exigir_administrador
from .validadores import Rol


class ConflictoUsuario(Exception):
    """La lectura original ya no coincide con el estado que se intenta modificar."""


@contextmanager
def _identidad_serializada(actor):
    if not actor.is_authenticated or not actor.pk:
        raise PermissionDenied("La cuenta no está autorizada.")
    with transaction.atomic():
        if connection.vendor == "sqlite":
            # SQLite serializa escritores. Esta escritura neutra precede TODA lectura
            # del guarda; un bloqueo aborta la operación, sin contar y escribir después.
            Usuario.objects.filter(pk=actor.pk).update(rol=F("rol"))
        elif connection.features.has_select_for_update:
            # Orden común de adquisición para las mutaciones que usan este servicio.
            list(Usuario.objects.select_for_update().order_by("pk").values_list("pk", flat=True))
        else:
            raise ConflictoUsuario("La base no admite la protección administrativa requerida.")
        vigente = Usuario.objects.filter(pk=actor.pk).first()
        if vigente is None:
            raise PermissionDenied("La cuenta no está autorizada.")
        yield vigente


@contextmanager
def administracion_serializada(actor):
    with _identidad_serializada(actor) as vigente:
        exigir_administrador(vigente)
        yield vigente


def validar_datos(datos):
    if set(datos) - (set(CAMPOS_USUARIO) | {"contrasena1", "contrasena2"}):
        raise ValidationError("Se enviaron campos no permitidos.")
    if not set(CAMPOS_USUARIO).issubset(datos):
        raise ValidationError("Complete todos los datos de la cuenta.")
    if type(datos["is_active"]) is not bool:
        raise ValidationError("El estado activo debe ser un valor booleano.")
    if datos.get("contrasena1", "") != datos.get("contrasena2", ""):
        raise ValidationError("Las contraseñas deben coincidir.")


def cambiar_contrasena_propia(actor, hash_sesion, actual, nueva, *, cambio_obligatorio=False):
    """Recheck the persisted identity under a writer lock and save the password.

    The forced first-login flow (``cambio_obligatorio``) refuses to reuse the
    temporary password and clears ``contrasena_temporal`` in the same atomic
    write; the regular change keeps saving only the password.
    """
    if not actor.is_authenticated or not actor.pk:
        raise PermissionDenied("La cuenta no está autorizada.")
    with transaction.atomic():
        if connection.vendor == "sqlite":
            # Acquire SQLite's writer lock before reading any authorization state.
            Usuario.objects.filter(pk=actor.pk).update(password=F("password"))
            consulta = Usuario.objects
        elif connection.features.has_select_for_update:
            consulta = Usuario.objects.select_for_update()
        else:
            raise ConflictoUsuario("La base no admite la protección requerida.")
        vigente = consulta.filter(pk=actor.pk).first()
        if vigente is None or not vigente.is_active:
            raise PermissionDenied("La cuenta no está autorizada.")
        if not hash_sesion or not constant_time_compare(hash_sesion, vigente.get_session_auth_hash()):
            raise ConflictoUsuario("La cuenta cambió. Recargue antes de reintentar.")
        if not vigente.check_password(actual):
            raise ValidationError("La contraseña actual no es correcta.")
        if cambio_obligatorio and nueva == actual:
            raise ValidationError("La nueva contraseña debe ser distinta de la temporal.")
        validate_password(nueva, vigente)
        vigente.set_password(nueva)
        campos = ["password"]
        if cambio_obligatorio:
            vigente.contrasena_temporal = False
            campos.append("contrasena_temporal")
        vigente.save(update_fields=campos)
        return vigente


def proteger_disponibilidad(actor, objetivo, *, activo=False, rol=None, eliminar=False):
    if actor.pk == objetivo.pk and (eliminar or not activo):
        raise ValidationError("No puede desactivar ni eliminar su propia cuenta de Administrador.")
    reduccion = eliminar or not activo or rol != Rol.ADMINISTRADOR
    if objetivo.is_active and objetivo.rol == Rol.ADMINISTRADOR and reduccion:
        if not Usuario.objects.filter(is_active=True, rol=Rol.ADMINISTRADOR).exclude(pk=objetivo.pk).exists():
            raise ValidationError("Debe conservar al menos un Administrador activo.")


def crear_usuario(actor, datos):
    with administracion_serializada(actor):
        validar_datos(datos)
        clave = datos.get("contrasena1")
        if not clave:
            raise ValidationError("La contraseña es obligatoria.")
        es_temporal = (datos.get("rol") != Rol.ADMINISTRADOR)
        return Usuario.objects.create_user(
            password=clave, contrasena_temporal=es_temporal,
            **{campo: datos[campo] for campo in CAMPOS_USUARIO},
        )


def editar_usuario(actor, usuario_id, datos, estado_original):
    with administracion_serializada(actor) as vigente:
        validar_datos(datos)
        usuario = Usuario.objects.get(pk=usuario_id)
        if estado_usuario(usuario) != estado_original:
            raise ConflictoUsuario("La cuenta cambió. Recargue antes de reintentar.")
        proteger_disponibilidad(vigente, usuario, activo=datos["is_active"], rol=datos["rol"])
        for campo in CAMPOS_USUARIO:
            setattr(usuario, campo, datos[campo])
        usuario.normalizar_identidad()
        campos = list(CAMPOS_USUARIO)
        clave = datos.get("contrasena1")
        if clave:
            validate_password(clave, usuario)
            usuario.set_password(clave)
            campos.append("password")
            if datos.get("rol") != Rol.ADMINISTRADOR:
                usuario.contrasena_temporal = True
                campos.append("contrasena_temporal")
        usuario.save(update_fields=campos)
        return usuario


def eliminar_usuario(actor, usuario_id):
    with administracion_serializada(actor) as vigente:
        usuario = Usuario.objects.get(pk=usuario_id)
        proteger_disponibilidad(vigente, usuario, eliminar=True)
        tipo = ContentType.objects.get_for_model(Usuario)
        if LogEntry.objects.filter(
            Q(user_id=usuario.pk) | Q(content_type=tipo, object_id=str(usuario.pk))
        ).exists():
            raise ValidationError("La cuenta tiene referencias históricas. Desactívela en lugar de eliminarla.")
        usuario.delete()
