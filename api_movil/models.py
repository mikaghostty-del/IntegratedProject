"""Tokens de acceso de la app móvil.

El token en claro solo se entrega una vez al iniciar sesión; la base guarda su
SHA-256. Cada token conserva la ``version_sesion`` del usuario al emitirse: si
la cuenta se desactiva (o la versión cambia por otro motivo), el token deja de
valer igual que las sesiones web.
"""
import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone


def resumir(clave: str) -> str:
    return hashlib.sha256(clave.encode()).hexdigest()


class TokenMovil(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='tokens_movil')
    clave_hash = models.CharField(max_length=64, unique=True, editable=False)
    version_sesion = models.PositiveBigIntegerField(editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    expira_en = models.DateTimeField()
    ultimo_uso = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'token móvil'
        verbose_name_plural = 'tokens móviles'

    def __str__(self):
        return f'Token móvil de {self.usuario}'

    @classmethod
    def emitir(cls, usuario):
        """Crea un token y devuelve ``(token, clave_en_claro)``."""
        clave = secrets.token_urlsafe(32)
        horas = getattr(settings, 'MOVIL_TOKEN_HORAS', 12)
        token = cls.objects.create(
            usuario=usuario, clave_hash=resumir(clave),
            version_sesion=usuario.version_sesion,
            expira_en=timezone.now() + timedelta(hours=horas),
        )
        return token, clave

    @property
    def vigente(self):
        return self.expira_en > timezone.now()
