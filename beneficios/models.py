"""Cupos, catálogos e inscripciones de beneficios para infancias por festividad.

T1 dejó la festividad con su ventana y su cupo opcional, el cupo por delegación
y los catálogos que reemplazan el texto libre del formulario original
(REQ-01, REQ-02, REQ-03, RN-04, RN-11 y RN-13). T2 agrega la inscripción del
menor sobre el maestro compartido de personas (S1-S3, S5, S10) y T3a la
asignación al Funcionario de la delegación (S6, RN-18). T3b agrega los estados
de la inscripción y la entrega con marca, fecha y responsable (S7, S9, RN-08,
RN-12, RN-23) y T3c deja la delegación activa y los catálogos vigentes como
exigencia solo del alta. T4a agrega la confirmación del punto por el Delegado y
la actividad derivada (S4, S7, RN-14, RN-20, RN-22). T6a agrega la constancia
del intento de alta rechazado por RUT ya inscrito en la festividad (RN-01); los
reportes agregados viven en :mod:`beneficios.reportes`.

T1 del cierre por asignación (S1-S4, L1-L4) reemplaza la confirmación de un
punto por cada menor entregado: el Delegado crea una
:class:`AsignacionCierre` con cargo plantilla y Funcionario individual, el
asignado registra a los menores bajo esa asignación abierta y el cierre genera
**una** actividad con evidencia pendiente para la revisión normal de
actividades (:mod:`beneficios.cierres`). Los campos ``actividad_derivada``,
``punto_confirmado_por`` y ``punto_confirmado_en`` de la inscripción se
conservan solo como historial: ya no se escriben, pero lo confirmado sigue
leyéndose y aportando igual que antes.

T1 del flujo objetivo de la Evaluación 3 deja el esquema **aditivo** de la
cobertura Festividad×Delegación (:class:`CoberturaDelegacion`) y las dos
habilitaciones separadas para inscribir, por cargo (:class:`HabilitacionCargo`)
y por persona (:class:`HabilitacionFuncionario`). Son tablas nuevas: no
reclasifican registros históricos ni activan el flujo nuevo, y el cupo por
delegación (RN-11) conserva su límite propio.

T3 del mismo flujo agrega ``Inscripcion.cobertura`` como vínculo **explícito** y
opcional con la cobertura del beneficio (S3, CA-03): una fila histórica queda con
``cobertura`` nula, así que ninguna se reclasifica ni se infiere. El alta nueva
se revalida al guardar —cobertura, membresía del autor y cupo— dentro de la
transacción que ya bloquea la festividad (:func:`verificar_cupo`), y la fila
permanece como registro: validar y entregar son tareas del Funcionario fuera del
T4 del mismo flujo agrega el cierre por cobertura (:class:`CierreCobertura`) y
una actividad por Funcionario autor (:class:`CierreCoberturaFuncionario`). El
cierre pertenece al par beneficio×delegación —es único por cobertura— y cada
fila vincula a un autor con la actividad que el sistema subió y con el ítem que
el Delegado eligió para su cargo (S4, S6). Las altas directas de Administración,
Coordinación y Delegación no tienen fila porque no derivan actividad (CA-05), y
una cobertura sin Funcionarios autores se cierra sin actividades. El servicio
vive en :mod:`beneficios.cierre_cobertura`.
"""

from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import connection, models, transaction
from django.utils import timezone

from cuentas.validadores import Rol, normalizar_nombre
from organizacion.models import Delegacion, OrganizacionComunitaria, Persona

from .cierres import (ASIGNACION_AJENA, ASIGNACION_NO_CORRESPONDE,
                      CIERRE_NO_DISPONIBLE, asegurar_asignacion_abierta)
from .cupos import verificar_cupo
from .validadores import validar_telefono


class Festividad(models.Model):
    """Evento que agrupa las inscripciones (NAVIDAD, DÍA DEL NIÑO, ANIVERSARIO...).

    ``fecha_evento`` no puede quedar antes de ``apertura_inscripcion``: el
    evento no ocurre antes de que exista la ventana para inscribirse. Puede
    quedar después de ``cierre_inscripcion``, porque lo habitual es cerrar las
    inscripciones unos días antes de la entrega.
    """

    nombre = models.CharField('nombre', max_length=150)
    anio = models.PositiveSmallIntegerField('año')
    fecha_evento = models.DateField('fecha del evento')
    apertura_inscripcion = models.DateField('apertura de inscripción')
    cierre_inscripcion = models.DateField('cierre de inscripción')
    cupo = models.PositiveIntegerField('cupo', null=True, blank=True)
    activa = models.BooleanField('activa', default=True)

    class Meta:
        verbose_name = 'festividad'
        verbose_name_plural = 'festividades'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(apertura_inscripcion__lte=models.F('cierre_inscripcion')),
                name='festividad_apertura_no_posterior_al_cierre',
            ),
            models.CheckConstraint(
                condition=models.Q(fecha_evento__gte=models.F('apertura_inscripcion')),
                name='festividad_evento_no_anterior_a_apertura',
            ),
            models.CheckConstraint(
                condition=models.Q(cupo__isnull=True) | models.Q(cupo__gt=0),
                name='festividad_cupo_positivo',
            ),
            models.UniqueConstraint(
                fields=['nombre', 'anio'],
                name='festividad_nombre_anio_unico',
            ),
        ]

    def clean(self):
        self.nombre = normalizar_nombre(self.nombre)
        super().clean()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.nombre} {self.anio}'


