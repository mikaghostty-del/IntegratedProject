from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, router, transaction
from django.db.models.functions import Lower
from django.utils.crypto import salted_hmac

from organizacion.validadores import validar_catalogos_activos

from .gestores import GestorUsuario
from .validadores import Rol, normalizar_correo, normalizar_nombre, validar_asignaciones


class Usuario(AbstractUser):
    """Identidad por correo; el rol no sustituye la autorización por operación."""

    username = None
    email = models.EmailField("correo", max_length=254, unique=True)
    first_name = models.CharField("nombres", max_length=150)
    last_name = models.CharField("apellidos", max_length=150)
    rol = models.CharField("rol", max_length=13, choices=Rol.choices)
    version_sesion = models.PositiveBigIntegerField(default=0, editable=False)
    contrasena_temporal = models.BooleanField("contraseña temporal", default=False)
    delegacion = models.ForeignKey(
        "organizacion.Delegacion", on_delete=models.PROTECT,
        null=True, blank=True, related_name="usuarios",
    )
    cargo = models.ForeignKey(
        "organizacion.Cargo", on_delete=models.PROTECT,
        null=True, blank=True, related_name="usuarios",
    )

    objects = GestorUsuario()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name", "rol"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [
            models.UniqueConstraint(
                Lower("email"), name="usuario_correo_minusculas_unico",
                violation_error_message="Ya existe una cuenta con ese correo.",
            ),
            models.CheckConstraint(
                condition=models.Q(rol__in=Rol.values), name="usuario_rol_valido",
                violation_error_message="El rol debe pertenecer al contrato de identidad.",
            ),
            models.CheckConstraint(
                condition=(
                    ~models.Q(rol__in=[Rol.DELEGADO, Rol.FUNCIONARIO])
                    | models.Q(delegacion__isnull=False)
                ),
                name="usuario_delegacion_segun_rol",
                violation_error_message="Este rol requiere una delegación.",
            ),
            models.CheckConstraint(
                condition=~models.Q(rol=Rol.FUNCIONARIO) | models.Q(cargo__isnull=False),
                name="usuario_cargo_segun_rol",
                violation_error_message="El rol Funcionario requiere un cargo.",
            ),
        ]

    def normalizar_identidad(self):
        self.email = normalizar_correo(self.email)
        self.first_name = normalizar_nombre(self.first_name, "first_name")
        self.last_name = normalizar_nombre(self.last_name, "last_name")

    def clean_fields(self, exclude=None):
        # La canonicalización debe preceder a EmailField y a las comprobaciones únicas.
        self.normalizar_identidad()
        super().clean_fields(exclude=exclude)

    def clean(self):
        self.normalizar_identidad()
        super().clean()
        validar_asignaciones(self.rol, self.delegacion_id, self.cargo_id)
        validar_catalogos_activos(self)

    def _get_session_auth_hash(self, secret=None):
        return salted_hmac(
            "cuentas.Usuario.get_session_auth_hash",
            f"{self.password}:{self.version_sesion}",
            secret=secret, algorithm="sha256",
        ).hexdigest()

    @classmethod
    def from_db(cls, db, field_names, values, *, fetch_mode=None):
        instancia = super().from_db(db, field_names, values, fetch_mode=fetch_mode)
        if "is_active" in field_names:
            instancia._estado_activo_cargado = instancia.is_active
        return instancia

    def refresh_from_db(self, using=None, fields=None, from_queryset=None):
        super().refresh_from_db(using=using, fields=fields, from_queryset=from_queryset)
        if "is_active" in self.__dict__:
            self._estado_activo_cargado = self.is_active

    def save(self, *, force_insert=False, force_update=False, using=None, update_fields=None):
        using = using or router.db_for_write(type(self), instance=self)
        if update_fields is not None:
            update_fields = frozenset(update_fields)
            if not update_fields:
                return
        if self._state.adding:
            self.version_sesion = 0
            self.full_clean()
            from .grupos import sincronizar_perfil
            with transaction.atomic(using=using):
                resultado = super().save(
                    force_insert=force_insert, force_update=force_update,
                    using=using, update_fields=update_fields,
                )
                sincronizar_perfil(self, self.rol, using)
            self._estado_activo_cargado = self.is_active
            return resultado

        # Una lectura no es un bloqueo de fila en SQLite. La escritura CAS comprueba
        # versión y estado; un conflicto se rechaza, sin reintentos ni sobrescritura.
        with transaction.atomic(using=using):
            persistido = type(self)._base_manager.using(using).get(pk=self.pk)
            candidato = type(self)._base_manager.using(using).get(pk=self.pk)
            campos = update_fields
            if campos is None:
                campos = frozenset(
                    campo.name for campo in self._meta.concrete_fields
                    if not campo.primary_key and campo.attname not in self.get_deferred_fields()
                )
            for campo in self._meta.concrete_fields:
                if campo.name == "version_sesion":
                    continue
                if campo.name in campos or campo.attname in campos:
                    setattr(candidato, campo.attname, getattr(self, campo.attname))
            observado = getattr(self, "_estado_activo_cargado", persistido.is_active)
            if ("is_active" in campos and observado != persistido.is_active
                    and candidato.is_active == observado):
                raise ValidationError("El estado activo cambió; recargue la cuenta antes de guardarla.")
            candidato.full_clean()
            version = persistido.version_sesion + int(candidato.is_active != persistido.is_active)
            filas = type(self).objects.using(using).filter(
                pk=self.pk, version_sesion=persistido.version_sesion,
                is_active=persistido.is_active,
            )._actualizar_estado(activo=candidato.is_active, version=version)
            if filas != 1:
                raise ValidationError("La cuenta cambió durante el guardado; recargue antes de reintentar.")
            for campo in self._meta.concrete_fields:
                if campo.name in campos or campo.attname in campos:
                    setattr(self, campo.attname, getattr(candidato, campo.attname))
            if candidato.rol != persistido.rol:
                from .grupos import sincronizar_perfil
                sincronizar_perfil(self, candidato.rol, using)
            restantes = campos - {"is_active", "version_sesion"}
            if restantes:
                super().save(
                    force_insert=force_insert, force_update=force_update,
                    using=using, update_fields=restantes,
                )
        self.version_sesion = version
        self._estado_activo_cargado = candidato.is_active

    def __str__(self):
        return self.email


