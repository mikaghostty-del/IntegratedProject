"""Formularios compartidos de revisión delegada."""
from django import forms

from .models import Actividad
from .validadores import validar_archivo_evidencia


class FormularioEvidenciaComplementaria(forms.Form):
    """Adjunto privado y opcional de la constancia de un cierre (T5, S4).

    No reemplaza la evidencia principal ni participa de la aprobación: es un
    archivo extra que el dueño agrega y que el Delegado puede consultar. Las
    reglas de archivo son las mismas de la evidencia principal.
    """

    archivo = forms.FileField(
        label='Archivo (JPG, PNG o WEBP; hasta 5 MB)',
        validators=[validar_archivo_evidencia])
    descripcion = forms.CharField(
        label='Descripción (opcional)', max_length=200, required=False)


class RevisionPuntaje(forms.Form):
    # La decisión puede quedar en detalles cerrados: validar en el servidor
    # permite abrirlos con errores en lugar de bloquear el envío del navegador.
    use_required_attribute = False

    revision = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    tipo = forms.ChoiceField(label='Tipo de gestión confirmado', required=False,
                            choices=[('', 'Seleccionar'), *Actividad.TIPO_CHOICES[1:]])
    beneficiario = forms.ChoiceField(label='Atención confirmada', required=False, choices=[
        ('', 'Seleccionar'), ('otro', 'No delegada'), ('delegado', 'Delegado')])
    puntuar = forms.ChoiceField(label='Decisión de puntaje', choices=[('si', 'Puntúa'), ('no', 'No puntúa')], widget=forms.RadioSelect)