class CupoDelegacion(models.Model):
    """Límite de inscripciones de una festividad para una delegación (RN-11).

    Convive con el cupo global de la festividad y solo admite delegaciones
    activas al crear o cambiar la delegación (RN-13); un cupo histórico cuya
    delegación se desactiva después se conserva.
    """

    festividad = models.ForeignKey(
        Festividad, on_delete=models.PROTECT, related_name='cupos_por_delegacion')
    delegacion = models.ForeignKey(
        Delegacion, on_delete=models.PROTECT, related_name='cupos_de_beneficios')
    limite = models.PositiveIntegerField('límite')

    class Meta:
        verbose_name = 'cupo por delegación'
        verbose_name_plural = 'cupos por delegación'
        constraints = [
            models.UniqueConstraint(
                fields=['festividad', 'delegacion'],
                name='cupo_delegacion_unico_por_festividad',
            ),
            models.CheckConstraint(
                condition=models.Q(limite__gt=0),
                name='cupo_delegacion_limite_positivo',
            ),
        ]

    def clean(self):
        super().clean()
        if self.delegacion_id is None:
            return
        if not self._state.adding:
            anterior = (type(self)._base_manager.filter(pk=self.pk)
                        .values_list('delegacion_id', flat=True).first())
            if anterior == self.delegacion_id:
                return
        if not self.delegacion.activa:
            raise ValidationError(
                {'delegacion': 'No se puede asignar una delegación inactiva.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.festividad} / {self.delegacion} ({self.limite})'


class CoberturaDelegacion(models.Model):
    """Delegación alcanzada por una festividad (BEN-01, BEN-02, CA-01).

    La cobertura es la lista explícita de delegaciones a las que aplica el
    beneficio: «todas» son una fila por delegación y no un indicador que cada
    consulta tenga que interpretar. Es una tabla nueva, así que ninguna
    festividad queda cubierta hasta que se registre su fila: lo histórico no se
    infiere. El cupo por delegación conserva su límite en su propia tabla.

    Igual que :class:`CupoDelegacion`, solo admite delegaciones activas al crear
    o cambiar la delegación; una cobertura histórica cuya delegación se
    desactiva después se conserva.
    """

    festividad = models.ForeignKey(
        Festividad, on_delete=models.PROTECT, related_name='coberturas',
        verbose_name='festividad')
    delegacion = models.ForeignKey(
        Delegacion, on_delete=models.PROTECT,
        related_name='coberturas_beneficios', verbose_name='delegación')

    class Meta:
        verbose_name = 'cobertura por delegación'
        verbose_name_plural = 'coberturas por delegación'
        ordering = ('festividad', 'delegacion')
        constraints = [
            models.UniqueConstraint(
                fields=['festividad', 'delegacion'],
                name='cobertura_delegacion_unica_por_festividad',
                violation_error_message=(
                    'La festividad ya cubre esa delegación.'),
            ),
        ]

    def clean(self):
        super().clean()
        if self.delegacion_id is None:
            return
        if not self._state.adding:
            anterior = (type(self)._base_manager.filter(pk=self.pk)
                        .values_list('delegacion_id', flat=True).first())
            if anterior == self.delegacion_id:
                return
        if not self.delegacion.activa:
            raise ValidationError(
                {'delegacion': 'No se puede cubrir una delegación inactiva.'})

    @classmethod
    def habilitadas_para(cls, usuario):
        """Coberturas en las que ese Funcionario puede inscribir hoy (BEN-04).

        Reutiliza :func:`beneficios.coberturas.funcionarios_habilitados` —la
        unión de «Funcionarios activos del cargo habilitado» y «Funcionarios
        habilitados uno a uno»— en vez de repetir la regla: una cobertura entra
        si el servicio devuelve esa cuenta. Así la pantalla de habilitación y el
        alta no pueden discrepar, y una cuenta inactiva, de otra delegación o sin
        habilitación no aparece.
        """
        if (usuario is None or usuario.pk is None or not usuario.is_active
                or usuario.rol != Rol.FUNCIONARIO
                or usuario.delegacion_id is None):
            return cls.objects.none()
        candidatas = cls.objects.filter(
            delegacion_id=usuario.delegacion_id, delegacion__activa=True)
        autorizadas = [
            cobertura.pk for cobertura in candidatas
            if _funcionarios_habilitados(cobertura).filter(pk=usuario.pk).exists()]
        return (cls.objects.filter(pk__in=autorizadas)
                .select_related('festividad', 'delegacion')
                .order_by('-festividad__anio', 'festividad__nombre', 'pk'))

    def habilita_a(self, usuario):
        """True si esa cuenta puede inscribir hoy en esta cobertura (BEN-04)."""
        return _funcionarios_habilitados(self).filter(
            pk=getattr(usuario, 'pk', None)).exists()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.festividad} / {self.delegacion}'


def _funcionarios_habilitados(cobertura):
    """Unión de cargo y persona habilitados, leída del servicio de coberturas.

    Se importa dentro de la función para no atar el modelo al servicio en tiempo
    de importación; la regla de la unión vive solo en
    :mod:`beneficios.coberturas`.
    """
    from .coberturas import funcionarios_habilitados

    return funcionarios_habilitados(cobertura)


class HabilitacionCargo(models.Model):
    """Cargo cuyos Funcionarios pueden inscribir en una cobertura (BEN-03).

    Habilitar el cargo alcanza a sus Funcionarios activos de esa delegación; es
    una autorización independiente de :class:`HabilitacionFuncionario`, de modo
    que coincidir por ambas vías no es un registro duplicado sino dos fuentes
    distintas. El cargo se exige activo al crear la habilitación y desactivarlo
    después no invalida la fila histórica.
    """

    cobertura = models.ForeignKey(
        CoberturaDelegacion, on_delete=models.PROTECT,
        related_name='habilitaciones_cargo', verbose_name='cobertura')
    cargo = models.ForeignKey(
        'organizacion.Cargo', on_delete=models.PROTECT,
        related_name='habilitaciones_beneficios', verbose_name='cargo')

    class Meta:
        verbose_name = 'habilitación por cargo'
        verbose_name_plural = 'habilitaciones por cargo'
        ordering = ('cobertura', 'cargo')
        constraints = [
            models.UniqueConstraint(
                fields=['cobertura', 'cargo'],
                name='habilitacion_cargo_unica_por_cobertura',
                violation_error_message=(
                    'El cargo ya está habilitado en esa cobertura.'),
            ),
        ]

    def clean(self):
        super().clean()
        if not self._state.adding or self.cargo_id is None:
            return
        if not self.cargo.activo:
            raise ValidationError({'cargo': 'El cargo está inactivo.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.cobertura} · {self.cargo}'


class HabilitacionFuncionario(models.Model):
    """Funcionario habilitado individualmente en una cobertura (BEN-03).

    Autoriza a una persona concreta sin pasar por el cargo. Al crear se exige
    una cuenta activa con rol Funcionario y de la delegación de la cobertura; si
    la cuenta se desactiva después, la habilitación histórica se conserva y no
    se reinterpreta.
    """

    cobertura = models.ForeignKey(
        CoberturaDelegacion, on_delete=models.PROTECT,
        related_name='habilitaciones_funcionario', verbose_name='cobertura')
    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='habilitaciones_beneficios',
        verbose_name='funcionario habilitado')

    class Meta:
        verbose_name = 'habilitación por funcionario'
        verbose_name_plural = 'habilitaciones por funcionario'
        ordering = ('cobertura', 'funcionario')
        constraints = [
            models.UniqueConstraint(
                fields=['cobertura', 'funcionario'],
                name='habilitacion_funcionario_unica_por_cobertura',
                violation_error_message=(
                    'El Funcionario ya está habilitado en esa cobertura.'),
            ),
        ]

    def clean(self):
        super().clean()
        if not self._state.adding or self.funcionario_id is None:
            return
        funcionario = self.funcionario
        if not funcionario.is_active or funcionario.rol != Rol.FUNCIONARIO:
            raise ValidationError(
                {'funcionario': 'Debe habilitarse a un Funcionario activo.'})
        if (self.cobertura_id is not None
                and funcionario.delegacion_id != self.cobertura.delegacion_id):
            raise ValidationError({'funcionario': (
                'El Funcionario debe pertenecer a la delegación de la cobertura.')})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.cobertura} · {self.funcionario}'


class AsignacionCierre(models.Model):
    """Asignación de cierre de las inscripciones de una festividad (S1-S3).

    El Delegado la crea con la festividad, el cargo como plantilla, el
    Funcionario individual que registra a los menores y el ítem con el que se
    creará la actividad del cierre (S1). ``cargo`` filtra a los destinatarios
    posibles y se guarda para comprobar que el ítem corresponde al cargo real
    del asignado: no hay una bolsa compartida por cargo ni un cierre sin dueño
    (L3). El ítem debe estar activo y ser de la misma delegación y del cargo del
    asignado.

    ``cerrada_en``, ``cerrada_por`` y ``actividad`` van juntos y son la
    constancia de que el cierre ya ocurrió: el sistema crea una sola actividad
    por asignación —``actividad`` es única— con evidencia pendiente para la
    revisión normal del Delegado (S2, S3). La unicidad
    ``(festividad, funcionario)`` impide crear dos asignaciones de cierre para la
    misma persona en la misma festividad, y por tanto dos actividades de cierre
    para el mismo trabajo.
    """

    festividad = models.ForeignKey(
        Festividad, on_delete=models.PROTECT, related_name='asignaciones_cierre',
        verbose_name='festividad')
    delegacion = models.ForeignKey(
        Delegacion, on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios', verbose_name='delegación')
    cargo = models.ForeignKey(
        'organizacion.Cargo', on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios', verbose_name='cargo')
    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios',
        verbose_name='funcionario asignado')
    item = models.ForeignKey(
        'indicadores.Item', on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios', verbose_name='ítem del cierre')
    creada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios_creadas',
        verbose_name='creada por')
    creada_en = models.DateTimeField('fecha y hora', auto_now_add=True)
    cerrada_en = models.DateTimeField(
        'fecha y hora del cierre', null=True, blank=True)
    cerrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='asignaciones_cierre_beneficios_cerradas',
        verbose_name='cerrada por')
    actividad = models.OneToOneField(
        'actividades.Actividad', null=True, blank=True, on_delete=models.PROTECT,
        related_name='cierre_beneficio', editable=False,
        verbose_name='actividad del cierre')

    class Meta:
        verbose_name = 'asignación de cierre'
        verbose_name_plural = 'asignaciones de cierre'
        ordering = ('festividad', 'delegacion', 'pk')
        constraints = [
            models.UniqueConstraint(
                fields=['festividad', 'funcionario'],
                name='asignacion_cierre_unica_por_festividad_funcionario',
                violation_error_message=(
                    'Ya existe una asignación de cierre para ese Funcionario en '
                    'la festividad.'),
            ),
            # El cierre y su actividad son un solo hecho: o están los tres datos,
            # o no hay ninguno. La base lo exige aunque la escritura no pase por
            # el servicio (S2, S3).
            models.CheckConstraint(
                condition=(
                    models.Q(cerrada_en__isnull=False, cerrada_por__isnull=False,
                             actividad__isnull=False)
                    | models.Q(cerrada_en__isnull=True, cerrada_por__isnull=True,
                               actividad__isnull=True)),
                name='asignacion_cierre_coherente',
            ),
        ]

    def clean(self):
        super().clean()
        errores = {}
        if self._state.adding:
            # El alcance se exige al crear; un catálogo retirado después no
            # invalida la asignación histórica ni bloquea su cierre.
            funcionario = self.funcionario if self.funcionario_id else None
            if funcionario is None:
                errores['funcionario'] = (
                    'Debe asignarse a un Funcionario activo de su delegación.')
            elif (not funcionario.is_active
                  or funcionario.rol != Rol.FUNCIONARIO
                  or funcionario.delegacion_id != self.delegacion_id):
                errores['funcionario'] = (
                    'Debe asignarse a un Funcionario activo de su delegación.')
            elif funcionario.cargo_id is None:
                errores['funcionario'] = (
                    'El Funcionario no tiene un cargo: no hay ítem que asignarle.')
            elif funcionario.cargo_id != self.cargo_id:
                errores['cargo'] = (
                    'El cargo de la asignación debe ser el cargo del Funcionario.')
            item = self.item if self.item_id else None
            if item is not None:
                if not item.activo:
                    errores['item'] = 'El ítem está inactivo.'
                elif item.cargo_id != self.cargo_id:
                    errores['item'] = 'El ítem debe ser del cargo del asignado.'
                elif item.delegacion_id != self.delegacion_id:
                    errores['item'] = (
                        'El ítem debe ser de la delegación de la asignación.')
        if (bool(self.cerrada_en) != bool(self.cerrada_por_id)
                or bool(self.cerrada_en) != bool(self.actividad_id)):
            errores['cerrada_en'] = (
                'El cierre requiere fecha, responsable y actividad.')
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def esta_abierta(self):
        """True mientras el Delegado no haya registrado el cierre (S2)."""
        return self.cerrada_en is None and self.actividad_id is None

    def __str__(self):
        return (f'{self.festividad} · {self.delegacion} · '
                f'{self.funcionario.get_full_name() if self.funcionario_id else ""}')


class CierreCobertura(models.Model):
    """Cierre manual de las inscripciones de una cobertura (S4, BEN-05).

    El Delegado cierra **su** cobertura una sola vez: el cierre pertenece al par
    beneficio×delegación y es ``OneToOne``, así que repetirlo no duplica
    actividades (CA-05). No guarda un resumen propio: la constancia de cada
    Funcionario es la evidencia de su actividad y el agregado se calcula al
    cerrar. La fila existe aunque no haya Funcionarios autores —un cierre sin
    actividades— porque lo que se registra es la decisión de cerrar la carga.
    """

    cobertura = models.OneToOneField(
        CoberturaDelegacion, on_delete=models.PROTECT,
        related_name='cierre_cobertura', verbose_name='cobertura cerrada')
    cerrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='cierres_cobertura_beneficios_realizados',
        verbose_name='cerrado por')
    cerrado_en = models.DateTimeField(
        'fecha y hora del cierre', default=timezone.now)

    class Meta:
        verbose_name = 'cierre por cobertura'
        verbose_name_plural = 'cierres por cobertura'
        ordering = ('-cerrado_en', '-pk')

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'Cierre de {self.cobertura}'


