from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q

from cuentas.validadores import normalizar_nombre
from .models import (
    AsignacionDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
)
from .personas import persona_por_rut
from .validadores import normalizar_rut

# Campos de fecha que se muestran con el selector nativo del navegador.
CAMPOS_FECHA = ('fecha_inicio', 'fecha_termino_prevista', 'respaldo_fecha')


class OrganizacionComunitariaForm(forms.ModelForm):
    class Meta:
        model = OrganizacionComunitaria
        fields = ('nombre', 'delegacion', 'categoria', 'domicilio_legal', 'socios_activos', 'socios_detalle',
                  'fecha_constitucion', 'numero_registro_pj', 'fecha_inscripcion', 'registro_directorio')
        widgets = {
            'fecha_constitucion': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
            'fecha_inscripcion': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
        }

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        categorias = CategoriaOrganizacion.objects.filter(activa=True)
        if self.instance.pk and self.instance.categoria_id:
            categorias = CategoriaOrganizacion.objects.filter(
                Q(activa=True) | Q(pk=self.instance.categoria_id))
        self.fields['categoria'].queryset = categorias
        # Obligatoria solo para altas nuevas (S3): editar un registro antiguo sin
        # categoría debe seguir siendo posible.
        self.fields['categoria'].required = self.instance.pk is None
        if actor.rol in ('Delegado', 'Funcionario'):
            self.fields.pop('delegacion')
        else:
            self.fields['delegacion'].queryset = Delegacion.objects.filter(activa=True)

    def _post_clean(self):
        # Si el nombre ya falló (duplicado o vacío) no se revalida el modelo: la
        # instancia quedaría sin nombre y `clean_fields` agregaría un segundo
        # mensaje de "obligatorio" que confunde al usuario.
        if 'nombre' in self._errors:
            return
        super()._post_clean()

    def clean_nombre(self):
        nombre = self.cleaned_data['nombre']
        candidato = OrganizacionComunitaria(nombre=nombre)
        candidato.clean_fields(exclude=['delegacion'])
        if OrganizacionComunitaria.objects.filter(clave_nombre=candidato.clave_nombre).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Ya existe una organización con ese nombre.')
        return nombre


