from django.conf import settings
from django.db import models
from organizacion.validadores import validar_catalogos_activos
from organizacion.models import Cargo, Delegacion
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
# Create your models here.
class Periodo(models.Model):
    nombre =models.CharField(max_length=60)
    fecha_inicio=models.DateField()
    fecha_fin=models.DateField()
    abierto=models.BooleanField(default=False)

    def __str__(self):
        return self.nombre
    def clean(self):
        """
        Se ejecuta SOLO al pulsar Guardar (en el admin o en un formulario).
        Si lanza un ValidationError, el período NO se guarda y se muestra el aviso.

        Reglas:
          1. El inicio debe ser anterior al fin.
          2. Este período no puede compartir días con otro.
          3. Solo puede haber un período abierto.
        """

        # «Si falta alguna de las dos fechas, no reviso nada:
        #  el formulario ya avisa que son obligatorias.»
        if self.fecha_inicio is None or self.fecha_fin is None:
            return

        # REGLA 1
        # «Si la fecha de inicio es posterior a la de fin...»
        if self.fecha_inicio > self.fecha_fin:
            # «...avisa con este mensaje y no guardes.»
            raise ValidationError("La fecha de inicio debe ser anterior a la de fin.")

        # «Por cada período que hay guardado en la base de datos...»
        for otro in Periodo.objects.all():

            # «...si no soy yo mismo (al editar, yo también estoy en la lista)...»
            if otro.pk != self.pk:

                # «...anoto las cuatro fechas para compararlas fácil:»
                mi_inicio = self.fecha_inicio      # cuándo empieza este período
                mi_fin = self.fecha_fin            # cuándo termina este período
                su_inicio = otro.fecha_inicio      # cuándo empieza el otro
                su_fin = otro.fecha_fin            # cuándo termina el otro

                # REGLA 2
                # «Si yo empiezo antes de que él termine, Y él empieza antes de que
                #  yo termine, entonces compartimos algún día...»
                if mi_inicio <= su_fin and su_inicio <= mi_fin:
                    # «...avisa cuál es el otro período y no guardes.»
                    raise ValidationError(f"Las fechas se solapan con el período {otro.nombre}.")

                # REGLA 3
                # «Si yo estoy abierto Y el otro también está abierto...»
                if self.abierto and otro.abierto:
                    # «...avisa cuál es y no guardes.»
                    raise ValidationError(f"Ya hay un período abierto: {otro.nombre}.")


class Item(models.Model):
    nombre=models.CharField(max_length=60)
    cargo= models.ForeignKey(Cargo, on_delete=models.PROTECT)
    delegacion= models.ForeignKey(Delegacion, on_delete=models.PROTECT)
    activo=models.BooleanField(default=True)

    def clean(self):
        super().clean()
        validar_catalogos_activos(self)

    def save(self, *args, **kwargs):
        campos = kwargs.get('update_fields')
        if campos is not None:
            campos = frozenset(campos)
            kwargs['update_fields'] = campos
        # Solo esta regla: no ampliar la validación histórica de otros campos.
        validar_catalogos_activos(self, using=kwargs.get('using'), update_fields=campos)
        return super().save(*args, **kwargs)

    def __str__(self):
        return self.nombre

class MetaItem(models.Model):
    item=models.ForeignKey(Item, on_delete=models.PROTECT)
    periodo=models.ForeignKey(Periodo, on_delete=models.PROTECT)
    objetivo=models.PositiveIntegerField(validators=[MinValueValidator(1)])
    peso=models.PositiveIntegerField( validators=[MinValueValidator(1)] )


    def __str__(self):
        return f"{self.item} - {self.periodo}"

    def clean(self):
        """
        Valida la meta ANTES de guardarla (se ejecuta al pulsar Guardar en el admin
        o en un formulario). Si algo está mal, lanza un ValidationError y NO se guarda.

        Reglas:
          1. El peso debe estar entre 1 y 100.
          2. Un ítem tiene UNA sola meta por período.
          3. La suma de los pesos de todas las metas del mismo cargo, en la misma
             delegación y el mismo período, no puede pasar de 100.
        """

        # Si falta algún dato, no se puede revisar nada todavía.
        # El formulario ya avisa solo que ese campo es obligatorio.
        if self.peso is None or self.item_id is None or self.periodo_id is None:
            return

        # Regla 1: un solo peso debe estar entre 1 y 100.
        if self.peso < 1 or self.peso > 100:
            raise ValidationError("El peso debe estar entre 1 y 100.")

        # Regla 2: un ítem tiene una sola meta por período.
        metas_del_item = MetaItem.objects.filter(item=self.item, periodo=self.periodo)

        for meta_del_item in metas_del_item:
            # Si encuentra una meta de este ítem y período que NO es esta misma,
            # es un duplicado.
            if meta_del_item.pk != self.pk:
                raise ValidationError("Este ítem ya tiene una meta en este período.")

        # Regla 3: busca TODAS las metas del mismo grupo que esta:
        #   - del mismo período,
        #   - cuyo ítem es del mismo cargo,
        #   - y cuyo ítem es de la misma delegación.
        # (El cargo y la delegación no están en la meta: están en su ítem,
        #  por eso se escribe item__cargo e item__delegacion.)
        metas_del_grupo = MetaItem.objects.filter(
            periodo=self.periodo,
            item__cargo=self.item.cargo,
            item__delegacion=self.item.delegacion,
        )

        # Empieza el total con el peso de la meta que se está guardando.
        peso_total = self.peso

        # Le suma el peso de cada meta del grupo...
        for meta_del_grupo in metas_del_grupo:
            # ...menos el de esta misma meta (si ya existe en la base, al editar),
            # para no contarla dos veces. Se compara por pk, el número único de cada fila.
            if meta_del_grupo.pk != self.pk:
                peso_total = peso_total + meta_del_grupo.peso

        # La suma no puede pasar de 100.
        if peso_total > 100:
            raise ValidationError(
                f"Los pesos suman {peso_total} y no pueden pasar de 100."
            )