class CierreCoberturaFuncionario(models.Model):
    """Actividad de cierre de un Funcionario autor de la cobertura (S4, S6).

    Una fila por autor Funcionario del cierre: la actividad es suya, el ítem es
    el que el Delegado eligió al cerrar para el cargo del autor y el vínculo
    queda explícito para que la revisión de Actividades y el adaptador de
    puntaje lo encuentren sin reinterpretar la actividad. La unicidad
    ``(cierre, funcionario)`` es la garantía de una sola actividad por autor; la
    actividad es ``OneToOne`` porque una constancia no se comparte entre autores.

    ``clean()`` revalida el vínculo aunque la escritura no pase por el servicio:
    el ítem debe ser del cargo del autor y de la delegación de la cobertura, y la
    actividad debe ser del mismo autor, del mismo ítem y de origen beneficio. Así
    no puede quedar un puntaje atribuido a otra persona por una fila incoherente.
    """

    cierre = models.ForeignKey(
        CierreCobertura, on_delete=models.PROTECT,
        related_name='funcionarios', verbose_name='cierre')
    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='cierres_cobertura_beneficios',
        verbose_name='funcionario autor')
    item = models.ForeignKey(
        'indicadores.Item', on_delete=models.PROTECT,
        related_name='cierres_cobertura_beneficios',
        verbose_name='ítem del cierre')
    actividad = models.OneToOneField(
        'actividades.Actividad', on_delete=models.PROTECT,
        related_name='cierre_cobertura_funcionario', editable=False,
        verbose_name='actividad del cierre')
    creado_en = models.DateTimeField('fecha y hora', auto_now_add=True)

    class Meta:
        verbose_name = 'actividad de cierre por cobertura'
        verbose_name_plural = 'actividades de cierre por cobertura'
        ordering = ('cierre', 'pk')
        constraints = [
            models.UniqueConstraint(
                fields=['cierre', 'funcionario'],
                name='cierre_cobertura_funcionario_unico',
                violation_error_message=(
                    'El Funcionario ya tiene una actividad en este cierre.'),
            ),
        ]

    def clean(self):
        super().clean()
        errores = {}
        funcionario = self.funcionario if self.funcionario_id else None
        item = self.item if self.item_id else None
        if funcionario is not None and item is not None:
            if not item.activo:
                errores['item'] = 'El ítem está inactivo.'
            elif item.cargo_id != funcionario.cargo_id:
                errores['item'] = 'El ítem debe ser del cargo del Funcionario.'
            elif (self.cierre_id is not None
                  and item.delegacion_id != self.cierre.cobertura.delegacion_id):
                errores['item'] = (
                    'El ítem debe ser de la delegación de la cobertura.')
        if self.actividad_id is not None:
            actividad = self.actividad
            if (actividad.funcionario_id != self.funcionario_id
                    or actividad.item_id != self.item_id):
                errores['actividad'] = (
                    'La actividad debe ser del mismo Funcionario y del ítem del cierre.')
            elif actividad.origen != 'beneficio':
                errores['actividad'] = (
                    'La actividad del cierre debe ser una constancia de beneficio.')
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.cierre} · {self.funcionario}'


