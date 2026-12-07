"""Alta de una inscripción de beneficio (S1-S3, S5, S10) y el formulario de la
asignación de cierre (T1: S1, S2).

El formulario no escribe un RUT en la inscripción: lo usa para resolver el
menor en el maestro compartido ``Persona`` y, si no existe, lo crea con su
nombre (S10, RN-24). La delegación del Delegado se fija desde su cuenta y no
puede cambiarse desde el POST (RN-17).

El correo de quien registra no se escribe: es un dato de la cuenta que inscribe
y se toma del actor en el servidor (S4). El formulario no ofrece ese campo y un
correo enviado en el POST se ignora, así el registro siempre queda con el correo
de la cuenta que hizo el alta, sea Administración, Coordinación, Delegación o el
Funcionario asignado.

El Funcionario con una asignación de cierre abierta inscribe bajo esa
asignación: la festividad y la delegación salen de ella y no se eligen en el
formulario, así que un identificador ajeno o una asignación cerrada no se
encuentran y el alta se rechaza. Administración, Coordinación y Delegación
conservan el alta directa, sin asignación de cierre.

Con el flujo por cobertura encendido esa asignación deja de existir en el alta
(S3, CA-03): el Funcionario elige un beneficio vigente para el que hoy está
habilitado —por su cargo, por persona o por ambas— y el alta queda vinculada a
su cobertura; Administración y Coordinación eligen una delegación cubierta y el
Delegado solo la suya. El cupo, la ventana, el duplicado por RUT y la cuenta que
inscribe se conservan igual que en el alta directa, y el modelo vuelve a
comprobar cobertura y membresía al guardar.

Con el flujo de cobertura encendido, el alta de la festividad pide además el
alcance del beneficio —una delegación o todas las activas— y el Delegado
habilita después los cargos y Funcionarios que pueden inscribir en su
cobertura. El formulario no escribe esas filas: entrega el alcance y los datos
a :mod:`beneficios.coberturas`, que los guarda en una sola transacción.

El cierre por cobertura (T4) tiene su propio formulario dinámico: un ítem por
cada cargo participante, acotado a los ítems activos de ese cargo y de la
delegación de la cobertura. La selección la vuelve a comprobar
:mod:`beneficios.cierre_cobertura` al cerrar.
"""

from django import forms
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import IntegrityError, transaction

from cuentas.models import Usuario
from cuentas.validadores import Rol, normalizar_nombre
from indicadores.models import Item
from organizacion.models import (Cargo, Delegacion, OrganizacionComunitaria,
                                 Persona)
from organizacion.validadores import normalizar_rut

from . import cierre_cobertura, cierres, consultas, duplicados
from .asignaciones import funcionarios_asignables
from .coberturas import SIN_ALCANCE, SIN_HABILITACIONES, TODAS
from .models import (COBERTURA_NO_CORRESPONDE, CoberturaDelegacion, Festividad,
                     Inscripcion, RangoEdad, TramoRSH)


