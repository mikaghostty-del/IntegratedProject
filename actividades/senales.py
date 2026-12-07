"""Señales que alimentan el historial de cambios sin tocar los flujos existentes."""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from .historial import CambioActividad
from .models import Actividad, Evidencia, Validacion

Accion = CambioActividad.Accion

# Campo del modelo -> nombre que se muestra
CAMPOS_SEGUIDOS = {
    "descripcion": "Descripción", "accion": "Acción tomada", "contacto": "Contacto", "telefono": "Teléfono",
    "tipo_declarado": "Tipo declarado", "beneficiario_declarado": "Beneficiario declarado",
    "fecha": "Fecha", "item_id": "Ítem", "ingresa_agenda": "Ingresa a la agenda", "funcionario_id": "Funcionario",
}


def registrar(actividad, accion, usuario=None, detalle=None):
    return CambioActividad.objects.create(
        actividad=actividad, usuario=usuario, accion=accion, detalle=detalle or {})


def _legible(campo, valor):
    """Valor apto para JSON y para leer: nombres en vez de identificadores."""
    if valor is None:
        return None
    if campo == "item_id":
        from indicadores.models import Item
        return Item.objects.filter(pk=valor).values_list("nombre", flat=True).first() or str(valor)
    if campo == "funcionario_id":
        from cuentas.models import Usuario
        persona = Usuario.objects.filter(pk=valor).first()
        return persona.get_full_name() if persona else str(valor)
    if campo == "fecha":
        return valor.isoformat()
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    return str(valor)


@receiver(pre_save, sender=Actividad)
def guardar_valores_previos(sender, instance, update_fields=None, **kwargs):
    instance._valores_previos = None
    if instance._state.adding or instance.pk is None:
        return
    if update_fields is not None and set(update_fields) <= {"codigo"}:
        return  # el segundo guardado de la creación solo fija el código
    instance._valores_previos = (
        Actividad.objects.filter(pk=instance.pk).values(*CAMPOS_SEGUIDOS).first())


@receiver(post_save, sender=Actividad)
def registrar_actividad(sender, instance, created, update_fields=None, **kwargs):
    if created:
        if instance.asignada_por_id:
            registrar(instance, Accion.ASIGNADA, instance.asignada_por, {
                "funcionario": instance.funcionario.get_full_name(), "item": str(instance.item),
                "fecha": instance.fecha.isoformat()})
        else:
            registrar(instance, Accion.REGISTRADA, instance.funcionario, {
                "item": str(instance.item), "fecha": instance.fecha.isoformat()})
        return
    previos = getattr(instance, "_valores_previos", None)
    instance._valores_previos = None
    if not previos:
        return
    cambios = {}
    for campo, etiqueta in CAMPOS_SEGUIDOS.items():
        antes, despues = previos[campo], getattr(instance, campo)
        if antes != despues:
            cambios[etiqueta] = {"antes": _legible(campo, antes), "despues": _legible(campo, despues)}
    if cambios:
        # Quién modifica no viaja en el modelo: quien lo sepa puede fijar `_actor_cambio` antes de guardar.
        registrar(instance, Accion.MODIFICADA, getattr(instance, "_actor_cambio", None), {"campos": cambios})


@receiver(post_save, sender=Evidencia)
def registrar_evidencia(sender, instance, created, update_fields=None, **kwargs):
    actividad = instance.actividad
    if created:
        registrar(actividad, Accion.EVIDENCIA_ENTREGADA, actividad.funcionario, {
            "entrega_posterior": bool(actividad.asignada_por_id)})
    elif update_fields is not None and "archivo" in update_fields:
        registrar(actividad, Accion.EVIDENCIA_CORREGIDA, actividad.funcionario)


@receiver(post_save, sender=Validacion)
def registrar_validacion(sender, instance, created, **kwargs):
    if not created:
        return
    accion = Accion.APROBADA if instance.resultado == "aprobada" else Accion.RECHAZADA
    registrar(instance.evidencia.actividad, accion, instance.verificador, {"observacion": instance.observacion})
