import hashlib
import os
import uuid
from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from PIL import Image

from cuentas.validadores import normalizar_nombre
from organizacion.validadores import normalizar_rut

EXTENSIONES_RESPALDO = ('.pdf', '.jpg', '.jpeg', '.png')
FIRMAS_RESPALDO = {
    '.pdf': b'%PDF-',
    '.jpg': b'\xff\xd8\xff',
    '.jpeg': b'\xff\xd8\xff',
    '.png': b'\x89PNG\r\n\x1a\n',
}
MAX_BYTES_RESPALDO = 5 * 1024 * 1024  # 5 MB, misma convención que las evidencias de actividades.


def validar_archivo_respaldo(archivo):
    """Respaldo formal privado: PDF, JPG o PNG hasta 5 MB, verificado por su contenido."""
    extension = os.path.splitext(getattr(archivo, 'name', '') or '')[1].lower()
    if extension not in EXTENSIONES_RESPALDO:
        raise ValidationError('Formato no permitido. Use PDF, JPG o PNG.')
    tamano = archivo.size or 0
    if tamano > MAX_BYTES_RESPALDO:
        raise ValidationError('El archivo supera los 5 MB.')
    if tamano <= 0:
        raise ValidationError('El archivo está vacío.')
    firma = FIRMAS_RESPALDO[extension]
    archivo.seek(0)
    cabecera = archivo.read(len(firma))
    archivo.seek(0)
    if cabecera != firma:
        raise ValidationError('El archivo no corresponde al formato declarado.')
    if extension != '.pdf':
        try:
            Image.open(archivo).verify()
        except Exception:
            raise ValidationError('La imagen no es válida.') from None
        finally:
            archivo.seek(0)


def _ruta_respaldo(instance, filename):
    """Ruta sin datos personales: carpeta, identificador y extensión validada."""
    return f"felicitaciones/{instance.pk or uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}"


class ReglaAlerta(models.Model):
    class Tipo(models.TextChoices):
        POR_VENCER = 'por_vencer', 'Por vencer'
        VENCIDA = 'vencida', 'Vencida'

    class Prioridad(models.TextChoices):
        ADVERTENCIA = 'advertencia', 'Advertencia'
        CRITICA = 'critica', 'Crítica'

    nombre = models.CharField(max_length=150)
    tipo = models.CharField(max_length=10, choices=Tipo.choices, unique=True)
    dias_anticipacion = models.PositiveIntegerField(default=0)
    prioridad = models.CharField(max_length=11, choices=Prioridad.choices)
    activa = models.BooleanField(default=True)
    actualizado_por = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                        on_delete=models.PROTECT, related_name='reglas_alerta_actualizadas')
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(tipo__in=['por_vencer', 'vencida']), name='regla_alerta_tipo_valido'),
            models.CheckConstraint(condition=models.Q(prioridad__in=['advertencia', 'critica']), name='regla_alerta_prioridad_valida'),
            models.CheckConstraint(condition=models.Q(dias_anticipacion__gte=0), name='regla_alerta_dias_no_negativos'),
            models.CheckConstraint(condition=~models.Q(tipo='vencida') | models.Q(dias_anticipacion=0), name='regla_alerta_vencida_dias_cero'),
        ]

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class CatalogoIdentidad(models.Model):
    """Nombre mínimo compartido, sin política de unicidad inventada."""

    nombre = models.CharField("nombre", max_length=150)

    class Meta:
        abstract = True

    def clean_fields(self, exclude=None):
        self.nombre = normalizar_nombre(self.nombre)
        super().clean_fields(exclude=exclude)

    def clean(self):
        self.nombre = normalizar_nombre(self.nombre)
        super().clean()

    def save(self, *, force_insert=False, force_update=False, using=None, update_fields=None):
        if update_fields is not None:
            update_fields = frozenset(update_fields)
            if not update_fields:
                return
        self.full_clean()
        return super().save(
            force_insert=force_insert, force_update=force_update,
            using=using, update_fields=update_fields,
        )

    def __str__(self):
        return self.nombre


class Delegacion(CatalogoIdentidad):
    activa = models.BooleanField(default=True)

    def desactivar(self):
        self.activa = False
        self.save(update_fields=['activa'])

    def activar(self):
        self.activa = True
        self.save(update_fields=['activa'])

    class Meta:
        verbose_name = "delegación"
        verbose_name_plural = "delegaciones"