class FormularioInscripcion(forms.ModelForm):
    """Datos del formulario original, con catálogos cerrados y RUT validado."""

    rut = forms.CharField(
        label='RUT del menor', max_length=12,
        error_messages={'required': 'El RUT es obligatorio.'},
        help_text='Se normaliza sin puntos y con guion. Si ya está en el maestro '
                  'de personas se reutiliza el registro, sin duplicarlo.')
    nombre = forms.CharField(
        label='Nombre del menor', max_length=150,
        error_messages={'required': 'El nombre es obligatorio.'},
        help_text='Solo se usa si el RUT todavía no existe en el maestro de personas.')

    class Meta:
        model = Inscripcion
        # ``correo`` no se elige: se copia de la cuenta que inscribe (S4).
        fields = ('festividad', 'delegacion', 'rango_edad', 'genero', 'folio_rsh',
                  'tramo_rsh', 'agrupacion', 'telefono')
        labels = {
            'folio_rsh': 'Folio de la cartola RSH',
            'agrupacion': 'JJ.VV. o agrupación que solicita',
        }
        help_texts = {
            'festividad': 'Solo se inscribe dentro de su ventana y con la festividad activa.',
            'agrupacion': 'Debe pertenecer a la misma delegación de la inscripción.',
            'telefono': 'Nueve dígitos, comenzando con 9.',
        }

    INDICACIONES = {
        'festividad': 'Seleccione una festividad',
        'delegacion': 'Seleccione una delegación',
        'rango_edad': 'Seleccione un rango de edad',
        'genero': 'Seleccione un género',
        'tramo_rsh': 'Seleccione un tramo',
        'agrupacion': 'Seleccione una agrupación',
    }
    PISTAS = {
        'folio_rsh': 'Ejemplo: RSH-00123',
        'telefono': 'Ejemplo: 912345678',
        'rut': 'Ejemplo: 12345678-5',
        'nombre': 'Nombre y apellidos del menor',
    }

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        # El interruptor de despliegue elige el camino del alta: encendido, el
        # Funcionario inscribe en el beneficio que lo habilita y sin asignación
        # de cierre; apagado, todo sigue como antes (S3, CA-03).
        self.flujo = consultas.flujo_delegacion_activo()
        # El modelo compara la asignación de cierre con quien registra antes de
        # guardar: la cuenta se deja puesta en la instancia desde el inicio.
        self.instance.creado_por = actor
        # El correo es un dato de la cuenta, no del formulario: se resuelve aquí
        # y se vuelve a fijar al guardar, sin leer el POST (S4).
        self.instance.correo = actor.email
        self.persona_existente = None
        # El alta rechazada deja constancia del intento (RN-01): el RUT ya
        # normalizado y la marca del duplicado quedan disponibles para la vista.
        self.rut_normalizado = ''
        self.duplicado_detectado = False
        self.fields['festividad'].queryset = (
            consultas.festividades_visibles(actor).filter(activa=True)
            if self.flujo else
            Festividad.objects.filter(activa=True).order_by('-anio', 'nombre'))
        self.fields['rango_edad'].queryset = RangoEdad.objects.filter(activo=True)
        self.fields['tramo_rsh'].queryset = TramoRSH.objects.filter(activo=True)
        self.fields['agrupacion'].queryset = OrganizacionComunitaria.objects.order_by('nombre')
        self.fields['delegacion'].queryset = (
            consultas.delegaciones_visibles(actor).filter(activa=True)
            if self.flujo else
            Delegacion.objects.filter(activa=True).order_by('nombre'))
        for nombre, indicacion in self.INDICACIONES.items():
            if nombre in self.fields:
                self.fields[nombre].empty_label = indicacion
        for nombre, pista in self.PISTAS.items():
            if nombre in self.fields:
                self.fields[nombre].widget.attrs.setdefault('placeholder', pista)
        self.fields['telefono'].error_messages['max_length'] = (
            'Ingrese un teléfono de nueve dígitos que comience con 9.')
        # Un ChoiceField muestra su opción vacía dentro de choices, no como
        # empty_label: se reemplaza por la indicación en español.
        if 'genero' in self.fields:
            self.fields['genero'].choices = [('', self.INDICACIONES['genero'])] + [
                (valor, texto) for valor, texto in Inscripcion.Genero.choices]
            self.fields['genero'].widget.attrs.setdefault('placeholder',
                                                          self.INDICACIONES['genero'])
        if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
            # La delegación responsable no se elige: es la de la cuenta que inscribe.
            self.fields.pop('delegacion')
            self.instance.delegacion = actor.delegacion
        if actor.rol == Rol.FUNCIONARIO:
            if self.flujo:
                # Flujo por cobertura: el Funcionario elige el beneficio vigente
                # que hoy lo habilita, por cargo o por persona (S3, CA-03). La
                # cobertura se vincula sola al validar y no hay cierre que elegir.
                self.fields['festividad'].queryset = Festividad.objects.filter(
                    activa=True,
                    pk__in=CoberturaDelegacion.habilitadas_para(actor).values(
                        'festividad_id'),
                ).order_by('-anio', 'nombre')
            else:
                # El asignado inscribe bajo su propia asignación de cierre abierta.
                self.fields.pop('festividad')
                abiertas = list(cierres.asignaciones_abiertas(actor))
                self.fields['cierre'] = forms.ModelChoiceField(
                    queryset=cierres.asignaciones_abiertas(actor),
                    label='Asignación de cierre',
                    empty_label=None if len(abiertas) == 1 else 'Seleccione una asignación',
                    error_messages={
                        'required': 'Seleccione su asignación de cierre abierta.',
                        'invalid_choice': 'Seleccione una de sus asignaciones de '
                                          'cierre abiertas.',
                    })
                if len(abiertas) == 1:
                    self.fields['cierre'].initial = abiertas[0].pk
        # El orden sigue los tres bloques de la pantalla (S4): contexto y
        # origen, datos del menor y cartola RSH.
        self.order_fields([campo for campo in (
            'cierre', 'festividad', 'delegacion', 'agrupacion', 'telefono', 'rut',
            'nombre', 'genero', 'rango_edad', 'folio_rsh', 'tramo_rsh')
            if campo in self.fields])

    def clean_rut(self):
        try:
            self.rut_normalizado = normalizar_rut(self.cleaned_data['rut'])
        except ValidationError as error:
            raise forms.ValidationError(error.messages) from None
        return self.rut_normalizado

    def clean_nombre(self):
        try:
            return normalizar_nombre(self.cleaned_data['nombre'])
        except ValidationError as error:
            raise forms.ValidationError(error.messages) from None

    def clean(self):
        datos = super().clean()
        cierre = datos.get('cierre')
        if cierre is not None:
            # La festividad y la delegación se derivan de la asignación elegida;
            # el servicio vuelve a comprobarlo con la asignación bloqueada.
            self.instance.asignacion_cierre = cierre
            self.instance.festividad = cierre.festividad
            self.instance.delegacion = cierre.delegacion
        elif self.flujo:
            # Flujo por cobertura: la fila que vincula el alta con el beneficio
            # sale del par festividad×delegación, no se elige (S3, CA-03).
            self._vincular_cobertura(datos)
        rut = datos.get('rut')
        festividad = datos.get('festividad')
        if festividad is None and self.instance.festividad_id:
            # El asignado no elige la festividad: se lee de su asignación.
            festividad = self.instance.festividad
        if rut and festividad:
            self.persona_existente = Persona.buscar_por_rut(rut)
            if duplicados.inscripcion_de(festividad, self.persona_existente) is not None:
                self.duplicado_detectado = True
                self.add_error('rut', 'RUT ya ingresado.')
        return datos

    def _vincular_cobertura(self, datos):
        """Vincula el alta con la cobertura explícita del beneficio (S3, CA-03).

        La cobertura no es una opción del formulario: se resuelve por el par
        festividad×delegación del alta y un beneficio que no cubre esa delegación
        se rechaza aquí. El modelo vuelve a comprobar la correspondencia y la
        membresía del autor al guardar, con la festividad ya bloqueada, así que un
        POST por URL directa no puede elegir otra cobertura.
        """
        festividad = datos.get('festividad')
        if festividad is None and self.instance.festividad_id:
            festividad = self.instance.festividad
        delegacion = datos.get('delegacion')
        if delegacion is None and self.instance.delegacion_id:
            delegacion = self.instance.delegacion
        if festividad is None or delegacion is None:
            return
        cobertura = CoberturaDelegacion.objects.filter(
            festividad=festividad, delegacion=delegacion).first()
        if cobertura is None:
            self.instance.cobertura = None
            self.add_error(
                'festividad' if 'festividad' in self.fields else None,
                COBERTURA_NO_CORRESPONDE)
            return
        self.instance.cobertura = cobertura

    def add_error(self, field, error):
        """Un error del modelo sobre un campo que no se elige se informa general.

        El asignado no elige festividad ni delegación —salen de su asignación de
        cierre—, pero el modelo puede rechazar la festividad (ventana) o la
        delegación. El mensaje se muestra como error del formulario en vez de
        romper el render de un campo que no existe en la pantalla.
        """
        if not isinstance(error, ValidationError):
            error = ValidationError(error)
        if hasattr(error, 'error_dict'):
            remapeado = {}
            for campo, mensajes in error.error_dict.items():
                clave = (campo if campo == NON_FIELD_ERRORS or campo in self.fields
                         else NON_FIELD_ERRORS)
                remapeado.setdefault(clave, []).extend(mensajes)
            error = ValidationError(remapeado)
            field = None
        return super().add_error(field, error)

    def guardar(self, *, actor):
        """Crea o reutiliza la persona y registra la inscripción en una transacción."""
        datos = self.cleaned_data
        with transaction.atomic():
            persona = Persona.buscar_por_rut(datos['rut'])
            if persona is None:
                try:
                    with transaction.atomic():
                        persona = Persona(rut=datos['rut'], nombre=datos['nombre'])
                        persona.save(actor=actor)
                except (IntegrityError, ValidationError):
                    # Otra alta simultánea del mismo RUT: se reutiliza la que ganó.
                    persona = Persona.buscar_por_rut(datos['rut'])
                    if persona is None:
                        raise
            inscripcion = self.instance
            inscripcion.persona = persona
            if actor.rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
                inscripcion.delegacion = actor.delegacion
            if 'cierre' in datos:
                inscripcion.asignacion_cierre = datos['cierre']
            inscripcion.creado_por = actor
            # El correo registrado es siempre el de la cuenta que inscribe: el
            # POST no puede cambiarlo ni aportarlo (S4).
            inscripcion.correo = actor.email
            inscripcion.save()
            return inscripcion


