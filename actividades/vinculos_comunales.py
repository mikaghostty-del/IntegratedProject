"""Vínculo formal y opcional con el catálogo de organizaciones comunales (T2, S1-S2).

Los identificadores llegan por POST como campos adicionales del mismo
formulario de ingreso y se validan con las mismas consultas acotadas que las
sugerencias del T1: la organización debe estar viva en la delegación del
responsable y la persona debe tener una asignación vigente en esa misma
organización. El texto manual de ``contacto``/``telefono`` sigue siendo el dato
del registro y nunca se sobrescribe con el catálogo; el nombre de la
organización se guarda como instantánea (``organizacion_nombre``) para que los
datos ya registrados no cambien si la organización se renombra después.
``Solicitud.junta_vecinos`` queda como respaldo del texto manual histórico.
"""
from django.core.exceptions import ValidationError

from organizacion.models import Persona
from organizacion.sugerencias_actividad import contactos_vigentes, organizaciones_activas

ORGANIZACION_NO_VIGENTE = "La organización comunal no está vigente en su delegación."
CONTACTO_NO_VIGENTE = "La persona de contacto no está vigente en esa organización."
CONTACTO_SIN_ORGANIZACION = "Elija también la organización de la persona de contacto."


def _vinculo_valido(delegacion_id, organizacion_id, persona_id):
    """Devuelve ``(organización, persona)`` para los ids crudos, o ``None`` sin vínculo.

    Lanza ``ValidationError`` con el error del campo del formulario que falla.
    Un vínculo parcial (persona sin organización) no es válido: la persona se
    valida contra la organización elegida, no contra toda la delegación, para
    que solo entren vigencias que la propia interfaz sugiere.
    """
    if not organizacion_id and not persona_id:
        return None
    if persona_id and not organizacion_id:
        raise ValidationError({"contacto_persona_id": [CONTACTO_SIN_ORGANIZACION]})
    organizacion = organizaciones_activas(delegacion_id).filter(pk=organizacion_id).first()
    if organizacion is None:
        raise ValidationError({"organizacion_id": [ORGANIZACION_NO_VIGENTE]})
    persona = None
    if persona_id:
        persona = contactos_vigentes(organizacion.pk).filter(pk=persona_id).first()
        if persona is None:
            raise ValidationError({"contacto_persona_id": [CONTACTO_NO_VIGENTE]})
    return organizacion, persona


def _entero(valor, campo):
    """Id crudo del mapeo de datos como entero, o ``None`` sin elección."""
    if valor is None or valor == "":
        return None
    try:
        entero = int(valor)
    except (TypeError, ValueError):
        raise ValidationError({campo: ["Escoja una opción válida. Esa opción no está entre las disponibles."]})
    if entero < 1:
        raise ValidationError({campo: ["Escoja una opción válida. Esa opción no está entre las disponibles."]})
    return entero


def sincronizar_vinculo(instancia, delegacion_id, datos):
    """Sincroniza el vínculo comunal de un registro ya guardado (T2, S1-S2).

    Un envío que no trae ninguno de los dos ids —el POST de pantallas
    anteriores a este vínculo formal— conserva el vínculo guardado y su
    instantánea sin revalidar: es historial, no una entrada nueva. Un envío
    con ids se valida con el alcance del T1 (organización viva en la
    delegación del responsable y contacto vigente en esa organización) y la
    instantánea del nombre solo se actualiza cuando la organización elegida
    cambia: el vínculo sin cambios mantiene el nombre congelado al ingreso.
    El texto manual de contacto y teléfono nunca se modifica. Devuelve
    ``True`` si el vínculo cambió y hay que persistirlo.
    """
    valor_organizacion = datos.get("organizacion_id", "")
    valor_contacto = datos.get("contacto_persona_id", "")
    if valor_organizacion in (None, "") and valor_contacto in (None, ""):
        return False
    organizacion_id = _entero(valor_organizacion, "organizacion_id")
    contacto_id = _entero(valor_contacto, "contacto_persona_id")
    resuelto = _vinculo_valido(delegacion_id, organizacion_id, contacto_id)
    if resuelto is None or (organizacion_id, contacto_id) == (
            instancia.organizacion_id, instancia.contacto_persona_id):
        # Sin elección nueva, o la misma elección: el vínculo y su nombre
        # histórico quedan como estaban.
        return False
    organizacion, contacto = resuelto
    if organizacion_id != instancia.organizacion_id:
        instancia.organizacion_nombre = organizacion.nombre
    instancia.organizacion = organizacion
    instancia.contacto_persona = contacto
    return True


def aplicar_vinculo(formulario, delegacion_id, organizacion_id, persona_id):
    """Valida los ids del POST y aplica el vínculo al ``instance`` del formulario.

    ``delegacion_id`` es la delegación del responsable del registro y llega ya
    resuelta por el formulario. Un POST sin ids no altera nada: los registros
    antiguos y los formularios que no declaran los campos siguen entrando
    igual. El teléfono y el texto de contacto no se tocan: el catálogo no
    reemplaza el dato manual. Nótese que el teléfono de ``Persona`` admite más
    caracteres (30) que los 20 del registro: por eso nunca se copia aquí, no
    se trunca en silencio.
    """
    if delegacion_id is None:
        return
    try:
        resuelto = _vinculo_valido(delegacion_id, organizacion_id, persona_id)
    except ValidationError as error:
        for campo, mensajes in error.message_dict.items():
            formulario.add_error(campo, mensajes)
        return
    if resuelto is not None:
        organizacion, persona = resuelto
        formulario.instance.organizacion = organizacion
        formulario.instance.contacto_persona = persona
        formulario.instance.organizacion_nombre = organizacion.nombre
        # Territorio canónico del catálogo (T8, S9): con organización válida el
        # valor guardado es el nombre de la delegación de la organización —que
        # ya está acotada a la delegación del responsable— y ningún texto del
        # POST lo reemplaza. Sin vínculo el campo manual se conserva tal cual.
        territorio_canonico = organizacion.delegacion.nombre
        formulario.instance.territorio = territorio_canonico
        if "territorio" in formulario.fields:
            # El ModelForm construye la instancia desde el cleaned_data después
            # de ``clean``: sin actualizarlo allí, el texto del POST pisaría el
            # valor canónico al construir la instancia.
            formulario.cleaned_data["territorio"] = territorio_canonico
