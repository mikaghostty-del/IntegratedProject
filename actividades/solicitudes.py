"""Future commitments, separate from completed activities counted toward goals."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.functional import cached_property

from .alertas import cargar_configuracion, clasificar, aviso_plazo

from cuentas.validadores import Rol
from .validadores import validar_archivo_evidencia, validar_telefono


class Solicitud(models.Model):
    class Estado(models.TextChoices):
        INGRESADO = "ingresado", "Ingresado"
        PENDIENTE = "pendiente", "Pendiente"
        EN_PROCESO = "en_proceso", "En proceso"
        POR_VERIFICAR = "por_verificar", "Por verificar"
        REALIZADO = "realizado", "Realizado"
        # S23d: retiro del listado público del Tubo. No borra el registro: el
        # compromiso sigue visible en «Mis compromisos» para el dueño y roles superiores.
        RETIRADO = "retirado", "Retirado"

    class Origen(models.TextChoices):
        INTERNA_MUNICIPAL = "interna_municipal", "Interna municipal"
        EXTERNA_COMUNIDAD = "externa_comunidad", "Externa de la comunidad"

    territorio = models.CharField("Territorio", max_length=200, blank=True, default="")
    origen = models.CharField("Origen", max_length=20, choices=Origen.choices, blank=True, default="")
    area_persona = models.CharField("Área / persona", max_length=200, blank=True, default="")

    funcionario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                    related_name="solicitudes_responsables")
    creador = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                               related_name="solicitudes_creadas")
    item = models.ForeignKey("indicadores.Item", on_delete=models.PROTECT)
    descripcion = models.TextField("Solicitud o actividad")
    contacto = models.CharField("Persona de contacto", max_length=150)
    telefono = models.CharField("Teléfono", max_length=20, blank=True, validators=[validar_telefono])
    tipo_declarado = models.CharField("Tipo de gestión", max_length=12, choices=[('', 'Sin declarar'), ('ejecucion', 'Ejecución'), ('preparacion', 'Preparación')], blank=True, default='')
    beneficiario_declarado = models.CharField("Beneficiario", max_length=8, choices=[('', 'Sin declarar'), ('otro', 'Otra persona'), ('delegado', 'Delegado')], blank=True, default='')
    junta_vecinos = models.CharField("Junta de vecinos (si corresponde)", max_length=200, blank=True)
    # Vínculo formal y opcional con el catálogo comunal (T2, S1-S2). El texto
    # anterior ``junta_vecinos`` queda como respaldo de los registros
    # históricos; los registros con vínculo guardan además la instantánea del
    # nombre de la organización con el que se ingresó. El texto manual de
    # ``contacto``/``telefono`` nunca se sobrescribe con el catálogo y el
    # teléfono de Persona (hasta 30 caracteres) no se copia: nunca se trunca
    # en silencio en el campo de 20 que usa el registro.
    organizacion = models.ForeignKey(
        "organizacion.OrganizacionComunitaria", null=True, blank=True,
        on_delete=models.PROTECT, related_name="solicitudes_comunales",
        verbose_name="organización comunal")
    contacto_persona = models.ForeignKey(
        "organizacion.Persona", null=True, blank=True, on_delete=models.PROTECT,
        related_name="contactos_de_solicitud", verbose_name="persona de contacto")
    organizacion_nombre = models.CharField(
        "Nombre de la organización comunal", max_length=150, blank=True, default="")
    fecha_limite = models.DateField("Fecha límite", db_index=True)
    dependencia = models.TextField("Dependencia externa / qué falta", blank=True)
    estado = models.CharField(max_length=16, choices=Estado.choices, default=Estado.INGRESADO)
    foto = models.ImageField(upload_to="solicitudes/%Y/%m/", blank=True,
                             validators=[validar_archivo_evidencia])
    actividad = models.OneToOneField("actividades.Actividad", null=True, blank=True,
                                    on_delete=models.PROTECT, related_name="solicitud_origen")
    revision = models.PositiveIntegerField(default=1)
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha_limite", "pk"]
        constraints = [models.CheckConstraint(
            condition=(models.Q(estado="realizado", actividad__isnull=False)
                       | (~models.Q(estado="realizado") & models.Q(actividad__isnull=True))),
            name="solicitud_realizada_con_actividad")]

    @property
    def codigo(self):
        return f"SOL-{self.pk:06d}"

    @cached_property
    def configuracion_alertas(self):
        return cargar_configuracion()

    @property
    def alerta(self):
        return clasificar(self.fecha_limite, self.estado, configuracion=self.configuracion_alertas)

    @property
    def aviso(self):
        return aviso_plazo(self.fecha_limite, self.estado, configuracion=self.configuracion_alertas)

    def clean(self):
        errores = {}
        for campo in ("descripcion", "contacto"):
            if not (getattr(self, campo) or "").strip():
                errores[campo] = "Este campo es obligatorio."
        if self.funcionario_id and self.item_id:
            persona, item = self.funcionario, self.item
            if persona.rol != Rol.FUNCIONARIO or not persona.is_active:
                errores["funcionario"] = "El responsable debe ser un Funcionario activo."
            if (not item.activo or item.cargo_id != persona.cargo_id
                    or item.delegacion_id != persona.delegacion_id):
                errores["item"] = "El ítem debe corresponder al cargo y delegación del responsable."
        # La instantánea solo se rellena si quedó vacía: es un dato histórico.
        if self.organizacion_id and not (self.organizacion_nombre or "").strip():
            self.organizacion_nombre = self.organizacion.nombre
        if errores:
            raise ValidationError(errores)


class MovimientoSolicitud(models.Model):
    solicitud = models.ForeignKey(Solicitud, on_delete=models.PROTECT, related_name="movimientos")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    detalle = models.TextField()
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada_en", "-pk"]