class FormularioFestividad(forms.ModelForm):
    """Alta de la festividad que define el beneficio (REQ-02, RN-05 a RN-07).

    Las reglas de ventana, evento y cupo ya viven en ``Festividad.clean``; el
    formulario solo traduce los mensajes y ordena los campos de la pantalla.

    Con ``con_alcance`` —el flujo de cobertura encendido— el alta pide además a
    qué delegaciones aplica el beneficio (S1). El alcance no es un campo del
    modelo: el formulario lo entrega con :meth:`alcance_efectivo` y
    :meth:`datos_del_alta` para que ``coberturas.crear_festividad`` escriba la
    festividad y sus filas de cobertura en una sola transacción.
    """

    #: Campos de la festividad que viajan al servicio del alta.
    CAMPOS_DEL_ALTA = ('nombre', 'anio', 'fecha_evento', 'apertura_inscripcion',
                       'cierre_inscripcion', 'cupo', 'activa')
    #: Rechazo de un alcance que no está en las opciones de la cuenta.
    ALCANCE_INVALIDO = 'Seleccione una delegación activa a su alcance.'

    class Meta:
        model = Festividad
        fields = ('nombre', 'anio', 'fecha_evento', 'apertura_inscripcion',
                  'cierre_inscripcion', 'cupo', 'activa')
        widgets = {
            'fecha_evento': forms.DateInput(attrs={'type': 'date'},
                                            format='%Y-%m-%d'),
            'apertura_inscripcion': forms.DateInput(attrs={'type': 'date'},
                                                    format='%Y-%m-%d'),
            'cierre_inscripcion': forms.DateInput(attrs={'type': 'date'},
                                                  format='%Y-%m-%d'),
        }
        error_messages = {
            'nombre': {'required': 'El nombre de la festividad es obligatorio.'},
            'anio': {'required': 'El año de la festividad es obligatorio.'},
            'fecha_evento': {'required': 'La fecha del evento es obligatoria.'},
            'apertura_inscripcion': {
                'required': 'La apertura de inscripción es obligatoria.'},
            'cierre_inscripcion': {
                'required': 'El cierre de inscripción es obligatorio.'},
        }

    def __init__(self, *args, actor=None, con_alcance=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        # Sin el flujo encendido el formulario es el de siempre: el alcance no
        # se pide y el alta conserva su camino histórico.
        if con_alcance and actor is not None:
            self.fields['alcance'] = self._campo_alcance(actor)

    def _campo_alcance(self, actor):
        """Opciones del alcance que la cuenta puede elegir, sin ampliarlas.

        Administración y Coordinación eligen una delegación activa o todas; el
        Delegado solo la suya, que llega seleccionada y no puede cambiarse. Un
        identificador ajeno no está entre las opciones y el POST se rechaza.
        """
        delegaciones = Delegacion.objects.filter(activa=True).order_by('nombre')
        opciones = []
        if actor.rol in (Rol.ADMINISTRADOR, Rol.COORDINADOR):
            opciones.append((TODAS, 'Todas las delegaciones activas'))
        else:
            delegaciones = delegaciones.filter(pk=actor.delegacion_id)
        opciones.extend(
            (str(delegacion.pk), delegacion.nombre) for delegacion in delegaciones)
        return forms.ChoiceField(
            label='Alcance del beneficio',
            choices=[('', 'Seleccione el alcance')] + opciones,
            initial=str(actor.delegacion_id) if actor.rol == Rol.DELEGADO else '',
            help_text=('Una delegación o todas las activas: «todas» cubre las '
                       'delegaciones que existan al crear el beneficio.'),
            error_messages={'required': SIN_ALCANCE,
                            'invalid_choice': self.ALCANCE_INVALIDO})

    def clean_alcance(self):
        """Alcance normalizado: ``TODAS`` o el identificador de la delegación."""
        valor = self.cleaned_data['alcance']
        return TODAS if valor == TODAS else int(valor)

    def alcance_efectivo(self):
        """Alcance ya validado que se entrega al servicio del alta."""
        return self.cleaned_data['alcance']

    def datos_del_alta(self):
        """Datos de la festividad para ``coberturas.crear_festividad``."""
        return {campo: self.cleaned_data[campo]
                for campo in self.CAMPOS_DEL_ALTA}


class FormularioHabilitacion(forms.Form):
    """Habilitación de la inscripción por cargo, por persona o por ambas (S2).

    El Delegado elige la cobertura de su delegación y suma fuentes de
    autorización: un cargo alcanza a sus Funcionarios activos de esa delegación y
    una persona se habilita una a una. Las dos fuentes se aceptan juntas porque
    la autorización efectiva es su unión; el servicio comprueba de nuevo el
    alcance y el modelo rechaza las filas repetidas, así que un POST por URL
    directa no puede habilitar fuera de la cobertura ni escribir a medias.
    """

    cobertura = forms.ModelChoiceField(
        queryset=CoberturaDelegacion.objects.none(),
        label='Beneficio y delegación',
        empty_label='Seleccione un beneficio',
        error_messages={
            'required': 'Seleccione el beneficio a habilitar.',
            'invalid_choice': 'Seleccione un beneficio con cobertura en su '
                              'delegación.',
        })
    cargos = forms.ModelMultipleChoiceField(
        queryset=Cargo.objects.none(), label='Cargos habilitados', required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text='Incluye a los funcionarios activos del cargo.',
        error_messages={'invalid_choice': 'Seleccione cargos activos.'})
    funcionarios = forms.ModelMultipleChoiceField(
        queryset=Usuario.objects.none(), label='Funcionarios habilitados',
        required=False, widget=forms.CheckboxSelectMultiple,
        help_text='Habilita a la persona, sin importar su cargo.',
        error_messages={
            'invalid_choice': 'Seleccione Funcionarios activos de su delegación.',
        })

    def __init__(self, *args, actor, coberturas, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        # Solo las coberturas de su delegación: el POST por URL directa con otra
        # no encuentra elección y la vista responde 403.
        self.fields['cobertura'].queryset = coberturas
        self.fields['cargos'].queryset = (
            Cargo.objects.filter(activo=True).order_by('nombre', 'pk'))
        self.fields['funcionarios'].queryset = (
            Usuario.objects.filter(
                is_active=True, rol=Rol.FUNCIONARIO,
                delegacion_id=actor.delegacion_id)
            .order_by('first_name', 'last_name', 'pk'))

    def clean(self):
        datos = super().clean()
        if not datos.get('cargos') and not datos.get('funcionarios'):
            raise forms.ValidationError(SIN_HABILITACIONES)
        return datos


class FormularioCierreCobertura(forms.Form):
    """Confirmación del cierre con un ítem por cargo participante (S4, S6).

    El Delegado no elige la cobertura ni al autor: la primera llega de la
    pantalla y los autores salen de las inscripciones registradas en ella. Los
    campos se construyen por cargo —``item_<cargo>``— y solo ofrecen ítems
    activos de ese cargo y de la delegación de la cobertura. El servicio vuelve
    a comprobar la selección y el alcance, así que un POST por URL directa no
    puede cerrar otra cobertura ni usar un ítem incompatible.
    """

    cobertura = forms.ModelChoiceField(
        queryset=CoberturaDelegacion.objects.none(),
        widget=forms.HiddenInput,
        error_messages={
            'required': 'Seleccione el beneficio a cerrar.',
            'invalid_choice': 'Seleccione un beneficio con cobertura en su '
                              'delegación.',
        })

    def __init__(self, *args, cobertura, **kwargs):
        super().__init__(*args, **kwargs)
        self.cobertura = cobertura
        self.cargos = []
        if cobertura is None:
            return
        self.fields['cobertura'].queryset = CoberturaDelegacion.objects.filter(
            pk=cobertura.pk)
        self.fields['cobertura'].initial = cobertura.pk
        for cargo in cierre_cobertura.cargos_participantes(cobertura):
            nombre = f'item_{cargo.pk}'
            self.fields[nombre] = forms.ModelChoiceField(
                queryset=cierre_cobertura.items_compatibles(cobertura, cargo),
                label=f'Ítem para {cargo.nombre}',
                empty_label='Seleccione un ítem',
                help_text='El ítem con el que se crea la actividad de este cargo.',
                error_messages={
                    'required': cierre_cobertura.SIN_ITEM_PARA_CARGO,
                    'invalid_choice': cierre_cobertura.ITEM_NO_CORRESPONDE,
                })
            self.cargos.append(cargo)

    def campo_item(self, cargo):
        """Campo de ítem de un cargo, para la plantilla."""
        return self[f'item_{cargo.pk}']

    def items_efectivos(self):
        """Selección validada ``{cargo_id: ítem}`` para el servicio del cierre."""
        return {
            cargo.pk: self.cleaned_data[f'item_{cargo.pk}']
            for cargo in self.cargos
            if self.cleaned_data.get(f'item_{cargo.pk}') is not None
        }


class FormularioAsignacion(forms.Form):
    """Asignación de la inscripción a un Funcionario de la misma delegación (RN-18)."""

    funcionario = forms.ModelChoiceField(
        queryset=Usuario.objects.none(), label='Funcionario asignado',
        empty_label='Seleccione un funcionario',
        error_messages={
            'required': 'Seleccione un funcionario de su delegación.',
            'invalid_choice': 'Seleccione un Funcionario activo de su delegación.',
        })

    def __init__(self, *args, inscripcion, **kwargs):
        super().__init__(*args, **kwargs)
        self.inscripcion = inscripcion
        # Solo se ofrecen los destinatarios válidos: el POST por URL directa con
        # otro usuario no encuentra elección y se rechaza en el servidor.
        self.fields['funcionario'].queryset = funcionarios_asignables(
            inscripcion.delegacion)
        if inscripcion.funcionario_asignado_id:
            self.fields['funcionario'].initial = inscripcion.funcionario_asignado_id


class FormularioAsignacionCierre(forms.Form):
    """Asignación de cierre del Delegado: festividad, cargo, Funcionario e ítem (S1).

    El cargo es la plantilla que acota los destinatarios y el Funcionario es una
    persona explícita. Los catálogos se acotan a la delegación del Delegado; la
    relación entre cargo, Funcionario e ítem la valida el modelo una sola vez
    (``AsignacionCierre.clean``), así el POST por URL directa no puede aceptar una
    combinación que la pantalla no ofrece.
    """

    festividad = forms.ModelChoiceField(
        queryset=Festividad.objects.none(), label='Festividad',
        empty_label='Seleccione una festividad',
        error_messages={
            'required': 'Seleccione la festividad del cierre.',
            'invalid_choice': 'Seleccione una festividad activa.',
        })
    cargo = forms.ModelChoiceField(
        queryset=Cargo.objects.none(), label='Cargo (plantilla)',
        empty_label='Seleccione un cargo',
        error_messages={
            'required': 'Seleccione el cargo del cierre.',
            'invalid_choice': 'Seleccione un cargo activo.',
        })
    funcionario = forms.ModelChoiceField(
        queryset=Usuario.objects.none(), label='Funcionario asignado',
        empty_label='Seleccione un funcionario',
        error_messages={
            'required': 'Seleccione el Funcionario que registra a los menores.',
            'invalid_choice': 'Seleccione un Funcionario activo de su delegación.',
        })
    item = forms.ModelChoiceField(
        queryset=Item.objects.none(), label='Ítem del cierre',
        empty_label='Seleccione un ítem',
        error_messages={
            'required': 'Seleccione el ítem con el que se crea la actividad.',
            'invalid_choice': 'Seleccione un ítem activo de su delegación.',
        })

    INDICACIONES = {
        'festividad': 'Seleccione una festividad',
        'delegacion': 'Seleccione una delegación',
        'rango_edad': 'Seleccione un rango de edad',
        'genero': 'Seleccione un género',
        'tramo_rsh': 'Seleccione un tramo',
        'agrupacion': 'Seleccione una agrupación',
    }
    PISTAS = {
        'folio_rsh': 'Ejemplo: RSH-00123',
        'telefono': 'Ejemplo: 912345678',
        'rut': 'Ejemplo: 12345678-5',
        'nombre': 'Nombre y apellidos del menor',
    }

    def __init__(self, *args, actor, **kwargs):
        super().__init__(*args, **kwargs)
        self.actor = actor
        self.fields['festividad'].queryset = (
            Festividad.objects.filter(activa=True).order_by('-anio', 'nombre'))
        self.fields['cargo'].queryset = (
            Cargo.objects.filter(activo=True).order_by('nombre', 'pk'))
        # Solo los destinatarios válidos: el POST por URL directa con otra cuenta
        # no encuentra elección y se rechaza, igual que la asignación de fila.
        self.fields['funcionario'].queryset = (
            Usuario.objects.filter(
                is_active=True, rol=Rol.FUNCIONARIO,
                delegacion_id=actor.delegacion_id)
            .order_by('first_name', 'last_name', 'pk'))
        self.fields['item'].queryset = (
            Item.objects.filter(
                activo=True, delegacion_id=actor.delegacion_id)
            .order_by('nombre', 'pk'))
