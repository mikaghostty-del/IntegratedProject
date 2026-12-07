"""Acceso estándar y validación de datos para servicios autorizados de usuarios."""

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError

from organizacion.validadores import opciones_asignables

from .contratos import CAMPOS_ESTADO, CAMPOS_USUARIO, estado_usuario
from .models import Usuario
from .validadores import normalizar_correo, normalizar_nombre


class FormularioDeAcceso(AuthenticationForm):
    username = forms.EmailField(
        label="Correo electrónico", max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "username", "autofocus": True}),
        error_messages={
            "required": "Este campo es obligatorio.",
            "invalid": "Ingrese un correo electrónico válido.",
            "max_length": "El correo electrónico no puede superar los %(limit_value)s caracteres.",
            "null_characters_not_allowed": "No se permiten caracteres nulos.",
        },
    )
    password = forms.CharField(
        label="Contraseña", strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        error_messages={
            "required": "Este campo es obligatorio.",
            "null_characters_not_allowed": "No se permiten caracteres nulos.",
        },
    )
    error_messages = {
        "invalid_login": "El correo o la contraseña no son válidos.",
        "inactive": "El correo o la contraseña no son válidos.",
    }

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class FormularioCambiarContrasena(PasswordChangeForm):
    """Keep Django's password validation and reject unrelated POST fields."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Contraseña actual"
        self.fields["new_password1"].label = "Nueva contraseña"
        self.fields["new_password2"].label = "Confirmar nueva contraseña"
        self.fields["new_password2"].help_text = "Repita exactamente la contraseña, incluidos sus espacios."

    def clean(self):
        datos = super().clean()
        if set(self.data) - (set(self.fields) | {"csrfmiddlewaretoken"}):
            self.add_error(None, "Se enviaron campos no permitidos. Recargue el formulario.")
        return datos

    def save(self, commit=True):
        raise TypeError("El cambio de contraseña requiere el servicio de cuenta propia.")


class FormularioUsuario(forms.ModelForm):
    email = forms.CharField(
        label="Correo electrónico", max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )
    contrasena1 = forms.CharField(
        label="Contraseña", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )
    contrasena2 = forms.CharField(
        label="Confirmar contraseña", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = Usuario
        fields = CAMPOS_USUARIO
        labels = {
            "first_name": "Nombres", "last_name": "Apellidos", "rol": "Rol",
            "delegacion": "Delegación", "cargo": "Cargo", "is_active": "Cuenta activa",
        }
        widgets = {
            "first_name": forms.TextInput(attrs={"autocomplete": "given-name"}),
            "last_name": forms.TextInput(attrs={"autocomplete": "family-name"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.estado_original = estado_usuario(self.instance) if self.instance.pk else None
        persistido = (Usuario.objects.filter(pk=self.instance.pk).first()
                      if not self.instance._state.adding else None)
        for nombre, activo in (("cargo", "activo"), ("delegacion", "activa")):
            campo = self.fields[nombre]
            campo.queryset = opciones_asignables(
                campo.queryset, activo, getattr(persistido, nombre + "_id", None),
            )
        self.fields["contrasena1"].help_text = (
            "Su contraseña no puede asemejarse tanto a su otra información personal. "
            "Su contraseña debe contener al menos 8 caracteres. "
            "Su contraseña no puede ser una clave utilizada comúnmente. "
            "Su contraseña no puede ser completamente numérica."
        )
        self.fields["contrasena2"].help_text = "Repita exactamente la contraseña, incluidos sus espacios."
        self.fields["is_active"].help_text = (
            "Indica si esta cuenta debe considerarse activa. "
            "Desmarque esta opción en lugar de eliminar la cuenta."
        )
        for campo in self.fields.values():
            campo.error_messages["required"] = "Este campo es obligatorio."

    @property
    def perfil_efectivo(self):
        from .grupos import CAPACIDADES, PERFILES, nombre_grupo, tiene_capacidad
        if self.instance._state.adding:
            return None
        usuario = Usuario.objects.using(self.instance._state.db).filter(pk=self.instance.pk).first()
        if not usuario:
            return None
        nombre = nombre_grupo(usuario.rol)
        miembro = usuario.groups.filter(name=nombre).exists()
        permisos = [CAPACIDADES[c] for c in PERFILES.get(usuario.rol, ())
                    if tiene_capacidad(usuario, c)]
        return nombre if miembro else None, permisos

    @property
    def perfiles_permisos(self):
        from .grupos import CAPACIDADES, PERFILES, nombre_grupo
        return [(nombre_grupo(rol), [CAPACIDADES[c] for c in capacidades])
                for rol, capacidades in PERFILES.items()]

    @property
    def advertencias_catalogos(self):
        """Informar requisitos con los querysets actuales, sin cambiar la validación."""
        advertencias = []
        if not self.fields["delegacion"].queryset.exists():
            advertencias.append(
                "No hay delegaciones disponibles. Delegado y Funcionario requieren una delegación."
            )
        if not self.fields["cargo"].queryset.exists():
            advertencias.append("No hay cargos disponibles. Funcionario requiere un cargo.")
        return advertencias

    def clean_email(self):
        return self.normalizar_campo("email", normalizar_correo)

    def clean_first_name(self):
        return self.normalizar_campo("first_name", normalizar_nombre)

    def clean_last_name(self):
        return self.normalizar_campo("last_name", normalizar_nombre)

    def normalizar_campo(self, campo, normalizador):
        try:
            return normalizador(self.cleaned_data[campo])
        except ValidationError as error:
            # clean_<campo> debe producir una lista, no un diccionario de campos.
            raise ValidationError(error.messages) from None

    def clean(self):
        datos = super().clean()
        permitidos = set(self.fields) | {"csrfmiddlewaretoken"}
        if set(self.data) - permitidos:
            self.add_error(None, "Se enviaron campos no permitidos. Recargue el formulario.")
        primera, segunda = datos.get("contrasena1", ""), datos.get("contrasena2", "")
        if primera != segunda:
            self.add_error("contrasena2", "Las contraseñas deben coincidir.")
        return datos

    def _post_clean(self):
        super()._post_clean()
        clave = self.cleaned_data.get("contrasena1")
        if clave and not self.errors:
            try:
                validate_password(clave, self.instance)
            except ValidationError as error:
                self.add_error("contrasena1", error)

    def _update_errors(self, errors):
        # Los modelos pueden señalar campos excluidos: no trasladarlos a add_error.
        if hasattr(errors, "error_dict"):
            adaptados = {}
            for campo, errores in errors.error_dict.items():
                destino = campo if campo in self.fields else NON_FIELD_ERRORS
                adaptados.setdefault(destino, []).extend(errores)
            errors = ValidationError(adaptados)
        super()._update_errors(errors)

    def save(self, commit=True):
        raise TypeError("El guardado de usuarios requiere un servicio con actor autorizado.")


class FormularioCrearUsuario(FormularioUsuario):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contrasena1"].required = True
        self.fields["contrasena2"].required = True


class FormularioEditarUsuario(FormularioUsuario):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["contrasena1"].help_text += " Deje ambos campos vacíos para conservar la contraseña."