class CatalogoBeneficio(models.Model):
    """Catálogo cerrado de valores administrables, sin texto libre (REQ-03).

    ``valor`` es el número que ordena y compara el catálogo; ``activo``
    permite retirar un valor sin borrar los registros que ya lo usan.
    """

    nombre = models.CharField('nombre', max_length=50)
    valor = models.PositiveSmallIntegerField('valor')
    activo = models.BooleanField('activo', default=True)

    class Meta:
        abstract = True
        ordering = ('valor', 'nombre')

    def clean(self):
        self.nombre = normalizar_nombre(self.nombre)
        super().clean()

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre


class RangoEdad(CatalogoBeneficio):
    """Tramo de edad del menor; ``valor`` es la edad mínima del tramo."""

    class Meta:
        verbose_name = 'rango de edad'
        verbose_name_plural = 'rangos de edad'
        ordering = ('valor', 'nombre')


class TramoRSH(CatalogoBeneficio):
    """Tramo del Registro Social de Hogares; ``valor`` es el porcentaje (RN-04)."""

    valor = models.PositiveSmallIntegerField('porcentaje')

    class Meta:
        verbose_name = 'tramo RSH'
        verbose_name_plural = 'tramos RSH'
        ordering = ('valor', 'nombre')


#: Rechazos del alta bajo cobertura (S3, CA-03, S5). Se usan en el modelo, en el
#: formulario y en las vistas, para que el mismo hecho se explique igual.
COBERTURA_NO_CORRESPONDE = 'El beneficio no cubre la delegación de la inscripción.'
AUTOR_FUERA_DE_LA_COBERTURA = (
    'Su cuenta no puede inscribir en la cobertura de este beneficio.')
