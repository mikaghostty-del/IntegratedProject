"""Capacidades fijas; las reglas de dominio siguen determinando el alcance."""
from django.contrib.auth.models import Group
from django.contrib.contenttypes.models import ContentType
from django.contrib.auth.models import Permission

CAPACIDADES = {
    "usuarios": "Administrar usuarios globales",
    "delegados": "Administrar delegados",
    "funcionarios": "Administrar funcionarios de la delegación",
    "delegaciones": "Gestionar delegaciones",
    "cargos": "Gestionar cargos",
    "alertas": "Gestionar reglas de alertas",
    "comunitarias": "Consultar y gestionar organizaciones comunitarias según alcance",
    "indicadores": "Gestionar ítems y metas según alcance",
    "periodos": "Gestionar períodos",
    "actividades": "Gestionar actividades y solicitudes según alcance",
    "tableros": "Consultar tableros según alcance",
    "felicitaciones_lectura": "Consultar felicitaciones y reclamos según alcance",
    "felicitaciones_creacion": "Registrar felicitaciones y reclamos de la delegación",
}
PERFILES = {
    "Administrador": ("usuarios", "delegaciones", "cargos", "alertas", "comunitarias", "indicadores", "periodos", "tableros"),
    "Coordinador": ("delegados", "delegaciones", "comunitarias", "tableros"),
    "Delegado": ("funcionarios", "comunitarias", "indicadores", "actividades", "tableros"),
    "Funcionario": ("comunitarias", "actividades", "tableros"),
}
for _rol in PERFILES:
    PERFILES[_rol] += ("felicitaciones_lectura",)
PERFILES["Delegado"] += ("felicitaciones_creacion",)


def nombre_grupo(rol):
    return f"Perfil: {rol}"


def sincronizar_perfil(usuario, rol, using):
    nombres = [nombre_grupo(r) for r in PERFILES]
    grupo = Group.objects.db_manager(using).get(name=nombre_grupo(rol))
    usuario.groups.remove(*Group.objects.using(using).filter(name__in=nombres).exclude(pk=grupo.pk))
    usuario.groups.add(grupo)


def tiene_capacidad(usuario, capacidad):
    if not usuario.is_authenticated or not usuario.is_active or capacidad not in PERFILES.get(usuario.rol, ()):
        return False
    return Group.objects.using(usuario._state.db).filter(
        name=nombre_grupo(usuario.rol), user__pk=usuario.pk,
        permissions__content_type__app_label="cuentas", permissions__content_type__model="usuario",
        permissions__codename=f"perfil_{capacidad}",
    ).exists()


def provisionar(sender, using, **kwargs):
    """Recrear catálogos tras flush; no asignar membresías ni reparar permisos quitados."""
    tipo, _ = ContentType.objects.db_manager(using).get_or_create(app_label="cuentas", model="usuario")
    for clave, descripcion in CAPACIDADES.items():
        Permission.objects.db_manager(using).get_or_create(content_type=tipo, codename=f"perfil_{clave}", defaults={"name": descripcion})
    for rol, capacidades in PERFILES.items():
        grupo, creado = Group.objects.db_manager(using).get_or_create(name=nombre_grupo(rol))
        if creado:
            grupo.permissions.add(*Permission.objects.using(using).filter(content_type=tipo, codename__in=[f"perfil_{c}" for c in capacidades]))
