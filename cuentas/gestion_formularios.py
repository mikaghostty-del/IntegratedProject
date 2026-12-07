"""Formulario reducido: normalización y contraseñas del formulario existente."""
from .formularios import FormularioUsuario
from .gestion_permisos import AMBITOS


class FormularioGestionUsuario(FormularioUsuario):
    def __init__(self, *args, actor, ambito, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.rol = AMBITOS[ambito][1]
        self.fields.pop("rol")
        self.fields.pop("is_active")
        if ambito == "funcionarios":
            self.instance.delegacion_id = actor.delegacion_id
            self.fields.pop("delegacion")
        if not self.instance.pk:
            self.fields["contrasena1"].required = True
            self.fields["contrasena2"].required = True
        else:
            self.fields["contrasena1"].help_text += " Deje ambos campos vacíos para conservar la contraseña."

    @property
    def advertencias_catalogos(self):
        return []