SIN_HABILITACION = (
    'No está habilitado para inscribir en ningún beneficio de su delegación: el '
    'Delegado debe habilitarlo por cargo o por persona.')
#: S5: validar y entregar son tareas del Funcionario fuera del SGR, así que una
#: inscripción por cobertura no avanza a esos estados.
VALIDAR_FUERA_DEL_FLUJO = (
    'Validar la inscripción es una tarea del Funcionario fuera del SGR: la '
    'inscripción registrada por cobertura no se valida aquí.')
ENTREGAR_FUERA_DEL_FLUJO = (
    'Registrar la entrega es una tarea del Funcionario fuera del SGR: la '
    'inscripción registrada por cobertura no registra entregas en el SGR.')
ESTADO_FUERA_DEL_FLUJO = (
    'La inscripción registrada por cobertura no se valida ni se entrega en el '
    'SGR: son tareas del Funcionario fuera del sistema.')
#: T4: una cobertura cerrada detiene las altas nuevas de su delegación. Es el
#: rechazo que el alta por cobertura encuentra al guardar, con la festividad ya
#: bloqueada por el mismo mecanismo que el cierre.
COBERTURA_CERRADA = (
    'El beneficio ya fue cerrado en su delegación: no admite más inscripciones.')


class Inscripcion(models.Model):
    """Inscripción de un menor a una festividad (S1-S3, S5, S10).

    El menor se vincula a ``organizacion.Persona`` por su RUT normalizado: la
    inscripción no guarda un RUT propio ni un maestro paralelo (S10, RN-24).
    La unicidad por festividad se resuelve en base de datos, de modo que dos
    delegaciones no pueden inscribir dos veces al mismo menor (S3, RN-01).
    La asignación al Funcionario de la delegación la hace el Delegado (T3a,
    RN-18) y queda con quién asignó y cuándo. La entrega se registra con la
    marca de entregado, la fecha y el responsable, sin archivos adjuntos
    (T3b, S9, RN-23). La confirmación del punto por el Delegado deriva una
    ``actividades.Actividad`` marcada y deja quién la confirmó y cuándo (T4a,
    S4, S7, RN-14, RN-22): el vínculo ``actividad_derivada`` es la constancia
    de que esa inscripción ya aportó y no puede volver a aportar (RN-20).
    Desde T1 del cierre por asignación esa confirmación ya no se escribe: estos
    campos se conservan solo como historial de lo ya confirmado.
    ``asignacion_cierre`` es la asignación bajo la cual el Funcionario registró
    al menor; si es nula, el alta fue directa de Administración, Coordinación o
    Delegación, como antes.
    ``cobertura`` es el vínculo explícito con la cobertura del beneficio en el
    flujo de la Evaluación 3 (S3, CA-03): se escribe solo en el alta nueva y
    queda nula en todo lo histórico, sin backfill. Una inscripción con cobertura
    es la constancia del registro: validar y entregar el beneficio son tareas del
    Funcionario fuera del SGR (S5) y la asignación de fila del flujo anterior no
    se aplica.

    ``autor_rol`` guarda el rol **vigente al registrar** (S4): el cierre por
    cobertura decide con él si el alta deriva actividad, así que un cambio de rol
    posterior no convierte una alta administrativa en crédito de Funcionario ni
    al revés. Las filas históricas quedan con el campo vacío y el cierre usa su
    rol actual, que es la única lectura posible de lo ya registrado.

    El estado avanza en un solo sentido (``inscrita`` → ``validada`` →
    ``entregada``) y ``anulada`` se alcanza desde ``inscrita`` o ``validada``.
    Nunca se sale de ``entregada`` y no hay retrocesos; las transiciones las
    aplica :mod:`beneficios.entregas`, que también las audita.

    La delegación activa, el rango de edad, el tramo RSH y la agrupación se
    exigen al crear; al editar o cambiar de estado solo se valida lo que la
    edición cambia (T3c), porque el catálogo puede retirarse o la delegación
    desactivarse después del evento sin invalidar el registro histórico.
    """

    class Genero(models.TextChoices):
        MASCULINO = 'masculino', 'Masculino'
        FEMENINO = 'femenino', 'Femenino'

    class Estado(models.TextChoices):
        INSCRITA = 'inscrita', 'Inscrita'
        VALIDADA = 'validada', 'Validada'
        ENTREGADA = 'entregada', 'Entregada'
        ANULADA = 'anulada', 'Anulada'

    festividad = models.ForeignKey(
        Festividad, on_delete=models.PROTECT, related_name='inscripciones',
        verbose_name='festividad')
    delegacion = models.ForeignKey(
        Delegacion, on_delete=models.PROTECT, related_name='inscripciones_beneficios',
        verbose_name='delegación')
    persona = models.ForeignKey(
        Persona, on_delete=models.PROTECT, related_name='inscripciones_beneficios',
        verbose_name='persona')
    rango_edad = models.ForeignKey(
        RangoEdad, on_delete=models.PROTECT, related_name='inscripciones',
        verbose_name='rango de edad')
    genero = models.CharField('género', max_length=9, choices=Genero.choices)
    folio_rsh = models.CharField('folio RSH', max_length=30)
    tramo_rsh = models.ForeignKey(
        TramoRSH, on_delete=models.PROTECT, related_name='inscripciones',
        verbose_name='tramo RSH')
    agrupacion = models.ForeignKey(
        OrganizacionComunitaria, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios', verbose_name='agrupación')
    telefono = models.CharField(
        'teléfono', max_length=9, validators=[validar_telefono],
        error_messages={
            'max_length': 'Ingrese un teléfono de nueve dígitos que comience con 9.',
        })
    correo = models.EmailField('correo de quien registra')
    codigo = models.CharField('código', max_length=20, unique=True, editable=False,
                              blank=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios_creadas', verbose_name='registrada por')
    autor_rol = models.CharField(
        'rol de quien registró', max_length=13, choices=Rol.choices, blank=True,
        default='', editable=False)
    creado_en = models.DateTimeField('fecha y hora', auto_now_add=True)
    funcionario_asignado = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios_asignadas',
        verbose_name='funcionario asignado')
    asignado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios_asignadas_por',
        verbose_name='asignada por')
    asignado_en = models.DateTimeField(
        'fecha y hora de la asignación', null=True, blank=True)
    estado = models.CharField('estado', max_length=9, choices=Estado.choices,
                              default=Estado.INSCRITA)
    entregado_en = models.DateTimeField(
        'fecha y hora de la entrega', null=True, blank=True)
    entregado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios_entregadas',
        verbose_name='entregada por')
    actividad_derivada = models.OneToOneField(
        'actividades.Actividad', null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripcion_beneficio', editable=False,
        verbose_name='actividad derivada')
    asignacion_cierre = models.ForeignKey(
        'AsignacionCierre', null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones', editable=False,
        verbose_name='asignación de cierre')
    cobertura = models.ForeignKey(
        CoberturaDelegacion, null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones', editable=False,
        verbose_name='cobertura del beneficio')
    punto_confirmado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='inscripciones_beneficios_confirmadas',
        verbose_name='punto confirmado por')
    punto_confirmado_en = models.DateTimeField(
        'fecha y hora de la confirmación del punto', null=True, blank=True)

    class Meta:
        verbose_name = 'inscripción'
        verbose_name_plural = 'inscripciones'
        ordering = ('-creado_en', '-pk')
        constraints = [
            models.UniqueConstraint(
                fields=['festividad', 'persona'],
                name='inscripcion_unica_por_festividad',
                violation_error_message='RUT ya ingresado.',
            ),
            models.CheckConstraint(
                condition=models.Q(genero__in=['masculino', 'femenino']),
                name='inscripcion_genero_valido',
            ),
            models.CheckConstraint(
                condition=models.Q(estado__in=['inscrita', 'validada', 'entregada',
                                                'anulada']),
                name='inscripcion_estado_valido',
            ),
            # La entrega y sus datos son un solo hecho: o están los tres, o no
            # hay ninguno. La base lo exige aunque la escritura no pase por aquí.
            models.CheckConstraint(
                condition=(
                    models.Q(estado='entregada',
                             entregado_en__isnull=False,
                             entregado_por__isnull=False)
                    | models.Q(estado__in=['inscrita', 'validada', 'anulada'],
                               entregado_en__isnull=True,
                               entregado_por__isnull=True)),
                name='inscripcion_entrega_coherente',
            ),
            # La confirmación del punto y su actividad derivada son un solo hecho:
            # si hay actividad hay confirmación, y sin actividad no queda rastro de
            # una confirmación que después pudiera repetirse (T4a, RN-20).
            models.CheckConstraint(
                condition=(
                    models.Q(actividad_derivada__isnull=False,
                             punto_confirmado_por__isnull=False,
                             punto_confirmado_en__isnull=False)
                    | models.Q(actividad_derivada__isnull=True,
                               punto_confirmado_por__isnull=True,
                               punto_confirmado_en__isnull=True)),
                name='inscripcion_confirmacion_coherente',
            ),
        ]

    def clean_fields(self, exclude=None):
        # Normalizar antes de que los campos y sus validadores se ejecuten.
        self.folio_rsh = (self.folio_rsh or '').strip()
        self.correo = (self.correo or '').strip().lower()
        self.telefono = (self.telefono or '').strip()
        super().clean_fields(exclude=exclude)

    def clean(self):
        super().clean()
        errores = {}
        # T3c: al editar o cambiar de estado solo se valida lo que la edición
        # cambia. Un catálogo retirado o una delegación desactivada después del
        # alta no pueden bloquear el registro histórico; al crear se exige todo.
        guardado = self._valores_guardados()
        delegacion_cambiada = self._cambia(guardado, 'delegacion')
        if (self.delegacion_id and delegacion_cambiada
                and not self.delegacion.activa):
            errores['delegacion'] = 'No se puede inscribir en una delegación inactiva.'
        if self.festividad_id and self._state.adding:
            # RN-08: la ventana y la vigencia de la festividad condicionan solo la
            # creación. Asignar, validar y entregar ocurren cerca o después del
            # evento, así que una inscripción existente se edita y avanza de
            # estado aunque la ventana ya esté cerrada.
            if not self.festividad.activa:
                errores['festividad'] = 'La festividad no está activa.'
            else:
                hoy = timezone.localdate()
                if not (self.festividad.apertura_inscripcion <= hoy
                        <= self.festividad.cierre_inscripcion):
                    errores['festividad'] = (
                        'La inscripción está fuera de la ventana de la festividad.')
        if (self.rango_edad_id and self._cambia(guardado, 'rango_edad')
                and not self.rango_edad.activo):
            errores['rango_edad'] = 'El rango de edad no está activo.'
        if (self.tramo_rsh_id and self._cambia(guardado, 'tramo_rsh')
                and not self.tramo_rsh.activo):
            errores['tramo_rsh'] = 'El tramo RSH no está activo.'
        if (self.agrupacion_id and self.delegacion_id
                and (delegacion_cambiada or self._cambia(guardado, 'agrupacion'))
                and self.agrupacion.delegacion_id != self.delegacion_id):
            errores['agrupacion'] = 'La agrupación pertenece a otra delegación.'
        if (self.festividad_id and self.persona_id
                and type(self)._base_manager.filter(
                    festividad_id=self.festividad_id, persona_id=self.persona_id)
                .exclude(pk=self.pk).exists()):
            errores[NON_FIELD_ERRORS] = 'RUT ya ingresado.'
        if (self.funcionario_asignado_id
                and self._cambia(guardado, 'funcionario_asignado')):
            # Solo se valida una asignación nueva: si el Funcionario se desactiva
            # después, la inscripción histórica se conserva y se puede editar.
            funcionario = self.funcionario_asignado
            if (not funcionario.is_active or funcionario.rol != Rol.FUNCIONARIO
                    or funcionario.delegacion_id != self.delegacion_id):
                errores['funcionario_asignado'] = (
                    'Debe asignarse a un Funcionario activo de la misma delegación.')
        errores.update(self._errores_de_cobertura())
        errores.update(self._errores_de_entrega())
        errores.update(self._errores_de_asignacion_cierre(guardado))
        if errores:
            raise ValidationError(errores)

    def _errores_de_asignacion_cierre(self, guardado):
        """La inscripción cargada por el asignado pertenece a su cierre abierto.

        Solo se revalida cuando la asignación es nueva en esta escritura: si el
        Delegado la cierra después, la inscripción histórica se conserva y se
        puede seguir leyendo.
        """
        if not self.asignacion_cierre_id or not self._cambia(
                guardado, 'asignacion_cierre'):
            return {}
        asignacion = self.asignacion_cierre
        if not asignacion.esta_abierta():
            return {NON_FIELD_ERRORS: CIERRE_NO_DISPONIBLE}
        if (asignacion.festividad_id != self.festividad_id
                or asignacion.delegacion_id != self.delegacion_id):
            return {NON_FIELD_ERRORS: ASIGNACION_NO_CORRESPONDE}
        if self.creado_por_id != asignacion.funcionario_id:
            return {NON_FIELD_ERRORS: ASIGNACION_AJENA}
        return {}

    def _valores_guardados(self):
        """Valores guardados de los campos que solo se revalidan si cambian (T3c).

        En un alta no hay nada guardado y se valida todo. Al editar, cambiar de
        estado o asignar se compara cada campo con su valor en la base: lo que
        la edición no cambia no se vuelve a validar, porque el catálogo o la
        delegación pueden haberse retirado después del alta.
        """
        if self._state.adding or self.pk is None:
            return None
        return (type(self)._base_manager.filter(pk=self.pk)
                .values('delegacion_id', 'rango_edad_id', 'tramo_rsh_id',
                        'agrupacion_id', 'funcionario_asignado_id',
                        'asignacion_cierre_id').first())

    def _cambia(self, guardado, campo):
        """True si el campo difiere del guardado; en un alta, siempre."""
        return (guardado is None
                or guardado[f'{campo}_id'] != getattr(self, f'{campo}_id'))

    def _errores_de_cobertura(self):
        """Cobertura explícita coherente y sin validación ni entrega (S3, S5).

        El vínculo no se elige en la pantalla: sale del par festividad×delegación
        del alta, así que aquí se exige que ambos coincidan con la fila. Además,
        una inscripción registrada por cobertura no avanza a ``validada`` ni a
        ``entregada``, porque esas dos acciones son del Funcionario fuera del SGR
        (S5); la base lo exige aunque la escritura no pase por el servicio.
        """
        if self.cobertura_id is None:
            return {}
        errores = {}
        cobertura = self.cobertura
        if (cobertura.festividad_id != self.festividad_id
                or cobertura.delegacion_id != self.delegacion_id):
            errores['cobertura'] = COBERTURA_NO_CORRESPONDE
        if self.estado in (self.Estado.VALIDADA, self.Estado.ENTREGADA):
            errores['estado'] = ESTADO_FUERA_DEL_FLUJO
        return errores

    def _errores_de_entrega(self):
        """La marca de entregado, su fecha y su responsable van juntos (RN-23)."""
        if self.estado == self.Estado.ENTREGADA:
            if self.entregado_en and self.entregado_por_id:
                return {}
            return {'estado': 'La entrega requiere fecha y responsable.'}
        if self.entregado_en or self.entregado_por_id:
            return {'estado': 'Solo una inscripción entregada registra fecha y responsable.'}
        return {}

    def tiene_entrega(self):
        """Entrega registrada: marca de entregado con fecha y responsable (S9)."""
        return self.estado == self.Estado.ENTREGADA

    def tiene_punto_confirmado(self):
        """El Delegado ya asignó el ítem y confirmó el punto (T4a, RN-14).

        La actividad derivada es la única constancia de la confirmación: si
        existe, el punto ya se contabilizó y no se confirma otra vez (RN-20).
        """
        return self.actividad_derivada_id is not None

    def tiene_cobertura(self):
        """True si el alta quedó vinculada a una cobertura del flujo nuevo (S3)."""
        return self.cobertura_id is not None

    def permite_asignar(self):
        """La asignación se cambia mientras la inscripción siga vigente (RN-18).

        Una entrega registrada la cierra, una inscripción anulada ya no admite
        cambios y una registrada por cobertura no se asigna a una fila: la
        asignación de fila es del flujo anterior (S5).
        """
        return (self.estado in (self.Estado.INSCRITA, self.Estado.VALIDADA)
                and not self.tiene_cobertura())

    def estado_visible(self):
        """Etiqueta del estado para el detalle."""
        return self.get_estado_display()

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.pk:
                anterior = (type(self)._base_manager.filter(pk=self.pk)
                            .values_list('codigo', flat=True).first())
                if anterior and self.codigo and self.codigo != anterior:
                    raise ValidationError({'codigo': 'El código no se puede modificar.'})
                self.full_clean()
                return super().save(*args, **kwargs)
            self.full_clean()
            # El rol se guarda desde la fila vigente de la cuenta y una sola vez:
            # es la constancia de cómo inscribió, no de su rol futuro (S4).
            self.autor_rol = _rol_de(self.creado_por_id)
            # El cupo se cuenta bajo el bloqueo de la festividad y dentro de esta
            # misma transacción: rechazar deshace también el alta de la persona.
            verificar_cupo(self)
            # Con la festividad ya bloqueada por el cupo se revalidan la
            # cobertura y la membresía del autor del alta nueva (S3, CA-03).
            asegurar_cobertura_registrable(self)
            # La asignación de cierre se bloquea después de la festividad, en el
            # mismo orden que el cierre: si el Delegado ya cerró, el alta se
            # rechaza sin dejar la inscripción ligada a un cierre registrado.
            asegurar_asignacion_abierta(self)
            super().save(*args, **kwargs)
            # El código usa el id, que solo existe después de la primera escritura.
            self.codigo = f'INS-{self.festividad.anio}-{self.pk:06d}'
            super().save(update_fields=['codigo'])
            return None

    def __str__(self):
        return f'{self.codigo} · {self.persona}'