class CategoriaOrganizacion(CatalogoIdentidad):
    clave_nombre = models.CharField(max_length=64, unique=True, editable=False)
    descripcion = models.TextField('descripción', blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'categoría de organización'
        verbose_name_plural = 'categorías de organización'
        ordering = ('nombre',)

    def clean_fields(self, exclude=None):
        self.nombre = normalizar_nombre(self.nombre)
        self.clave_nombre = hashlib.sha256(' '.join(self.nombre.split()).casefold().encode('utf-8')).hexdigest()
        super().clean_fields(exclude=exclude)

    def desactivar(self):
        self.activa = False
        self.save(update_fields=['activa'])

    def activar(self):
        self.activa = True
        self.save(update_fields=['activa'])


class OrganizacionComunitaria(models.Model):
    nombre = models.CharField('nombre', max_length=150)
    clave_nombre = models.CharField(max_length=64, unique=True, editable=False)
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='organizaciones_comunitarias')
    activa = models.BooleanField(default=True)
    categoria = models.ForeignKey(CategoriaOrganizacion, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name='organizaciones', verbose_name='categoría')
    domicilio_legal = models.CharField('domicilio legal', max_length=255, blank=True)
    socios_activos = models.PositiveIntegerField('socios activos', null=True, blank=True)
    socios_detalle = models.CharField(max_length=100, blank=True)
    fecha_constitucion = models.DateField('fecha constit.', null=True, blank=True)
    numero_registro_pj = models.CharField('Nº REG. P.J.', max_length=100, blank=True)
    fecha_inscripcion = models.DateField('fecha inscripc en reg.', null=True, blank=True)
    registro_directorio = models.CharField('REG. DIR. Nº', max_length=100, blank=True)

    class Meta:
        verbose_name = 'organización comunitaria'
        verbose_name_plural = 'organizaciones comunitarias'
        ordering = ('nombre', 'pk')

    def clean_fields(self, exclude=None):
        self.nombre = normalizar_nombre(self.nombre)
        self.clave_nombre = hashlib.sha256(' '.join(self.nombre.split()).casefold().encode('utf-8')).hexdigest()
        super().clean_fields(exclude=exclude)

    def save(self, *, force_insert=False, force_update=False, using=None, update_fields=None):
        if update_fields is not None:
            update_fields = set(update_fields)
            if not update_fields:
                return
            if 'nombre' in update_fields:
                update_fields.add('clave_nombre')
        self.full_clean()
        return super().save(force_insert=force_insert, force_update=force_update, using=using, update_fields=update_fields)

    def __str__(self):
        return self.nombre


class CargoDirectiva(models.TextChoices):
    """Cargos de la directiva compartidos por la tabla anterior y las asignaciones."""

    PRESIDENTE = 'presidente', 'Presidente'
    VICEPRESIDENTE = 'vicepresidente', 'Vicepresidente'
    SECRETARIO = 'secretario', 'Secretario'
    TESORERO = 'tesorero', 'Tesorero'
    DIRECTOR = 'director', 'Director'