class MetaReconocimientos(models.Model):
    """Objetivos opcionales de los dos ítems fijos, fuera de la ponderación."""

    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    periodo = models.ForeignKey(Periodo, on_delete=models.PROTECT)
    minimo_felicitaciones = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)])
    maximo_reclamos = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['funcionario', 'periodo'], name='meta_reconocimientos_unica'),
            models.CheckConstraint(
                condition=models.Q(minimo_felicitaciones__isnull=True) | models.Q(minimo_felicitaciones__gte=1),
                name='meta_reconocimientos_minimo_valido'),
        ]


class AsignacionMetaFuncionario(models.Model):
    """Cantidad exigida y ponderación propia de un funcionario para un ítem y período.

    No reemplaza a ``MetaItem``: la meta por cargo sigue siendo la plantilla compartida
    que sirve de punto de partida. La copia inicial crea filas propias con los mismos
    valores y los ajustes posteriores no se vuelven a sincronizar con la plantilla.
    """

    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name='asignaciones_metas', verbose_name='funcionario')
    item = models.ForeignKey(
        Item, on_delete=models.PROTECT, related_name='asignaciones_funcionarios',
        verbose_name='ítem')
    periodo = models.ForeignKey(
        Periodo, on_delete=models.PROTECT, related_name='asignaciones_funcionarios',
        verbose_name='período')
    objetivo = models.PositiveIntegerField(
        'cantidad exigida', validators=[MinValueValidator(1)])
    peso = models.PositiveIntegerField(
        'ponderación individual', validators=[MinValueValidator(1)])
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
        related_name='asignaciones_metas_actualizadas', verbose_name='actualizado por')
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'asignación de meta por funcionario'
        verbose_name_plural = 'asignaciones de metas por funcionario'
        ordering = ('periodo_id', 'funcionario_id', 'item_id')
        constraints = [
            models.UniqueConstraint(
                fields=['funcionario', 'item', 'periodo'],
                name='asignacion_meta_funcionario_unica',
                violation_error_message='Este funcionario ya tiene una meta de este ítem en este período.',
            ),
            models.CheckConstraint(
                condition=models.Q(objetivo__gte=1),
                name='asignacion_meta_funcionario_objetivo_positivo',
            ),
            models.CheckConstraint(
                condition=models.Q(peso__gte=1, peso__lte=100),
                name='asignacion_meta_funcionario_peso_valido',
            ),
        ]

    def __str__(self):
        return f'{self.funcionario} · {self.item} · {self.periodo}'

    def clean(self):
        """Las mismas reglas de ponderación de la plantilla, aplicadas a una sola persona.

        1. La ponderación individual está entre 1 y 100.
        2. Un funcionario tiene UNA sola meta por ítem y período.
        3. La suma de sus ponderaciones vigentes en el período no puede pasar de 100.

        El presupuesto del punto 3 es el de la asignación vigente: solo cuentan las filas
        cuyo ítem pertenece al cargo y la delegación actuales del funcionario. Las filas
        de un alcance anterior se conservan como historial y no consumen ponderación.
        """
        super().clean()
        # Si falta algún dato, el formulario ya avisa que es obligatorio.
        if (self.peso is None or self.item_id is None or self.periodo_id is None
                or self.funcionario_id is None):
            return

        if self.peso < 1 or self.peso > 100:
            raise ValidationError('El peso debe estar entre 1 y 100.')

        for otra in AsignacionMetaFuncionario.objects.filter(
                funcionario_id=self.funcionario_id, item_id=self.item_id,
                periodo_id=self.periodo_id):
            if otra.pk != self.pk:
                raise ValidationError(
                    'Este funcionario ya tiene una meta de este ítem en este período.')

        peso_total = self.peso
        for otra in AsignacionMetaFuncionario.objects.filter(
                funcionario_id=self.funcionario_id, periodo_id=self.periodo_id,
                item__cargo_id=models.F('funcionario__cargo_id'),
                item__delegacion_id=models.F('funcionario__delegacion_id')):
            if otra.pk != self.pk:
                peso_total = peso_total + otra.peso

        if peso_total > 100:
            raise ValidationError(
                f'Los pesos suman {peso_total} y no pueden pasar de 100.')