def _rol_de(usuario_id):
    """Rol vigente de la cuenta en la base, para la constancia del alta (S4)."""
    from cuentas.models import Usuario

    return (Usuario.objects.filter(pk=usuario_id)
            .values_list('rol', flat=True).first()) or ''


def asegurar_cobertura_registrable(inscripcion):
    """Revalida cobertura y membresía del alta nueva (S3, CA-03, S5).

    Se llama dentro de la transacción del alta, **después** de que
    :func:`beneficios.cupos.verificar_cupo` bloqueó la festividad: el bloqueo es
    el mismo que pedirá el cierre por cobertura de T4 con
    ``bloquear_festividad``, así que el alta y el cierre compiten en el mismo
    orden —primero la festividad— y ninguno observa un estado intermedio del
    otro. El cupo conserva su medición y su mensaje: aquí no se vuelve a contar.

    Una inscripción histórica —sin ``cobertura``— no se revisa: el flujo nuevo no
    reclasifica lo ya registrado. El autor se relee de ``creado_por`` y su rol
    vigente decide el alcance: Administración y Coordinación alcanzan cualquier
    delegación cubierta, el Delegado solo la suya y el Funcionario solo la
    cobertura en la que hoy está habilitado por cargo o por persona.

    **Punto de extensión de T4 (cierre por cobertura):** la cobertura cerrada se
    rechaza aquí, con la festividad ya bloqueada: el cierre por cobertura pide el
    mismo ``bloquear_festividad`` antes de leer autores y escribir su fila, así
    que el alta y el cierre compiten en el mismo orden y ninguno observa un
    estado intermedio del otro.
    """
    if not inscripcion.tiene_cobertura():
        return None
    cobertura = (CoberturaDelegacion.objects.select_related('delegacion')
                 .filter(pk=inscripcion.cobertura_id).first())
    if (cobertura is None
            or cobertura.festividad_id != inscripcion.festividad_id
            or cobertura.delegacion_id != inscripcion.delegacion_id):
        raise ValidationError(COBERTURA_NO_CORRESPONDE)
    # T4: la cobertura cerrada detiene las altas nuevas. El cierre se escribe con
    # esta misma festividad ya bloqueada, así que esta lectura serializada ve el
    # cierre confirmado y no puede colarse una inscripción en medio.
    cierres_de_cobertura = CierreCobertura.objects.filter(cobertura_id=cobertura.pk)
    if connection.vendor != 'sqlite':
        cierres_de_cobertura = cierres_de_cobertura.select_for_update()
    if cierres_de_cobertura.exists():
        raise ValidationError(COBERTURA_CERRADA)
    autor = inscripcion.creado_por
    if autor is None or not autor.is_active:
        raise ValidationError(AUTOR_FUERA_DE_LA_COBERTURA)
    if autor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
        return cobertura
    if autor.rol == Rol.DELEGADO:
        if autor.delegacion_id == cobertura.delegacion_id:
            return cobertura
        raise ValidationError(AUTOR_FUERA_DE_LA_COBERTURA)
    if (autor.rol == Rol.FUNCIONARIO
            and autor.delegacion_id == cobertura.delegacion_id
            and cobertura.habilita_a(autor)):
        return cobertura
    raise ValidationError(AUTOR_FUERA_DE_LA_COBERTURA)


