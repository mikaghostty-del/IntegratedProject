from django import forms

from .models import CategoriaOrganizacion


class CategoriaOrganizacionForm(forms.ModelForm):
    class Meta:
        model = CategoriaOrganizacion
        fields = ('nombre', 'descripcion')

    def _post_clean(self):
        # Igual que en el formulario de organizaciones: si el nombre ya falló, no
        # se revalida el modelo con el campo vacío para no duplicar el mensaje.
        if 'nombre' in self._errors:
            return
        super()._post_clean()

    def clean_nombre(self):
        nombre = self.cleaned_data['nombre']
        candidato = CategoriaOrganizacion(nombre=nombre)
        candidato.clean_fields(exclude=['clave_nombre'])
        existe = CategoriaOrganizacion.objects.filter(
            clave_nombre=candidato.clave_nombre).exclude(pk=self.instance.pk).exists()
        if existe:
            raise forms.ValidationError('Ya existe una categoría con ese nombre.')
        return nombre