class PersonaDirectiva(models.Model):
    """Persona de la directiva de una organización comunitaria (S5, S7).

    Tabla anterior conservada con sus datos por la migración
    ``0010_persona_asignaciondirectiva_registroauditoria``. Desde la entrega T2
    la interfaz ya no escribe aquí: las altas, ediciones y cierres se registran
    en ``Persona`` y ``AsignacionDirectiva`` para conservar el historial (S3).
    """

    Cargo = CargoDirectiva

    organizacion = models.ForeignKey(OrganizacionComunitaria, on_delete=models.CASCADE,
                                     related_name='directiva')
    cargo = models.CharField('cargo', max_length=20, choices=Cargo.choices)
    nombre = models.CharField('nombre', max_length=150)
    telefono = models.CharField('teléfono', max_length=30, blank=True)
    email = models.EmailField('email', blank=True)

    class Meta:
        verbose_name = 'persona de la directiva'
        verbose_name_plural = 'personas de la directiva'
        ordering = ('cargo', 'nombre')
        constraints = [models.UniqueConstraint(fields=['organizacion', 'cargo'],
                                               name='directiva_cargo_unico')]

    def clean(self):
        super().clean()
        if not (self.telefono or '').strip() and not (self.email or '').strip():
            raise ValidationError({'telefono': 'Indique al menos un contacto: teléfono o email.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.get_cargo_display()}: {self.nombre}'


def _valor_auditado(instancia, campo):
    """Valor comparable del campo; las claves foráneas se comparan por su pk."""
    valor = getattr(instancia, campo)
    return valor.pk if hasattr(valor, 'pk') else valor


def registrar_auditoria(instancia, *, actor=None, anteriores=None, accion=None, detalle=None):
    """Deja constancia de una creación o modificación sobre una instancia auditable (S9).

    Solo se guardan los nombres de los campos afectados: los valores personales
    (RUT, nombre, teléfono y correo) nunca se duplican en la auditoría.
    ``anteriores`` en ``None`` indica un alta; si trae los valores previos, registra
    una modificación con los campos que realmente cambiaron.
    """
    if detalle is None:
        detalle = {}
    if accion is None:
        accion = (RegistroAuditoria.Accion.CREACION if anteriores is None
                  else RegistroAuditoria.Accion.MODIFICACION)
    if 'campos' not in detalle:
        if anteriores is None:
            detalle['campos'] = [campo for campo in instancia.CAMPOS_AUDITADOS
                                 if _valor_auditado(instancia, campo) not in (None, '')]
        else:
            detalle['campos'] = [campo for campo in instancia.CAMPOS_AUDITADOS
                                 if (_valor_auditado(instancia, campo) or '')
                                 != (anteriores.get(campo) or '')]
    return RegistroAuditoria.objects.create(
        modelo=instancia._meta.model_name,
        objeto_id=instancia.pk,
        accion=accion,
        actor=actor,
        detalle=detalle,
    )


class ModeloAuditado(models.Model):
    """Base abstracta que deja constancia de cada alta y edición (S9)."""

    CAMPOS_AUDITADOS = ()

    class Meta:
        abstract = True

    def save(self, *args, actor=None, **kwargs):
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and not update_fields:
            return None
        anteriores = None
        if not self._state.adding:
            anteriores = (type(self)._base_manager.filter(pk=self.pk)
                          .values(*self.CAMPOS_AUDITADOS).first())
        self.full_clean()
        resultado = super().save(*args, **kwargs)
        registrar_auditoria(self, actor=actor, anteriores=anteriores)
        return resultado


class Persona(ModeloAuditado):
    """Persona del catálogo compartido entre organizaciones (S1, L6).

    El RUT se guarda normalizado y es obligatorio en las altas nuevas. Las
    personas preservadas de la directiva anterior conservan su registro sin un
    RUT inventado y pueden completarlo después. No se fusiona por nombre: dos
    personas con el mismo nombre siguen siendo registros distintos (L9).
    El RUT ausente se guarda como ``NULL``, nunca como cadena vacía: MySQL solo
    admite varios valores repetidos en un índice ``UNIQUE`` cuando son ``NULL``
    (S1, L2).
    """

    CAMPOS_AUDITADOS = ('rut', 'nombre', 'telefono', 'email')

    # ``unique=True`` con ``null=True`` crea un índice UNIQUE ordinario que MySQL
    # sí aplica y que admite varias filas sin RUT; la restricción condicional de
    # la migración 0010 no existe en esa base (L2, L3).
    rut = models.CharField('RUT', max_length=12, unique=True, null=True, blank=True)
    nombre = models.CharField('nombre', max_length=150)
    telefono = models.CharField('teléfono', max_length=30, blank=True)
    email = models.EmailField('email', blank=True)
    preservada = models.BooleanField('preservada de la directiva anterior', default=False,
                                     editable=False)

    class Meta:
        verbose_name = 'persona'
        verbose_name_plural = 'personas'
        ordering = ('nombre', 'pk')

    def clean_fields(self, exclude=None):
        self.nombre = normalizar_nombre(self.nombre)
        try:
            # Un RUT vacío queda en ``None``: el índice único no cuenta los NULL y
            # así varias personas preservadas sin RUT pueden convivir (S3, L2).
            self.rut = normalizar_rut(self.rut) or None
        except ValidationError as error:
            raise ValidationError({'rut': error.messages}) from None
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        if not self.rut:
            if not self.preservada:
                raise ValidationError({'rut': 'El RUT es obligatorio.'})
            anterior = (type(self)._base_manager.filter(pk=self.pk)
                        .values_list('rut', flat=True).first()) if self.pk else None
            if anterior:
                raise ValidationError({'rut': 'El RUT ya registrado no puede quedar vacío.'})
        elif type(self)._base_manager.filter(rut=self.rut).exclude(pk=self.pk).exists():
            raise ValidationError({'rut': 'Ya existe una persona con ese RUT.'})

    @classmethod
    def buscar_por_rut(cls, rut):
        """Devuelve la persona con ese RUT normalizado, o ``None`` si no existe.

        Permite reutilizar la misma persona en varias organizaciones sin
        fusionarla con otras que solo comparten el nombre (L6, L9). Un RUT vacío
        o ausente no identifica a nadie y devuelve ``None``.
        """
        normalizado = normalizar_rut(rut)
        if not normalizado:
            return None
        return cls.objects.filter(rut=normalizado).first()

    @property
    def rut_formateado(self):
        """RUT con puntos y guion para mostrar, sin cambiar el valor guardado (S1)."""
        if not self.rut:
            return ''
        cuerpo, _, digito = self.rut.partition('-')
        return f'{int(cuerpo):,}'.replace(',', '.') + f'-{digito}'

    def __str__(self):
        return self.nombre


class RegistroAuditoria(models.Model):
    """Constancia de cambios sobre datos personales, sin duplicar esos valores (S9).

    Si la cuenta responsable se elimina, ``actor`` queda vacío pero la
    constancia sobrevive: la baja de usuarios conserva su comportamiento y el
    registro histórico no se pierde.
    """

    class Accion(models.TextChoices):
        CREACION = 'creacion', 'Creación'
        MODIFICACION = 'modificacion', 'Modificación'
        PRESERVACION = 'preservacion', 'Preservación de migración'

    modelo = models.CharField('modelo', max_length=40)
    objeto_id = models.PositiveBigIntegerField('identificador del objeto')
    accion = models.CharField('acción', max_length=15, choices=Accion.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                              on_delete=models.SET_NULL, related_name='auditorias_organizacion',
                              verbose_name='responsable')
    detalle = models.JSONField(
        'detalle', default=dict, blank=True,
        help_text='Contexto del cambio: registra nombres de campos, nunca valores personales.')
    fecha = models.DateTimeField('fecha', auto_now_add=True)

    class Meta:
        verbose_name = 'registro de auditoría'
        verbose_name_plural = 'registros de auditoría'
        ordering = ('-fecha', '-pk')
        constraints = [
            models.CheckConstraint(condition=models.Q(accion__in=['creacion', 'modificacion',
                                                                 'preservacion']),
                                   name='auditoria_accion_valida'),
        ]

    def __str__(self):
        return f'{self.get_accion_display()}: {self.modelo} {self.objeto_id}'


class AsignacionDirectiva(ModeloAuditado):
    """Asignación de una persona a una organización, con o sin cargo (S2-S5, L4).

    ``cargo`` y ``tipo`` vacíos identifican a un contacto que no integra la
    directiva (S4). El historial no se sobrescribe: una reelección o un reemplazo
    es otra asignación y la anterior se cierra con su término efectivo (S3).
    Una fecha desconocida, incluida la de inicio, queda sin completar (S5); la
    interfaz no exige fechas ni calcula vencimientos legales automáticos.
    ``respaldo_fecha`` y ``respaldo_referencia`` acreditan la directiva; la carga
    de archivos queda para una etapa posterior (S7).
    """

    CAMPOS_AUDITADOS = ('persona', 'organizacion', 'cargo', 'tipo', 'fecha_inicio',
                        'fecha_termino_prevista', 'fecha_termino_efectiva',
                        'respaldo_fecha', 'respaldo_referencia')

    # Campos que quedan inmutables cuando la asignación ya tiene término efectivo.
    CAMPOS_CERRADOS = {
        'persona_id': 'persona',
        'organizacion_id': 'organizacion',
        'cargo': 'cargo',
        'tipo': 'tipo',
        'fecha_inicio': 'fecha_inicio',
        'fecha_termino_prevista': 'fecha_termino_prevista',
        'respaldo_fecha': 'respaldo_fecha',
        'respaldo_referencia': 'respaldo_referencia',
    }

    class Tipo(models.TextChoices):
        TITULAR = 'titular', 'Titular'
        SUPLENTE = 'suplente', 'Suplente'

    Cargo = CargoDirectiva

    persona = models.ForeignKey(Persona, on_delete=models.PROTECT, related_name='asignaciones',
                                verbose_name='persona')
    organizacion = models.ForeignKey(OrganizacionComunitaria, on_delete=models.PROTECT,
                                     related_name='asignaciones', verbose_name='organización')
    cargo = models.CharField('cargo', max_length=20, choices=CargoDirectiva.choices, blank=True)
    tipo = models.CharField('tipo', max_length=10, choices=Tipo.choices, blank=True)
    fecha_inicio = models.DateField('fecha de inicio', null=True, blank=True)
    fecha_termino_prevista = models.DateField('término previsto', null=True, blank=True)
    fecha_termino_efectiva = models.DateField('término efectivo', null=True, blank=True)
    respaldo_fecha = models.DateField('fecha del respaldo documental', null=True, blank=True)
    respaldo_referencia = models.CharField(
        'referencia del respaldo documental', max_length=200, blank=True,
        help_text='Acta, certificado o documento que acredita la directiva; '
                  'la carga de archivos queda para una etapa posterior.')
    preservada = models.BooleanField('preservada de la directiva anterior', default=False,
                                     editable=False)

    class Meta:
        verbose_name = 'asignación de directiva o contacto'
        verbose_name_plural = 'asignaciones de directiva o contacto'
        ordering = ('organizacion', 'cargo', 'fecha_inicio', 'pk')
        constraints = [
            models.CheckConstraint(condition=models.Q(tipo__in=['', 'titular', 'suplente']),
                                   name='asignacion_tipo_valido'),
            models.CheckConstraint(condition=models.Q(cargo__in=['', *CargoDirectiva.values]),
                                   name='asignacion_cargo_valido'),
            models.CheckConstraint(
                condition=(models.Q(cargo='') & models.Q(tipo=''))
                          | (~models.Q(cargo='') & ~models.Q(tipo='')),
                name='asignacion_cargo_tipo_juntos'),
            models.CheckConstraint(
                condition=models.Q(fecha_inicio__isnull=True)
                          | models.Q(fecha_termino_prevista__isnull=True)
                          | models.Q(fecha_termino_prevista__gte=models.F('fecha_inicio')),
                name='asignacion_termino_previsto_valido'),
            models.CheckConstraint(
                condition=models.Q(fecha_inicio__isnull=True)
                          | models.Q(fecha_termino_efectiva__isnull=True)
                          | models.Q(fecha_termino_efectiva__gte=models.F('fecha_inicio')),
                name='asignacion_termino_efectivo_valido'),
        ]

    @property
    def es_contacto(self):
        """True cuando la persona se registra como contacto y no integra la directiva (S4)."""
        return not self.cargo

    @property
    def fin_vigencia(self):
        """Término real de la asignación: el efectivo si existe; si no, el previsto (S5)."""
        return self.fecha_termino_efectiva or self.fecha_termino_prevista

    def intervalo(self):
        """Límites comparables de la asignación; una fecha desconocida queda abierta (S5)."""
        return (self.fecha_inicio or date.min, self.fin_vigencia or date.max)

    def titulares_superpuestos(self):
        """Titulares del mismo cargo de la organización cuyo período se superpone (L4)."""
        if not self.cargo or self.tipo != self.Tipo.TITULAR:
            return []
        inicio, fin = self.intervalo()
        candidatos = (type(self)._base_manager
                      .filter(organizacion_id=self.organizacion_id, cargo=self.cargo,
                              tipo=self.Tipo.TITULAR)
                      .exclude(pk=self.pk))
        superpuestos = []
        for candidato in candidatos:
            inicio_otro, fin_otro = candidato.intervalo()
            if inicio <= fin_otro and inicio_otro <= fin:
                superpuestos.append(candidato)
        return superpuestos

    def clean(self):
        super().clean()
        errores = {}
        if self.cargo and not self.tipo:
            errores['tipo'] = 'Seleccione si la persona es titular o suplente.'
        if self.tipo and not self.cargo:
            errores['cargo'] = 'Seleccione el cargo de la persona.'
        if self.fecha_inicio:
            if self.fecha_termino_prevista and self.fecha_termino_prevista < self.fecha_inicio:
                errores['fecha_termino_prevista'] = (
                    'La fecha de término prevista no puede ser anterior a la fecha de inicio.')
            if self.fecha_termino_efectiva and self.fecha_termino_efectiva < self.fecha_inicio:
                errores['fecha_termino_efectiva'] = (
                    'La fecha de término efectiva no puede ser anterior a la fecha de inicio.')
        if errores:
            raise ValidationError(errores)
        self._exigir_historial_intacto()
        if self.titulares_superpuestos():
            raise ValidationError(
                {'cargo': 'Ya existe un titular para ese cargo en un período superpuesto.'})

    def _exigir_historial_intacto(self):
        """Una asignación cerrada no se reescribe como reemplazo (S3)."""
        if self._state.adding or not self.pk:
            return
        anterior = (type(self)._base_manager.filter(pk=self.pk)
                    .values('fecha_termino_efectiva', *self.CAMPOS_CERRADOS).first())
        if not anterior or not anterior['fecha_termino_efectiva']:
            return
        if self.fecha_termino_efectiva != anterior['fecha_termino_efectiva']:
            return
        for columna, campo in self.CAMPOS_CERRADOS.items():
            if _valor_auditado(self, campo) != anterior[columna]:
                raise ValidationError(
                    'La asignación está cerrada: registre una nueva asignación para un reemplazo.')

    def cerrar(self, fecha, *, actor=None):
        """Cierra la vigencia con el término efectivo sin borrar el registro (S3).

        Una vez registrado el término efectivo la asignación queda inmutable y un
        reemplazo debe registrarse como una asignación nueva.
        """
        self.fecha_termino_efectiva = fecha
        self.save(update_fields=['fecha_termino_efectiva'], actor=actor)

    def __str__(self):
        if self.es_contacto:
            return f'Contacto: {self.persona}'
        return f'{self.get_cargo_display()} ({self.get_tipo_display()}): {self.persona}'


class FelicitacionReclamo(models.Model):
    class Tipo(models.TextChoices):
        FELICITACION = 'felicitacion', 'Felicitación'
        RECLAMO = 'reclamo', 'Reclamo'

    tipo = models.CharField(max_length=12, choices=Tipo.choices)
    fecha = models.DateField()
    asunto = models.CharField(max_length=150)
    descripcion = models.TextField(max_length=5000)
    procedencia = models.CharField(max_length=255)
    # Asignación explícita del Delegado; nulo solo en los registros históricos conservados.
    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                                    related_name='felicitaciones_reclamos_asignadas', verbose_name='funcionario')
    # Respaldo formal privado de la felicitación; se sirve solo por su vista autorizada.
    respaldo = models.FileField(upload_to=_ruta_respaldo, blank=True, validators=[validar_archivo_respaldo],
                                verbose_name='respaldo formal',
                                help_text='PDF, JPG o PNG hasta 5 MB. Obligatorio en felicitaciones.')
    delegacion = models.ForeignKey(Delegacion, on_delete=models.PROTECT, related_name='felicitaciones_reclamos')
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='felicitaciones_reclamos_creados')
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-fecha', '-pk')
        constraints = [models.CheckConstraint(condition=models.Q(tipo__in=['felicitacion', 'reclamo']), name='felicitacion_reclamo_tipo_valido')]

    def clean_fields(self, exclude=None):
        for campo in ('asunto', 'descripcion', 'procedencia'):
            valor = getattr(self, campo)
            if isinstance(valor, str):
                setattr(self, campo, valor.strip())
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        # El respaldo formal respalda felicitaciones; un reclamo registra mala atención.
        if self.tipo == self.Tipo.RECLAMO and self.respaldo:
            raise ValidationError({'respaldo': 'El respaldo formal solo aplica a felicitaciones.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.asunto


class Cargo(CatalogoIdentidad):
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    def desactivar(self):
        self.activo = False
        self.save(update_fields=['activo'])

    def activar(self):
        self.activo = True
        self.save(update_fields=['activo'])

    class Meta:
        verbose_name = "cargo"
        verbose_name_plural = "cargos"