class AsignacionDirectivaForm(forms.ModelForm):
    """Alta de una asignación de directiva o de un contacto (S2, S4, S5, S7).

    El RUT identifica a la persona: si ya existe se reutiliza el registro y su
    contacto compartido, sin fusionar personas por nombre (S1, L6, L9). Las
    fechas son opcionales porque una fecha desconocida debe poder quedar sin
    completar (S5).
    """

    rut = forms.CharField(
        label='RUT', max_length=12, error_messages={'required': 'El RUT es obligatorio.'},
        help_text='Si el RUT ya está registrado se reutiliza la persona y su contacto '
                  'es compartido por todas sus organizaciones.')
    nombre = forms.CharField(label='Nombre', max_length=150)
    telefono = forms.CharField(label='Teléfono', max_length=30, required=False)
    email = forms.EmailField(label='Email', required=False)
    es_contacto = forms.BooleanField(
        label='Registrar como contacto sin cargo', required=False,
        help_text='La persona no integra la directiva; queda solo como contacto.')

    class Meta:
        model = AsignacionDirectiva
        fields = ('cargo', 'tipo', 'fecha_inicio', 'fecha_termino_prevista',
                  'respaldo_fecha', 'respaldo_referencia')
        widgets = {campo: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
                   for campo in CAMPOS_FECHA}
        help_texts = {
            'fecha_inicio': 'Puede quedar sin completar si no se conoce.',
            'fecha_termino_prevista': 'Puede quedar sin completar; la ficha avisa 30 días antes.',
            'respaldo_referencia': 'Acta, certificado o documento que acredita la directiva.',
        }

    def __init__(self, *args, organizacion, **kwargs):
        super().__init__(*args, **kwargs)
        self.organizacion = organizacion
        self.instance.organizacion = organizacion
        self.persona_existente = None
        # El cargo y el tipo se informan juntos solo cuando la persona integra la directiva.
        self.fields['cargo'].required = False
        self.fields['tipo'].required = False

    def clean_rut(self):
        try:
            return normalizar_rut(self.cleaned_data['rut'])
        except ValidationError as error:
            raise forms.ValidationError(error.messages) from None

    def clean_nombre(self):
        try:
            return normalizar_nombre(self.cleaned_data['nombre'])
        except ValidationError as error:
            raise forms.ValidationError(error.messages) from None

    def clean(self):
        datos = super().clean()
        if datos.get('es_contacto'):
            # Se rechaza cualquier cargo o tipo informado: descartarlo en silencio
            # guardaría un contacto con datos que la persona sí envió (S4).
            if datos.get('cargo') or datos.get('tipo'):
                self.add_error(
                    'es_contacto',
                    'Un contacto sin cargo no puede tener cargo ni tipo: deje el cargo vacío.')
            else:
                datos['cargo'] = ''
                datos['tipo'] = ''
        rut = datos.get('rut')
        if rut:
            self.persona_existente = persona_por_rut(rut)
            if self.persona_existente is None and not (datos.get('telefono')
                                                       or datos.get('email')):
                self.add_error('telefono', 'Indique al menos un contacto: teléfono o email.')
        return datos

    def guardar(self, *, actor=None):
        """Crea la persona nueva y la asignación reutilizando el RUT existente (S1, L6).

        Se ejecuta dentro de la transacción y los bloqueos que abre la vista, de
        modo que el registro y su auditoría se confirman o se descartan juntos.
        """
        datos = self.cleaned_data
        persona = persona_por_rut(datos['rut'], bloqueo=True)
        reutilizada = persona is not None
        if persona is None:
            persona = Persona(rut=datos['rut'], nombre=datos['nombre'],
                              telefono=datos.get('telefono') or '',
                              email=datos.get('email') or '')
            persona.save(actor=actor)
        asignacion = self.instance
        asignacion.persona = persona
        asignacion.organizacion = self.organizacion
        asignacion.save(actor=actor)
        return persona, asignacion, reutilizada


class AsignacionDirectivaEdicionForm(forms.ModelForm):
    """Edición de una asignación abierta: cargo, fechas y respaldo (S2, S5, S7).

    El contacto de la persona es compartido y se edita por separado, para no
    duplicar datos personales entre organizaciones (S9, L6).
    """

    class Meta:
        model = AsignacionDirectiva
        fields = ('cargo', 'tipo', 'fecha_inicio', 'fecha_termino_prevista',
                  'respaldo_fecha', 'respaldo_referencia')
        widgets = {campo: forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'})
                   for campo in CAMPOS_FECHA}
        help_texts = {
            'fecha_inicio': 'Puede quedar sin completar si no se conoce.',
            'fecha_termino_prevista': 'Puede quedar sin completar; la ficha avisa 30 días antes.',
            'respaldo_referencia': 'Acta, certificado o documento que acredita la directiva.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.es_contacto:
            # Un contacto registrado no se convierte en directiva: eso sería un reemplazo.
            self.fields.pop('cargo')
            self.fields.pop('tipo')
        else:
            self.fields['cargo'].required = True
            self.fields['tipo'].required = True

    def save(self, *, actor=None):
        asignacion = super().save(commit=False)
        asignacion.save(actor=actor)
        return asignacion


class PersonaForm(forms.ModelForm):
    """Datos de la persona y su contacto compartido (S1, S4, S9).

    El RUT es obligatorio al registrar una persona nueva; una persona preservada
    de la directiva anterior puede completarlo después de forma opcional.
    """

    class Meta:
        model = Persona
        fields = ('rut', 'nombre', 'telefono', 'email')
        help_texts = {
            'rut': 'Obligatorio para personas nuevas; puede completarse después.',
            'telefono': 'El contacto se comparte con todas las organizaciones vinculadas.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['rut'].required = self.instance.pk is None

    def clean(self):
        datos = super().clean()
        if not (datos.get('telefono') or datos.get('email')):
            self.add_error('telefono', 'Indique al menos un contacto: teléfono o email.')
        return datos

    def save(self, *, actor=None):
        persona = super().save(commit=False)
        persona.save(actor=actor)
        return persona