class Ausencia(models.Model):
    """Registro de ausencias (vacaciones, licencias médicas, días administrativos, días libres, otro) de funcionarios."""

    class Motivo(models.TextChoices):
        VACACIONES = 'vacaciones', 'Vacaciones'
        LICENCIA_MEDICA = 'licencia_medica', 'Licencia médica'
        DIA_ADMINISTRATIVO = 'dia_administrativo', 'Día administrativo'
        DIA_LIBRE = 'dia_libre', 'Día libre'
        OTRO = 'otro', 'Otro...'

    funcionario = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='ausencias',
        verbose_name='funcionario',
    )
    motivo = models.CharField('motivo', max_length=25, choices=Motivo.choices)
    fecha_inicio = models.DateField('fecha de inicio')
    dias = models.PositiveIntegerField('días ausente', default=1)
    observaciones = models.TextField('observaciones', blank=True, max_length=500)
    registrado_por = models.ForeignKey(
        Usuario, on_delete=models.PROTECT, related_name='ausencias_registradas',
        verbose_name='registrado por',
    )
    creado_en = models.DateTimeField('registrado en', auto_now_add=True)

    class Meta:
        verbose_name = 'ausencia'
        verbose_name_plural = 'ausencias'
        ordering = ('-fecha_inicio', '-creado_en')
        constraints = [
            models.CheckConstraint(
                condition=models.Q(motivo__in=['vacaciones', 'licencia_medica', 'dia_administrativo', 'dia_libre', 'otro']),
                name='ausencia_motivo_valido',
            ),
            models.CheckConstraint(
                condition=models.Q(dias__gte=1),
                name='ausencia_dias_minimo_uno',
            ),
        ]

    def __str__(self):
        nombre = self.funcionario.get_full_name() or self.funcionario.email
        return f"{nombre} - {self.get_motivo_display()} ({self.dias} d)"

    @property
    def fecha_fin(self):
        import datetime
        if self.fecha_inicio and self.dias:
            return self.fecha_inicio + datetime.timedelta(days=max(0, self.dias - 1))
        return self.fecha_inicio

    @property
    def fecha_reincorporacion(self):
        import datetime
        return self.fecha_fin + datetime.timedelta(days=1)

    @property
    def dias_restantes(self):
        import datetime
        hoy = datetime.date.today()
        if self.fecha_fin >= hoy:
            return (self.fecha_fin - hoy).days
        return 0

    def clean(self):
        super().clean()
        if self.funcionario_id:
            if self.funcionario.rol != Rol.FUNCIONARIO:
                raise ValidationError({'funcionario': 'Solo se pueden registrar ausencias para funcionarios.'})
        if self.dias is not None and self.dias < 1:
            raise ValidationError({'dias': 'El número de días debe ser al menos 1.'})
        if self.motivo == self.Motivo.OTRO and not (self.observaciones or '').strip():
            raise ValidationError({'observaciones': 'Debe ingresar una descripción u observaciones obligatoriamente cuando el motivo es "Otro...".'})
        if self.funcionario_id and self.fecha_inicio and self.dias:
            fin_actual = self.fecha_fin
            otras = Ausencia.objects.filter(funcionario_id=self.funcionario_id)
            if self.pk:
                otras = otras.exclude(pk=self.pk)
            for otra in otras:
                if self.fecha_inicio <= otra.fecha_fin and fin_actual >= otra.fecha_inicio:
                    raise ValidationError(
                        f"El funcionario ya tiene una ausencia registrada que se solapa en esas fechas: "
                        f"{otra.get_motivo_display()} ({otra.fecha_inicio.strftime('%d/%m/%Y')} al {otra.fecha_fin.strftime('%d/%m/%Y')})."
                    )


def ausencia_activa(funcionario, fecha=None):
    """Retorna la Ausencia activa para el funcionario en la fecha dada (por defecto hoy), o None."""
    import datetime
    if not funcionario or not getattr(funcionario, 'pk', None):
        return None
    if not fecha:
        fecha = datetime.date.today()
    for a in Ausencia.objects.filter(funcionario=funcionario, fecha_inicio__lte=fecha).order_by('-fecha_inicio'):
        if a.fecha_fin >= fecha:
            return a
    return None


