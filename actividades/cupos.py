"""Admisión transaccional; el contador no depende del listado del Tubo."""
from contextlib import contextmanager
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import OperationalError, models, transaction
from django.db.models import F
from django.utils import timezone


class CupoDiario(models.Model):
    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    dia = models.DateField()
    usados = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["funcionario", "dia"], name="cupo_funcionario_dia"),
            models.CheckConstraint(condition=models.Q(usados__lte=7), name="cupo_maximo_siete"),
        ]


LIMITE = "El funcionario alcanzó el límite de 7 registros por día de carga."
CONFLICTO = "El cupo está siendo utilizado. Recargue antes de reintentar."


def resumen_cupo_diario(funcionario_id):
    """Consultar cupo sin inicializar ni modificar el contador de admisión."""
    from .models import Actividad
    from .solicitudes import Solicitud

    limite = 7
    zona = ZoneInfo("America/Santiago")
    dia = timezone.localtime(timezone.now(), zona).date()
    usados = CupoDiario.objects.filter(funcionario_id=funcionario_id, dia=dia).values_list(
        "usados", flat=True
    ).first()
    if usados is None:
        # Misma base que la admisión al inicializar un día con cargas previas.
        periodo = {
            "funcionario_id": funcionario_id,
            "creada_en__gte": datetime.combine(dia, time.min, zona),
            "creada_en__lt": datetime.combine(dia + timedelta(days=1), time.min, zona),
        }
        usados = Actividad.objects.filter(**periodo, solicitud_origen__isnull=True).exclude(
            origen=Actividad.Origen.BENEFICIO
        ).count() + Solicitud.objects.filter(**periodo).count()
    return {"limite": limite, "restantes": max(0, limite - usados)}


@contextmanager
def admitir(funcionario_id):
    """Reclamar y crear en la misma transacción, antes de almacenar archivos.

    Una colisión SQLite se rechaza sin reintentos. El INSERT único serializa
    la inicialización; el UPDATE condicional es la única admisión efectiva.
    """
    from .models import Actividad
    from .solicitudes import Solicitud

    zona = ZoneInfo("America/Santiago")
    dia = timezone.localtime(timezone.now(), zona).date()
    inicio = datetime.combine(dia, time.min, zona)
    fin = datetime.combine(dia + timedelta(days=1), time.min, zona)
    try:
        with transaction.atomic():
            cupo, nuevo = CupoDiario.objects.get_or_create(funcionario_id=funcionario_id, dia=dia)
            if nuevo:
                originales = Actividad.objects.filter(
                    funcionario_id=funcionario_id, creada_en__gte=inicio, creada_en__lt=fin,
                    solicitud_origen__isnull=True).exclude(
                    origen=Actividad.Origen.BENEFICIO).count()
                originales += Solicitud.objects.filter(
                    funcionario_id=funcionario_id, creada_en__gte=inicio, creada_en__lt=fin).count()
                if originales >= 7:
                    raise ValidationError(LIMITE)
                CupoDiario.objects.filter(pk=cupo.pk).update(usados=originales)
            if not CupoDiario.objects.filter(pk=cupo.pk, usados__lt=7).update(usados=F("usados") + 1):
                raise ValidationError(LIMITE)
            yield
    except OperationalError as error:
        if "locked" not in str(error).lower() and "busy" not in str(error).lower():
            raise
        raise ValidationError(CONFLICTO) from error
