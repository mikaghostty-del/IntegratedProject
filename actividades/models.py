"""Actividades registradas por los funcionarios."""

import contextlib
import os
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db import models, transaction
from django.utils.text import slugify

from cuentas.validadores import Rol
from indicadores.models import Periodo

from .validadores import validar_archivo_evidencia, validar_telefono

if TYPE_CHECKING:
    from cuentas.models import Usuario


#: Mensajes del adjunto privado de la constancia de un cierre (T5).
EVIDENCIA_COMPLEMENTARIA_SIN_CONSTANCIA = (
    "Solo la constancia de un cierre de beneficios admite evidencia complementaria.")
EVIDENCIA_COMPLEMENTARIA_SIN_DUENO = (
    "Solo el dueño Funcionario de la constancia puede adjuntar evidencia complementaria.")


class Actividad(models.Model):
    class Origen(models.TextChoices):
        """Procedencia del registro; se fija al crear y no cambia después (T4a)."""

        ACTIVIDAD = "actividad", "Actividad"
        BENEFICIO = "beneficio", "Beneficio"

    funcionario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="actividades")
    item = models.ForeignKey(
        "indicadores.Item", on_delete=models.PROTECT, related_name="actividades")
    fecha = models.DateField()
    descripcion = models.TextField()
    accion = models.TextField(blank=True)
    contacto = models.CharField(max_length=150, blank=True)
    telefono = models.CharField(max_length=20, blank=True, validators=[validar_telefono])
    # Vínculo formal y opcional con el catálogo comunal (T2, S1-S2). El texto
    # manual de ``contacto``/``telefono`` sigue siendo el dato del registro y no
    # se sobrescribe con el catálogo; ``organizacion_nombre`` congela el nombre
    # de la organización con el que se registró la actividad (instantánea
    # histórica). El teléfono de Persona admite más caracteres (30) que estos
    # 20: no se copia, nunca se trunca en silencio.
    organizacion = models.ForeignKey(
        "organizacion.OrganizacionComunitaria", null=True, blank=True,
        on_delete=models.PROTECT, related_name="actividades_comunales",
        verbose_name="organización comunal")
    contacto_persona = models.ForeignKey(
        "organizacion.Persona", null=True, blank=True, on_delete=models.PROTECT,
        related_name="contactos_de_actividad", verbose_name="persona de contacto")
    organizacion_nombre = models.CharField(
        "Nombre de la organización comunal", max_length=150, blank=True, default="")
    # Territorio opcional compartido con la solicitud futura (T8, S9): en el
    # registro normal entra con el mismo input del ingreso unificado; con una
    # organización del catálogo el servidor escribe el valor canónico
    # (``delegacion.nombre``) y sin vínculo se conserva el texto manual.
    territorio = models.CharField("Territorio", max_length=200, blank=True, default="")
    ingresa_agenda = models.BooleanField(default=False)
    # Marca de origen: una actividad normal la registra el Funcionario; la de
    # origen ``beneficio`` la sube el sistema al registrar el cierre de una
    # asignación de beneficios, con evidencia pendiente para la revisión normal
    # del Delegado (T1: S2, S3). También la usan las actividades históricas que
    # derivó la confirmación de un punto por inscripción, retirada en T1. Es
    # inmutable y, cuando vale ``beneficio``, la actividad no se edita ni se
    # elimina por el flujo normal: es la constancia de un cierre ya registrado.
    origen = models.CharField(
        "origen", max_length=9, choices=Origen.choices, default=Origen.ACTIVIDAD,
        editable=False)
    TIPO_CHOICES = [("", "Sin declarar"), ("ejecucion", "Ejecución"), ("preparacion", "Preparación")]
    BENEFICIARIO_CHOICES = [("", "Sin declarar"), ("otro", "Otra persona"), ("delegado", "Delegado")]
    tipo_declarado = models.CharField("Tipo de gestión", max_length=12, choices=TIPO_CHOICES, blank=True, default="")
    beneficiario_declarado = models.CharField("Beneficiario", max_length=8, choices=BENEFICIARIO_CHOICES, blank=True, default="")
    tipo_confirmado = models.CharField(max_length=12, choices=TIPO_CHOICES, blank=True, default="")
    beneficiario_confirmado = models.CharField(max_length=8, choices=BENEFICIARIO_CHOICES, blank=True, default="")
    puntuar = models.BooleanField(null=True, blank=True, default=None)
    revision_puntaje = models.PositiveIntegerField(default=1)
    codigo = models.CharField(max_length=20, unique=True, editable=False, blank=True)
    creada_en = models.DateTimeField(auto_now_add=True)
    asignada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, editable=False,
        on_delete=models.PROTECT, related_name="actividades_asignadas")

    class Meta:
        verbose_name = "actividad"
        verbose_name_plural = "actividades"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(origen__in=["actividad", "beneficio"]),
                name="actividad_origen_valido",
            ),
        ]

    def __str__(self):
        return self.codigo or "Actividad sin código"

    def clean(self):
        errores = {}
        if not (self.descripcion or "").strip():
            errores["descripcion"] = "La descripción es obligatoria."

        if self.funcionario_id:
            funcionario = self.funcionario
            if funcionario.rol != Rol.FUNCIONARIO:
                errores["funcionario"] = "Solo un Funcionario registra actividades."
            elif self.item_id:
                if not self.item.activo:
                    errores["item"] = "El ítem está inactivo."
                elif (self.item.cargo_id != funcionario.cargo_id
                      or self.item.delegacion_id != funcionario.delegacion_id):
                    errores["item"] = "El ítem no corresponde al cargo y delegación del funcionario."

        if (self.origen != self.Origen.BENEFICIO and self.fecha
                and not Periodo.objects.filter(
                    abierto=True, fecha_inicio__lte=self.fecha,
                    fecha_fin__gte=self.fecha).exists()):
            # Una actividad normal existe para aportar a la meta de su período.
            # La derivada de un beneficio se crea con la fecha de la entrega y el
            # punto ya lo confirmó el Delegado: si esa fecha cae fuera de todo
            # período queda como constancia y no aporta, porque
            # ``Actividad.puntuables`` exige una meta para la fecha (T4a).
            errores["fecha"] = "La fecha debe caer dentro de un período abierto."

        # La instantánea solo se rellena si quedó vacía: la copia desde la
        # solicitud y el nombre guardado al registrar son históricos (T2).
        if self.organizacion_id and not (self.organizacion_nombre or "").strip():
            self.organizacion_nombre = self.organizacion.nombre

        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        self.full_clean()
        with transaction.atomic():
            if self.pk:
                # El código y el origen se fijaron al crear: cualquier cambio
                # posterior se rechaza.
                guardada = (Actividad.objects.filter(pk=self.pk)
                            .values("codigo", "origen").first())
                if guardada:
                    if guardada["codigo"] != self.codigo:
                        raise ValidationError({"codigo": "El código no se puede modificar."})
                    if guardada["origen"] != self.origen:
                        raise ValidationError({"origen": "El origen no se puede modificar."})
                return super().save(*args, **kwargs)
            super().save(*args, **kwargs)
            # El código usa el id, que solo existe después de la primera escritura.
            self.codigo = f"ACT-{self.fecha.year}-{self.pk:06d}"
            super().save(update_fields=["codigo"])

    def delete(self, *args, **kwargs):
        """La constancia de un beneficio confirmado no se elimina (T4a, RN-20).

        Evita que el punto ya contabilizado desaparezca y deje la inscripción con
        una confirmación sin respaldo. Las bajas masivas por queryset no pasan
        por aquí; quedan fuera del flujo normal de la aplicación.
        """
        if self.origen == self.Origen.BENEFICIO:
            raise ValidationError({
                "origen": "La actividad derivada de un beneficio no se puede eliminar."})
        return super().delete(*args, **kwargs)

    @property
    def correccion_activa(self):
        return next((c for c in self.correcciones.all() if c.estado in CorreccionActividad.ESTADOS_ACTIVOS), None)

    def puede_editar(self, usuario):
        """True si el usuario es el dueño y no hay evidencia bloqueante (pendiente o aprobada).

        La actividad derivada de un beneficio nunca se edita: su constancia ya
        está aprobada y el punto ya se contabilizó (T4a, RN-20).
        """
        if self.origen == self.Origen.BENEFICIO:
            return False
        if usuario.pk != self.funcionario_id:
            return False
        try:
            evidencia = self.evidencia
        except Evidencia.DoesNotExist:
            return True
        return evidencia.estado == Evidencia.Estado.RECHAZADA

    @classmethod
    def con_vinculo_cierre(cls, queryset):
        """Anota ``_cierre_vinculado``: la actividad es la constancia de un cierre real.

        La actividad de un cierre de beneficios no tiene contacto ni teléfono del
        menor y no se inventan (T1, S1-S3). Esa ausencia solo se exime cuando la
        actividad es **la constancia** de un cierre ya registrado y el vínculo
        coincide en dueño, ítem y delegación.

        Hay dos vínculos que cuentan, con la misma exigencia: la asignación de
        cierre histórica, que exige ``cerrada_en`` (T1), y el cierre por cobertura
        del flujo por delegación (T4/T5), cuya fila
        :class:`~beneficios.models.CierreCoberturaFuncionario` une la actividad, su
        autor y el ítem, y llega por ``cierre.cobertura`` a la delegación que se
        cierra. Una actividad común, una histórica marcada como beneficio sin
        vínculo y una constancia cuyo autor se trasladó de delegación no heredan
        la exención. La condición vive aquí para que :meth:`puntuables` y
        :meth:`es_constancia_de_cierre` no puedan divergir: el adjunto privado y
        el puntaje usan exactamente la misma puerta.
        """
        from django.db.models import (BooleanField, Exists, ExpressionWrapper, F,
                                      OuterRef)

        from beneficios.models import AsignacionCierre, CierreCoberturaFuncionario

        respaldo = AsignacionCierre.objects.filter(
            actividad_id=OuterRef('pk'), cerrada_en__isnull=False,
            funcionario_id=OuterRef('funcionario_id'),
            item_id=OuterRef('item_id'),
            delegacion_id=F('funcionario__delegacion_id'))
        cobertura = CierreCoberturaFuncionario.objects.filter(
            actividad_id=OuterRef('pk'),
            funcionario_id=OuterRef('funcionario_id'),
            item_id=OuterRef('item_id'),
            cierre__cobertura__delegacion_id=F('funcionario__delegacion_id'))
        return queryset.annotate(_cierre_vinculado=ExpressionWrapper(
            Exists(respaldo) | Exists(cobertura), output_field=BooleanField()))

    def es_constancia_de_cierre(self):
        """True solo si esta actividad es la constancia de un cierre ya registrado.

        Reutiliza la misma condición de :meth:`puntuables` y es la única exención
        de contacto y teléfono en :meth:`revisar_puntaje`; también habilita el
        adjunto privado del cierre. No se amplía a las actividades históricas de
        beneficios ni a las que solo se declaran como tales: el respaldo es el
        cierre registrado —la asignación cerrada o el cierre por cobertura—, no
        el origen.
        """
        if self.origen != self.Origen.BENEFICIO or not self.pk:
            return False
        return (Actividad.con_vinculo_cierre(Actividad.objects.filter(pk=self.pk))
                .filter(_cierre_vinculado=True).exists())

    @classmethod
    def puntuables(cls, queryset):
        """Filtro común: decisión, evidencia, contacto y meta propia del período de la fecha.

        La meta que habilita el aporte es la asignación de esa persona para el ítem de la
        actividad, con un período que cubra la fecha. La plantilla del cargo (``MetaItem``)
        no puntúa por sí sola. La asignación además se compara contra el cargo y la
        delegación vigentes del funcionario en la base, igual que el resto de la API de
        asignaciones: una fila de un alcance anterior se conserva como historial y no
        vuelve a puntuar después de un traslado. Sin asignación propia no hay aporte; los
        registros, evidencias y contadores guardados no se modifican.

        La decisión favorable y la evidencia aprobada no bastan sin confirmación
        explícita de ejecución y atención no delegada (S7). El filtro no modifica
        las decisiones anteriores ni usa los campos declarados.

        El contacto y el teléfono siguen siendo obligatorios, salvo para la constancia de
        un cierre de beneficios ya registrado: esa actividad no tiene datos del menor y
        no los inventa (T1). La exención exige el vínculo real, no solo el origen.
        """
        from django.db.models import Exists, F, OuterRef
        from indicadores.models import AsignacionMetaFuncionario

        from .validadores import ATENCION_NO_DELEGADA, CONTACTO_NO_VACIO, EJECUCION

        activas = CorreccionActividad.objects.filter(actividad_id=OuterRef('pk'), estado__in=CorreccionActividad.ESTADOS_ACTIVOS)
        asignaciones = AsignacionMetaFuncionario.objects.filter(
            funcionario_id=OuterRef('funcionario_id'), item_id=OuterRef('item_id'),
            periodo__fecha_inicio__lte=OuterRef('fecha'), periodo__fecha_fin__gte=OuterRef('fecha'),
            item__cargo_id=F('funcionario__cargo_id'),
            item__delegacion_id=F('funcionario__delegacion_id'))
        contacto_normal = models.Q(contacto__regex=CONTACTO_NO_VACIO, telefono__regex=CONTACTO_NO_VACIO)
        exento_por_cierre = models.Q(origen=cls.Origen.BENEFICIO, _cierre_vinculado=True)
        return (cls.con_vinculo_cierre(queryset)
                .alias(_tiene_asignacion=Exists(asignaciones), _correccion_activa=Exists(activas))
                .filter(_tiene_asignacion=True, _correccion_activa=False, evidencia__estado=Evidencia.Estado.APROBADA,
                        puntuar=True, tipo_confirmado=EJECUCION, beneficiario_confirmado=ATENCION_NO_DELEGADA)
                .filter(contacto_normal | exento_por_cierre))

    @classmethod
    def aprobadas_de(cls, funcionario, item, periodo):
        return cls.puntuables(cls.objects.filter(
            funcionario=funcionario, item=item, fecha__gte=periodo.fecha_inicio,
            fecha__lte=periodo.fecha_fin))

    def revisar_puntaje(
        self, usuario: "Usuario", *, revision: int, tipo: str = '',
        beneficiario: str = '', puntuar: bool,
    ) -> None:
        """Delega la decisión y sus confirmaciones al servicio de revisión."""
        from .puntajes import revisar_puntaje as decidir_puntaje

        decidir_puntaje(self, usuario, revision=revision, puntuar=puntuar,
                        tipo=tipo, beneficiario=beneficiario)


