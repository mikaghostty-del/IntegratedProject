"""Base de datos representativa para la revisión del usuario (solo lectura del código).

Crea un escenario completo en la base apuntada por DJANGO_DB_NAME:
- Dos delegaciones, tres cargos, ítems por cargo, período abierto.
- Usuarios de los cuatro roles con la clave común de pruebas.
- Actividad realizada con evidencia, compromiso futuro, felicitación y reclamo.
- Ausencia activa en un funcionario para probar el bloqueo de registro.

Uso (Windows/Git Bash):
  export DJANGO_DB_NAME="<ruta>/revision.sqlite3"
  python manage.py migrate --noinput
  python manage.py shell < preparar_base_revision.py
"""
from datetime import date, timedelta

from django.utils import timezone

from actividades.models import Actividad, Evidencia, Solicitud, Validacion
from actividades.tests.base import HOY, imagen_png, crear_usuario
from cuentas.models import Ausencia, Usuario
from cuentas.validadores import Rol
from indicadores.models import Item, Periodo
from organizacion.models import Delegacion, Cargo
from organizacion.felicitaciones_reclamos import crear as crear_felicitacion_reclamo
from organizacion.models import FelicitacionReclamo


def _usuario(correo, rol, delegacion=None, cargo=None):
    """Crear o recuperar el usuario demo para poder resembrar sin chocar."""
    existente = Usuario.objects.filter(email=correo).first()
    if existente is not None:
        return existente
    return crear_usuario(correo, rol, delegacion, cargo)


def preparar() -> dict:
    """Sembrar el escenario completo; reutiliza usuarios demo existentes."""
    periodo, _ = Periodo.objects.get_or_create(
        nombre="Trimestre de revisión",
        defaults={"fecha_inicio": HOY - timedelta(days=30),
                  "fecha_fin": HOY + timedelta(days=60), "abierto": True})
    delegacion, _ = Delegacion.objects.get_or_create(nombre="Delegación Centro (demo)")
    otra, _ = Delegacion.objects.get_or_create(nombre="Delegación Norte (demo)")
    cargo_fiscal, _ = Cargo.objects.get_or_create(nombre="Fiscalía Municipal")
    cargo_social, _ = Cargo.objects.get_or_create(nombre="Desarrollo Social")
    item_terreno, _ = Item.objects.get_or_create(
        nombre="Visitas a terreno", cargo=cargo_fiscal, delegacion=delegacion)
    item_informes, _ = Item.objects.get_or_create(
        nombre="Informes trimestrales", cargo=cargo_fiscal, delegacion=delegacion)
    item_apoyo, _ = Item.objects.get_or_create(
        nombre="Apoyo comunal", cargo=cargo_social, delegacion=delegacion)

    funcionario = _usuario("funcionario@example.com", Rol.FUNCIONARIO, delegacion, cargo_fiscal)
    companero = _usuario("companero@example.com", Rol.FUNCIONARIO, delegacion, cargo_social)
    delegado = _usuario("delegado@example.com", Rol.DELEGADO, delegacion)
    coordinador = _usuario("coordinador@example.com", Rol.COORDINADOR)
    administrador = _usuario("admin@example.com", Rol.ADMINISTRADOR)

    actividad = Actividad.objects.filter(codigo="ACT-DEMO-1").first()
    if actividad is None:
        actividad = Actividad.objects.create(
            funcionario=funcionario, item=item_terreno, fecha=HOY,
            descripcion="Visita a junta de vecinos El Llano",
            accion="Levantamiento de requerimientos de seguridad",
            contacto="Rosa Pérez", telefono="51234567",
            ingresa_agenda=True, codigo="ACT-DEMO-1")
        Evidencia.objects.create(actividad=actividad, archivo=imagen_png())
    ev_demo = Evidencia.objects.filter(actividad=actividad).first()
    if ev_demo is not None:
        Validacion.objects.get_or_create(
            evidencia=ev_demo, verificador_id=delegado.pk, defaults={
                "resultado": "aprobada", "observacion": "Validación demo"})
    if not Solicitud.objects.filter(descripcion="Compromiso feria de la comunidad").exists():
        Solicitud.objects.create(
            funcionario=companero, item=item_apoyo, creador=funcionario,
            descripcion="Compromiso feria de la comunidad", contacto="Rosa Pérez",
            telefono="51234567", fecha_limite=HOY + timedelta(days=10),
            origen="Compromiso del alcalde", estado="ingresado",
            junta_vecinos="Junta El Llano", territorio="Sector norte")
    Ausencia.objects.get_or_create(
        funcionario=companero, motivo="vacaciones", fecha_inicio=HOY,
        observaciones="Vacaciones demo, retorna en 3 días",
        registrado_por=coordinador)
    crear_felicitacion_reclamo(delegado, {
        "tipo": FelicitacionReclamo.Tipo.FELICITACION, "fecha": HOY,
        "asunto": "Gestión destacada", "descripcion": "Gestión destacada en la feria",
        "procedencia": "Junta de vecinos El Llano", "funcionario": funcionario.pk},
        respaldo=imagen_png())
    crear_felicitacion_reclamo(delegado, {
        "tipo": FelicitacionReclamo.Tipo.RECLAMO, "fecha": HOY,
        "asunto": "Demora en respuesta", "descripcion": "Demora en respuesta a la comunidad",
        "procedencia": "Feria de la comunidad", "funcionario": companero.pk})
    return {
        "usuarios": [funcionario.email, companero.email, delegado.email,
                     coordinador.email, administrador.email],
        "actividad": actividad.codigo,
        "periodo": periodo.nombre,
    }


if __name__ == "__main__" or True:
    print(preparar())