class IntentoDuplicado(models.Model):
    """Alta rechazada porque el RUT ya está inscrito en la festividad (RN-01).

    El alta rechazada no crea inscripción ni persona: deja esta constancia con la
    festividad, la delegación del intento, la fecha, el actor y el RUT
    **enmascarado**, para detectar doble postulación sin repartir datos del menor
    entre delegaciones (REQ-15, sección 3). Solo lo escribe
    :mod:`beneficios.duplicados`; el registro se lee en el reporte como conteo por
    delegación y no se edita ni se borra desde la aplicación.
    """

    festividad = models.ForeignKey(
        Festividad, on_delete=models.PROTECT, related_name='intentos_duplicados',
        verbose_name='festividad')
    delegacion = models.ForeignKey(
        Delegacion, on_delete=models.PROTECT,
        related_name='intentos_duplicados_beneficios', verbose_name='delegación')
    rut_enmascarado = models.CharField('RUT enmascarado', max_length=20)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='intentos_duplicados_beneficios',
        verbose_name='registrado por')
    registrado_en = models.DateTimeField('fecha y hora', auto_now_add=True)

    class Meta:
        verbose_name = 'intento de duplicado'
        verbose_name_plural = 'intentos de duplicado'
        ordering = ('-registrado_en', '-pk')

    def clean(self):
        super().clean()
        if not (self.rut_enmascarado or '').strip():
            raise ValidationError(
                {'rut_enmascarado': 'El RUT enmascarado es obligatorio.'})

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        # Sin RUT: el registro se muestra en pantallas y bitácoras.
        return f'{self.festividad} · {self.delegacion}'