def _ruta_evidencia(instance, filename):
    nombre_base = slugify(os.path.splitext(os.path.basename(filename))[0])
    ext = os.path.splitext(filename)[1].lower()
    return f"evidencias/{instance.actividad_id}_{nombre_base}{ext}"


def _ruta_evidencia_complementaria(instance, filename):
    nombre_base = slugify(os.path.splitext(os.path.basename(filename))[0])
    ext = os.path.splitext(filename)[1].lower()
    return f"evidencias/complementarias/{instance.actividad_id}_{nombre_base}{ext}"


class Evidencia(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        RECHAZADA = "rechazada", "Rechazada"

    actividad = models.OneToOneField(
        Actividad, on_delete=models.PROTECT, related_name="evidencia")
    archivo = models.ImageField(
        upload_to=_ruta_evidencia,
        validators=[validar_archivo_evidencia],
    )
    estado = models.CharField(
        max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    observacion = models.TextField(blank=True)
    validador = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="evidencias_validadas")
    validada_en = models.DateTimeField(null=True, blank=True)
    subida_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "evidencia"
        verbose_name_plural = "evidencias"

    def __str__(self):
        return f"Evidencia de {self.actividad}"

    def save(self, *args, **kwargs):
        # Ejecutar validadores (incluyendo validar_archivo_evidencia) al crear.
        if self._state.adding:
            self.full_clean()
        super().save(*args, **kwargs)

    def _verificar_delegado(self, usuario):
        """Re-lee el usuario desde la BD; exige Delegado activo de la misma delegación."""
        from django.contrib.auth.models import AnonymousUser
        from cuentas.models import Usuario as UsuarioModel

        if isinstance(usuario, AnonymousUser) or not getattr(usuario, "pk", None):
            raise PermissionDenied("Solo el Delegado activo de la delegación puede validar.")

        fresco = UsuarioModel.objects.get(pk=usuario.pk)
        delegacion_actividad = self.actividad.funcionario.delegacion_id

        if (not fresco.is_active
                or fresco.rol != Rol.DELEGADO
                or fresco.pk == self.actividad.funcionario_id
                or fresco.delegacion_id != delegacion_actividad):
            raise PermissionDenied("Solo el Delegado activo de la delegación puede validar.")

    def _resolver(self, usuario, estado, observacion, revision=None):
        from django.utils import timezone

        self._verificar_delegado(usuario)
        if not Evidencia.objects.filter(pk=self.pk, estado=self.Estado.PENDIENTE).exists():
            raise ValidationError("Esta evidencia ya fue resuelta.")
        self._verificar_periodo_abierto()
        if estado == self.Estado.RECHAZADA and not (observacion or "").strip():
            raise ValidationError("El motivo del rechazo es obligatorio.")

        cambios = {
            "estado": estado,
            "validador_id": usuario.pk,
            "validada_en": timezone.now(),
            "observacion": observacion,
        }
        with transaction.atomic():
            periodo = Periodo.objects.select_for_update().filter(abierto=True,
                fecha_inicio__lte=self.actividad.fecha, fecha_fin__gte=self.actividad.fecha).first()
            if not periodo:
                raise ValidationError('El período de esta actividad está cerrado.')
            correccion = CorreccionActividad.objects.filter(actividad_id=self.actividad_id,
                estado__in=CorreccionActividad.ESTADOS_ACTIVOS).first()
            if correccion:
                if correccion.estado != 'enviada' or revision is None or not Actividad.objects.filter(
                        pk=self.actividad_id, revision_puntaje=revision).update(
                        revision_puntaje=models.F('revision_puntaje') + 1):
                    raise ValidationError('La evidencia cambió. Recargue antes de reintentar.')
                correccion.estado = 'aprobada' if estado == self.Estado.APROBADA else 'solicitada'
                correccion.save(update_fields=['estado'])
            # La condición se evalúa al escribir: una instancia vieja no decide dos veces.
            actualizadas = Evidencia.objects.filter(
                pk=self.pk, estado=self.Estado.PENDIENTE,
            ).update(**cambios)
            if not actualizadas:
                raise ValidationError("Esta evidencia ya fue resuelta.")
            Validacion.objects.create(
                evidencia=self, verificador_id=usuario.pk,
                resultado=estado, observacion=observacion)

        for campo, valor in cambios.items():
            setattr(self, campo, valor)

    def _verificar_periodo_abierto(self):
        """Un período cerrado no admite nuevas decisiones (RN-013, CA-10)."""
        fecha = self.actividad.fecha
        if not Periodo.objects.filter(
                abierto=True, fecha_inicio__lte=fecha, fecha_fin__gte=fecha).exists():
            raise ValidationError("El período de esta actividad está cerrado.")

    def aprobar(self, usuario, *, revision=None):
        self._resolver(usuario, self.Estado.APROBADA, "", revision)

    def rechazar(self, usuario, motivo, *, revision=None):
        self._resolver(usuario, self.Estado.RECHAZADA, motivo, revision)

    def corregir(self, usuario, nuevo_archivo):
        """El dueño reenvía la evidencia cuando fue rechazada."""
        if CorreccionActividad.objects.filter(actividad_id=self.actividad_id, estado__in=CorreccionActividad.ESTADOS_ACTIVOS).exists():
            raise ValidationError('Use la corrección solicitada para reenviar.')
        if self.estado != self.Estado.RECHAZADA:
            raise ValidationError("Solo se puede corregir una evidencia rechazada.")
        if usuario.pk != self.actividad.funcionario_id:
            raise PermissionDenied("Solo el dueño de la actividad puede corregir la evidencia.")
        self.archivo = nuevo_archivo
        self.estado = self.Estado.PENDIENTE
        self.validador_id = None
        self.validada_en = None
        self.observacion = ""
        self.full_clean()
        with transaction.atomic():
            # Reclamar el estado persistido antes de escribir la foto, también en SQLite.
            from django.db.models import Exists, OuterRef
            activas = CorreccionActividad.objects.filter(actividad_id=OuterRef('actividad_id'), estado__in=CorreccionActividad.ESTADOS_ACTIVOS)
            actualizadas = Evidencia.objects.filter(
                pk=self.pk, estado=self.Estado.RECHAZADA,
            ).alias(_activa=Exists(activas)).filter(_activa=False).update(estado=self.Estado.PENDIENTE)
            if not actualizadas:
                raise ValidationError("Solo se puede corregir una evidencia rechazada.")
            self.save(update_fields=[
                "archivo", "estado", "validador_id", "validada_en", "observacion",
            ])


class EvidenciaComplementaria(models.Model):
    """Adjunto privado y opcional de la constancia de un cierre de beneficios (T5, S4).

    Es **extra**: no reemplaza la ``Evidencia`` principal, no la aprueba ni la
    modifica. La evidencia principal sigue siendo la única puerta de la revisión
    y del puntaje, así que este archivo no altera el contrato de las actividades
    comunes ni el cálculo de metas. Solo se acepta cuando la actividad es la
    constancia de un cierre real (:meth:`Actividad.es_constancia_de_cierre`) y no
    se puede editar después de subirse: es el registro de lo que el dueño adjuntó.

    El archivo se guarda bajo ``evidencias/complementarias/`` y se entrega solo al
    dueño Funcionario de la constancia y al Delegado de su delegación, igual que
    la foto de la evidencia principal. La escritura del archivo y la fila van
    juntas: si la fila falla, el archivo de este intento se borra.
    """

    actividad = models.ForeignKey(
        Actividad, on_delete=models.PROTECT,
        related_name="evidencias_complementarias", verbose_name="actividad")
    archivo = models.ImageField(
        "archivo", upload_to=_ruta_evidencia_complementaria,
        validators=[validar_archivo_evidencia])
    descripcion = models.CharField("descripción", max_length=200, blank=True)
    subida_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="evidencias_complementarias_subidas",
        verbose_name="subida por")
    subida_en = models.DateTimeField("fecha y hora", auto_now_add=True)

    class Meta:
        verbose_name = "evidencia complementaria"
        verbose_name_plural = "evidencias complementarias"
        ordering = ("subida_en", "pk")

    def __str__(self):
        return f"Evidencia complementaria de {self.actividad_id}"

    def clean(self):
        errores = {}
        if self.actividad_id and not self.actividad.es_constancia_de_cierre():
            # Una actividad histórica de beneficios, sin la asignación cerrada
            # que la respalde, no es la constancia de un cierre real.
            errores["actividad"] = EVIDENCIA_COMPLEMENTARIA_SIN_CONSTANCIA
        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError(
                "La evidencia complementaria no se puede modificar.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def puede_ver(self, usuario):
        """El dueño de la constancia y el Delegado de su delegación; nadie más."""
        rol = getattr(usuario, "rol", None)
        if rol == Rol.FUNCIONARIO:
            return self.actividad.funcionario_id == getattr(usuario, "pk", None)
        if rol == Rol.DELEGADO:
            return (self.actividad.funcionario.delegacion_id
                    == getattr(usuario, "delegacion_id", None))
        return False

    @classmethod
    def registrar(cls, usuario, actividad, archivo, descripcion=""):
        """Adjunta el archivo privado y crea su fila, con escritura compensada.

        La autorización y la validación ocurren antes de escribir el archivo: un
        intento rechazado no deja archivo ni fila. El nombre del archivo escrito
        queda como rastro y se borra si la fila falla después; nunca se toca un
        archivo que este intento no escribió.
        """
        cls._verificar_dueno(usuario, actividad)
        instancia = cls(
            actividad=actividad, archivo=archivo,
            descripcion=(descripcion or "").strip(), subida_por=usuario)
        instancia.full_clean()
        instancia.archivo.save(
            os.path.basename(getattr(archivo, "name", "") or "evidencia"),
            archivo, save=False)
        try:
            instancia.save()
        except Exception:
            cls._descartar(instancia.archivo.name)
            raise
        return instancia

    @staticmethod
    def _verificar_dueno(usuario, actividad):
        """Solo el Funcionario dueño y activo de la constancia adjunta."""
        from cuentas.models import Usuario as UsuarioModel

        if not getattr(usuario, "pk", None):
            raise PermissionDenied(EVIDENCIA_COMPLEMENTARIA_SIN_DUENO)
        fresco = UsuarioModel.objects.filter(pk=usuario.pk).first()
        if (fresco is None or not fresco.is_active
                or fresco.rol != Rol.FUNCIONARIO
                or fresco.pk != actividad.funcionario_id):
            raise PermissionDenied(EVIDENCIA_COMPLEMENTARIA_SIN_DUENO)

    @staticmethod
    def _descartar(nombre):
        """Borra el archivo que este intento escribió; el error se propaga igual."""
        if not nombre:
            return
        with contextlib.suppress(Exception):
            default_storage.delete(nombre)


class CorreccionActividad(models.Model):
    """Solicitud explícita y referencia privada a la evidencia previa."""

    class Estado(models.TextChoices):
        SOLICITADA = 'solicitada', 'Solicitada'
        ENVIADA = 'enviada', 'Enviada'
        APROBADA = 'aprobada', 'Aprobada; espera puntaje'
        RESUELTA = 'resuelta', 'Resuelta'

    ESTADOS_ACTIVOS = ('solicitada', 'enviada', 'aprobada')
    actividad = models.ForeignKey(Actividad, on_delete=models.PROTECT, related_name='correcciones')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='correcciones_solicitadas')
    motivo = models.TextField()
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.SOLICITADA)
    solicitada_en = models.DateTimeField(auto_now_add=True)
    datos_originales = models.JSONField(default=dict)
    foto_original = models.CharField(max_length=500)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['actividad'], condition=models.Q(estado__in=['solicitada', 'enviada', 'aprobada']), name='una_correccion_activa')]

    def save(self, *args, **kwargs):
        # La constancia de un beneficio confirmado no admite correcciones: el punto
        # ya se contabilizó y el Delegado no puede reabrir su edición (T4a, RN-20).
        if self.actividad_id and Actividad.objects.filter(
                pk=self.actividad_id, origen=Actividad.Origen.BENEFICIO).exists():
            raise ValidationError(
                'La actividad derivada de un beneficio no admite correcciones.')
        if self.pk:
            campos = ('actividad_id', 'actor_id', 'motivo', 'datos_originales', 'foto_original')
            previo = type(self).objects.filter(pk=self.pk).values(*campos).first()
            if previo and any(previo[campo] != getattr(self, campo) for campo in campos):
                raise ValidationError('La solicitud y su instantánea original no se pueden modificar.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Las solicitudes de corrección no se pueden eliminar.')


class VersionCorreccion(models.Model):
    correccion = models.ForeignKey(CorreccionActividad, on_delete=models.PROTECT, related_name='versiones')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    foto = models.CharField(max_length=500)
    creada_en = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError('Las versiones no se pueden modificar.')
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError('Las versiones no se pueden eliminar.')


class Validacion(models.Model):
    """Registro inmutable de cada decisión sobre una evidencia."""

    evidencia = models.ForeignKey(
        Evidencia, on_delete=models.PROTECT, related_name="validaciones")
    verificador = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="validaciones_emitidas")
    resultado = models.CharField(max_length=10)  # "aprobada" | "rechazada"
    observacion = models.TextField(blank=True)
    registrada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "validación"
        verbose_name_plural = "validaciones"

    def __str__(self):
        return f"{self.resultado} por {self.verificador} ({self.registrada_en})"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Los registros de validación no se pueden editar.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los registros de validación no se pueden eliminar.")


from .cupos import CupoDiario  # noqa: E402,F401
from .historial import CambioActividad  # noqa: E402,F401  (historial de cambios, RF-036)
from .solicitudes import Solicitud, MovimientoSolicitud  # noqa: E402,F401
