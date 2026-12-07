"""Historial de cambios de las actividades (RF-036): quién hizo qué y cuándo.

Es un registro que solo se agrega: no se edita ni se borra. Lo alimentan las señales de
`senales.py` cuando se guarda una Actividad, una Evidencia o una Validación, de modo que
los flujos existentes (registrar, asignar, entregar, corregir, validar) no cambian.
No guarda fotos ni nombres de archivo; solo qué ocurrió, quién y, cuando corresponde, el motivo.
"""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class CambioActividad(models.Model):
    class Accion(models.TextChoices):
        REGISTRADA = "registrada", "Actividad registrada"
        ASIGNADA = "asignada", "Actividad asignada"
        MODIFICADA = "modificada", "Datos modificados"
        EVIDENCIA_ENTREGADA = "evidencia_entregada", "Evidencia entregada"
        EVIDENCIA_CORREGIDA = "evidencia_corregida", "Evidencia corregida"
        APROBADA = "aprobada", "Evidencia aprobada"
        RECHAZADA = "rechazada", "Evidencia rechazada"
        PUNTAJE = "puntaje", "Decisión de puntaje"
        SOLICITUD_CORRECCION = "solicitud_correccion", "Corrección solicitada"

    actividad = models.ForeignKey(
        "actividades.Actividad", on_delete=models.PROTECT, related_name="cambios")
    # Quien hizo el cambio; vacío cuando no se puede saber (por ejemplo, una corrección desde el admin).
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name="cambios_en_actividades")
    accion = models.CharField(max_length=24, choices=Accion.choices)
    detalle = models.JSONField(default=dict, blank=True)
    registrado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "cambio de actividad"
        verbose_name_plural = "cambios de actividades"
        ordering = ["-registrado_en", "-pk"]
        indexes = [models.Index(fields=["actividad", "registrado_en"], name="act_cambio_act_fecha_idx")]

    def __str__(self):
        return f"{self.get_accion_display()} · {self.actividad_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Los cambios registrados no se pueden editar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los cambios registrados no se pueden eliminar.")

    # ---- lectura para las pantallas
    @property
    def resumen(self):
        d = self.detalle or {}
        if self.accion == self.Accion.ASIGNADA:
            return f"Asignó la actividad a {d.get('funcionario', 'un funcionario')}"
        if self.accion == self.Accion.REGISTRADA:
            return "Registró la actividad"
        if self.accion == self.Accion.MODIFICADA:
            campos = ", ".join((d.get("campos") or {}).keys()) or "sin detalle"
            return f"Modificó: {campos}"
        if self.accion == self.Accion.EVIDENCIA_ENTREGADA:
            return "Entregó la evidencia"
        if self.accion == self.Accion.EVIDENCIA_CORREGIDA:
            return "Reenvió la corrección para revisión" if d.get('version_id') else "Corrigió la evidencia con una nueva foto"
        if self.accion == self.Accion.APROBADA:
            return "Aprobó la evidencia"
        if self.accion == self.Accion.SOLICITUD_CORRECCION:
            return f"Solicitó corrección: {d.get('motivo', '')}"
        if self.accion == self.Accion.PUNTAJE:
            texto = f"Decidió puntaje: {'sí' if d.get('puntuar') else 'no'}"
            # Las decisiones anteriores registraban los criterios revisados:
            # se muestran solo cuando el detalle histórico los trae.
            if d.get('tipo') or d.get('beneficiario'):
                texto += f" · {d.get('tipo')} · {d.get('beneficiario')}"
            return texto
        motivo = d.get("observacion")
        return f"Rechazó la evidencia: {motivo}" if motivo else "Rechazó la evidencia"

    @property
    def campos_modificados(self):
        """Lista de (campo, antes, después) cuando la acción fue «modificada»."""
        return [(c, v.get("antes"), v.get("despues")) for c, v in (self.detalle or {}).get("campos", {}).items()]
