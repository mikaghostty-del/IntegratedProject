"""Persistencia de la constancia vinculada a un compromiso aprobado."""

from django.utils import timezone

from cuentas.models import Usuario
from .models import Actividad, Evidencia
from .solicitudes import Solicitud


def persistir_cierre_aprobado(solicitud: Solicitud, usuario: Usuario) -> Actividad:
    """Materializa el cierre con fecha de aprobación, sin consumir otro cupo.

    El llamador debe autorizar la revisión, reclamar su versión y mantener
    abierta la misma transacción hasta registrar el movimiento final.
    """
    solicitud.full_clean()
    # Conserva los vínculos, el nombre histórico y el territorio del ingreso.
    actividad = Actividad.objects.create(
        funcionario=solicitud.funcionario,
        item=solicitud.item,
        fecha=timezone.localdate(),
        descripcion=solicitud.descripcion,
        contacto=solicitud.contacto,
        telefono=solicitud.telefono,
        tipo_declarado=solicitud.tipo_declarado,
        beneficiario_declarado=solicitud.beneficiario_declarado,
        organizacion=solicitud.organizacion,
        contacto_persona=solicitud.contacto_persona,
        organizacion_nombre=solicitud.organizacion_nombre,
        territorio=solicitud.territorio,
    )
    # Reutiliza la ruta protegida sin volver a escribir el archivo.
    evidencia = Evidencia.objects.create(actividad=actividad, archivo=solicitud.foto.name)
    evidencia.aprobar(usuario)
    solicitud.actividad = actividad
    solicitud.estado = Solicitud.Estado.REALIZADO
    solicitud.save(update_fields=["actividad", "estado"])
    return actividad
