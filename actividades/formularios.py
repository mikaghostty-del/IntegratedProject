"""Formularios de Actividades."""

from django import forms

from indicadores.models import Item

from .models import Actividad
from .validadores import validar_archivo_evidencia


class FormularioActividad(forms.ModelForm):
    """Registro de una actividad con su foto de evidencia."""

    foto = forms.ImageField(
        label="Foto de evidencia", validators=[validar_archivo_evidencia])
    # Ids del catálogo comunal; opcionales y validados con el alcance del T1 (T2, S1-S2).
    # Ocultos en esta entrega: la interfaz de autocompletado visible va después.
    organizacion_id = forms.IntegerField(required=False, min_value=1, label="Organización comunal",
                                         widget=forms.HiddenInput)
    contacto_persona_id = forms.IntegerField(required=False, min_value=1, label="Persona de contacto",
                                             widget=forms.HiddenInput)

    class Meta:
        model = Actividad
        fields = ["fecha", "item", "descripcion", "accion",
                  "contacto", "telefono", "territorio", "ingresa_agenda"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}),
            "descripcion": forms.Textarea(attrs={"rows": 3}),
            "accion": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, funcionario, **kwargs):
        super().__init__(*args, **kwargs)
        # El funcionario viene de la sesión, nunca del formulario.
        self.instance.funcionario = funcionario
        # Solo se ofrecen los ítems de su cargo y su delegación.
        self.fields["item"].queryset = Item.objects.filter(
            activo=True,
            cargo_id=funcionario.cargo_id,
            delegacion_id=funcionario.delegacion_id,
        )

    def clean(self):
        datos = super().clean()
        from .vinculos_comunales import aplicar_vinculo
        aplicar_vinculo(self, self.instance.funcionario.delegacion_id,
                        datos.get("organizacion_id"), datos.get("contacto_persona_id"))
        return datos


class FormularioAsignacion(forms.ModelForm):
    """El Delegado elige destinatario; Actividad valida cargo y período."""

    # Vínculo comunal opcional (T2, S1-S2): ids crudos del POST, validados con
    # el alcance del catálogo a la delegación del destinatario.
    organizacion_id = forms.IntegerField(required=False, min_value=1, label="Organización comunal",
                                         widget=forms.HiddenInput)
    contacto_persona_id = forms.IntegerField(required=False, min_value=1, label="Persona de contacto",
                                             widget=forms.HiddenInput)

    class Meta:
        model = Actividad
        fields = ["funcionario", "item", "fecha", "descripcion", "accion"]
        widgets = {"fecha": forms.DateInput(attrs={"type": "date"}),
                   "accion": forms.Textarea(attrs={"rows": 2}),
                   "descripcion": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, delegado, **kwargs):
        from .selectores import funcionarios_asignables, items_asignables

        super().__init__(*args, **kwargs)
        self.fields["funcionario"].queryset = funcionarios_asignables(delegado)
        self.fields["item"].queryset = items_asignables(delegado)
        # Etiqueta con cargo: el select lista ítems de varios cargos de la
        # delegación y el nombre solo no basta para elegir el correcto.
        self.fields["item"].label_from_instance = (
            lambda item: f"{item.nombre} — {item.cargo.nombre}")

    def clean_funcionario(self):
        funcionario = self.cleaned_data.get("funcionario")
        if funcionario:
            from cuentas.models import ausencia_activa
            ausencia = ausencia_activa(funcionario)
            if ausencia:
                raise forms.ValidationError(
                    f"El funcionario {funcionario.get_full_name() or funcionario.email} se encuentra en período de "
                    f"ausencia justificada ({ausencia.get_motivo_display()}) hasta el {ausencia.fecha_fin.strftime('%d/%m/%Y')}. "
                    f"No es posible asignarle actividades."
                )
        return funcionario

    def clean(self):
        datos = super().clean()
        from .vinculos_comunales import aplicar_vinculo
        funcionario = datos.get("funcionario")
        if funcionario:
            aplicar_vinculo(self, funcionario.delegacion_id,
                            datos.get("organizacion_id"), datos.get("contacto_persona_id"))
        return datos


class FormularioEntrega(forms.Form):
    """Primera foto de una actividad asignada; sin campos de aprobación.

    Sin selectores de tipo ni beneficiario (S3/T3): la captura de los criterios
    se retiró y el servicio conserva los argumentos por compatibilidad.
    """

    foto = forms.ImageField(
        label="Foto de evidencia", validators=[validar_archivo_evidencia])
    # Vínculo comunal opcional (T2, S1-S2): el POST antiguo sin ids conserva
    # el vínculo guardado, que el servicio sincroniza congelando la instantánea.
    organizacion_id = forms.IntegerField(required=False, min_value=1, label="Organización comunal",
                                         widget=forms.HiddenInput)
    contacto_persona_id = forms.IntegerField(required=False, min_value=1, label="Persona de contacto",
                                             widget=forms.HiddenInput)


class FormularioCorreccionSolicitada(forms.ModelForm):
    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    foto = forms.ImageField(label='Nueva foto (opcional)', required=False, validators=[validar_archivo_evidencia])
    # Vínculo comunal opcional (T2, S1-S2): el POST antiguo sin ids conserva
    # el vínculo guardado; el servicio sincroniza los elegidos y congela la
    # instantánea mientras la organización no cambie.
    organizacion_id = forms.IntegerField(required=False, min_value=1, label="Organización comunal",
                                         widget=forms.HiddenInput)
    contacto_persona_id = forms.IntegerField(required=False, min_value=1, label="Persona de contacto",
                                             widget=forms.HiddenInput)

    class Meta:
        model = Actividad
        fields = ['descripcion', 'accion', 'contacto', 'telefono']

    def _update_errors(self, errors):
        from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
        if hasattr(errors, 'error_dict'):
            mapped = {}
            for campo, mensajes in errors.error_dict.items():
                mapped.setdefault(campo if campo in self.fields else NON_FIELD_ERRORS, []).extend(mensajes)
            errors = ValidationError(mapped)
        super()._update_errors(errors)


class FormularioCorregir(forms.Form):
    """Reenvío de la foto de una evidencia rechazada."""

    foto = forms.ImageField(
        label="Nueva foto de evidencia", validators=[validar_archivo_evidencia])