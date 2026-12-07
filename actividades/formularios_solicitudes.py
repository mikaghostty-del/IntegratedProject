"""Scoped forms; operational states never accept client-side approval."""
from django import forms

from cuentas.validadores import Rol
from indicadores.models import Item
from .gestion_solicitudes import MOTIVO_REPROGRAMACION_MAX
from .selectores import funcionarios_asignables, items_asignables
from .solicitudes import Solicitud
from .validadores import validar_archivo_evidencia

ESTADOS_EDITABLES = [
    (valor, etiqueta) for valor, etiqueta in Solicitud.Estado.choices
    if valor in ("ingresado", "pendiente", "en_proceso")]


class FormularioSolicitud(forms.ModelForm):
    # Vínculo comunal opcional (T2, S1-S2): ids crudos del POST, validados con
    # el alcance del catálogo a la delegación del responsable y a la
    # organización elegida. El POST antiguo sin ids entra igual. Ocultos en
    # esta entrega: la interfaz de autocompletado visible va después.
    organizacion_id = forms.IntegerField(required=False, min_value=1, label="Organización comunal",
                                         widget=forms.HiddenInput)
    contacto_persona_id = forms.IntegerField(required=False, min_value=1, label="Persona de contacto",
                                             widget=forms.HiddenInput)

    class Meta:
        model = Solicitud
        fields = ["funcionario", "item", "descripcion", "contacto", "telefono",
                  "junta_vecinos", "territorio", "origen", "area_persona", "fecha_limite", "dependencia"]
        widgets = {"fecha_limite": forms.DateInput(attrs={"type": "date"}),
                   "descripcion": forms.Textarea(attrs={"rows": 3}),
                   "dependencia": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.creador = usuario
        if usuario.rol == Rol.FUNCIONARIO:
            self.fields.pop("funcionario")
            self.instance.funcionario = usuario
            self.fields["item"].queryset = Item.objects.filter(
                activo=True, cargo_id=usuario.cargo_id, delegacion_id=usuario.delegacion_id)
        else:
            self.fields["funcionario"].queryset = funcionarios_asignables(usuario)
            self.fields["item"].queryset = items_asignables(usuario)
        if "junta_vecinos" in self.fields:
            self.fields["junta_vecinos"].help_text = "Deje vacío si no pertenece a una junta de vecinos."

    def clean(self):
        datos = super().clean()
        from .vinculos_comunales import aplicar_vinculo
        responsable = datos.get("funcionario")
        if responsable is None and self.instance.funcionario_id is not None:
            responsable = self.instance.funcionario
        aplicar_vinculo(self, getattr(responsable, "delegacion_id", None),
                        datos.get("organizacion_id"), datos.get("contacto_persona_id"))
        return datos


class FormularioCompromisoPropio(FormularioSolicitud):
    """Alta propia con foto opcional; no ofrece los datos heredados de junta."""

    foto = forms.ImageField(label="Foto opcional", required=False,
                            validators=[validar_archivo_evidencia])

    class Meta(FormularioSolicitud.Meta):
        fields = [campo for campo in FormularioSolicitud.Meta.fields if campo != "junta_vecinos"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # S23a: el teléfono de contacto es obligatorio en el compromiso propio;
        # el teléfono de la actividad conserva su regla previa (opcional).
        self.fields["telefono"].required = True
        self.fields["telefono"].error_messages["required"] = "Ingresa el teléfono de contacto."

    def clean_fecha_limite(self):
        """La fecha límite de un compromiso propio exige hoy o después.

        Reporte del usuario (T10): una fecha vencida se guardaba sin aviso;
        el límite solo tiene sentido para El Tubo hacia el futuro.
        """
        fecha = self.cleaned_data.get("fecha_limite")
        if fecha is not None:
            from django.utils import timezone
            if fecha < timezone.localdate():
                self.add_error(
                    "fecha_limite",
                    "Elija hoy o una fecha futura; un compromiso no acepta fechas vencidas.")
        return fecha

    def clean_funcionario(self):
        funcionario = self.cleaned_data.get("funcionario")
        if funcionario and self.instance.creador.rol != Rol.FUNCIONARIO:
            from cuentas.models import ausencia_activa
            ausencia = ausencia_activa(funcionario)
            if ausencia:
                raise forms.ValidationError(
                    f"El funcionario {funcionario.get_full_name() or funcionario.email} se encuentra en período de "
                    f"ausencia justificada ({ausencia.get_motivo_display()}) hasta el {ausencia.fecha_fin.strftime('%d/%m/%Y')}. "
                    f"No es posible asignarle solicitudes."
                )
        return funcionario


class FormularioEstado(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    estado = forms.ChoiceField(label="Nuevo estado", choices=ESTADOS_EDITABLES)
    nota = forms.CharField(label="Avance / dependencia externa", max_length=2000,
                           widget=forms.Textarea(attrs={"rows": 2}), required=False)


class FormularioFoto(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    foto = forms.ImageField(label="Foto del resultado", validators=[validar_archivo_evidencia])
    # Sin selectores de tipo ni beneficiario (S3/T3): las declaraciones
    # históricas guardadas no se muestran ni se exigen en el envío.

    def __init__(self, *args, solicitud=None, **kwargs):
        # ``solicitud`` se conserva en la firma por compatibilidad de llamadores.
        super().__init__(*args, **kwargs)


class FormularioRevision(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    accion = forms.ChoiceField(choices=[("aprobar", "Aprobar"), ("rechazar", "Rechazar")])
    motivo = forms.CharField(max_length=2000, required=False, widget=forms.Textarea)

    def clean(self):
        datos = super().clean()
        if datos.get("accion") == "rechazar" and not datos.get("motivo", "").strip():
            self.add_error("motivo", "El motivo del rechazo es obligatorio.")
        return datos


class FormularioReprogramacion(forms.Form):
    """Recibe únicamente una revisión, un nuevo plazo y su justificación."""

    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput(attrs={"id": "id_reprogramar_revision"}))
    fecha_limite = forms.DateField(label="Nueva fecha límite (obligatoria)", input_formats=["%Y-%m-%d"],
                                  widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
                                  help_text="Elija hoy o una fecha posterior, distinta de la actual.")
    motivo = forms.CharField(label="Motivo (obligatorio)", max_length=MOTIVO_REPROGRAMACION_MAX,
                            widget=forms.Textarea(attrs={"rows": 2}))


class FormularioReasignacion(forms.Form):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    funcionario = forms.ModelChoiceField(queryset=None, label="Nuevo responsable")
    item = forms.ModelChoiceField(queryset=None, label="Ítem de la meta")
    nota = forms.CharField(label="Motivo de la reasignación", max_length=2000,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["funcionario"].queryset = funcionarios_asignables(usuario)
        self.fields["item"].queryset = items_asignables(usuario)
        # Igual que en la asignación: distinguir ítems de cargos distintos.
        self.fields["item"].label_from_instance = (
            lambda item: f"{item.nombre} — {item.cargo.nombre}")

    def clean(self):
        datos = super().clean()
        persona, item = datos.get("funcionario"), datos.get("item")
        if persona and item and persona.cargo_id != item.cargo_id:
            self.add_error("item", "El ítem debe corresponder al cargo del nuevo responsable.")
        return datos
