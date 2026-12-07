"""Ingreso histórico por fecha y límite HTTP para actividades realizadas."""
from typing import Any

from django import forms
from django.core.exceptions import ValidationError

from .calendario import fecha_minima, hoy_local, validar_carga_original

from .formularios import FormularioActividad
from .formularios_solicitudes import FormularioSolicitud

FECHA_REQUERIDA = "Ingrese una fecha."
FECHA_INVALIDA = "Ingrese una fecha válida."
JUNTA_NO_ACEPTADA = "El ingreso actual no acepta Junta de vecinos: si corresponde, elija la organización comunal del catálogo."


class FormularioIngreso(forms.Form):
    solo_realizada = False
    def __init__(self, *args, funcionario, **kwargs):
        super().__init__(*args, **kwargs)
        self.funcionario = funcionario
        self.hoy = hoy_local()
        actividad = FormularioActividad(funcionario=funcionario)
        solicitud = FormularioSolicitud(usuario=funcionario)
        self.fields = actividad.fields
        self.fields["foto"].required = False
        # Calendario nativo previo (S7): el navegador elige la fecha y el
        # mínimo semanal; el servidor sigue siendo quien decide el plazo.
        self.fields["fecha"].initial = self.hoy
        self.fields["fecha"].widget.format = "%Y-%m-%d"
        self.fields["fecha"].widget.attrs["min"] = fecha_minima(self.hoy).isoformat()
        # Errores en español sin tocar los formularios canónicos.
        self.fields["fecha"].error_messages.update(
            {"required": FECHA_REQUERIDA, "invalid": FECHA_INVALIDA})
        # Marca del flujo visible actual: los botones de guardado. Los POST
        # históricos (``fecha`` ISO sin botones y la ruta antigua) no la llevan
        # y conservan su contrato, incluida la junta (compatibilidad práctica).
        self.flujo_guardado_nuevo = (self.is_bound and "accion_guardado" in self.data)
        self.fields["junta_vecinos"] = solicitud.fields["junta_vecinos"]
        self.fields["dependencia"] = solicitud.fields["dependencia"]
        # Territorio compartido (T8, S9): el mismo input sirve para la actividad
        # realizada y la solicitud futura; solo el resto de los datos municipales
        # queda reservado al futuro.
        self.fields["territorio"] = solicitud.fields["territorio"]
        self.fields["territorio"].help_text = (
            "Opcional. Con una organización comunal del catálogo se completa con su territorio.")
        for campo in ("origen", "area_persona"):
            self.fields[campo] = solicitud.fields[campo]
            self.fields[campo].help_text = "Opcional. Solo para solicitudes futuras."
        # Los datos municipales no alteran el contrato previo de actividades realizadas.
        try:
            fecha_ingresada = self.fields["fecha"].to_python(self.data.get("fecha")) if self.is_bound else None
        except ValidationError:
            fecha_ingresada = None
        if fecha_ingresada and fecha_ingresada <= self.hoy:
            for campo in ("origen", "area_persona"):
                self.fields[campo].disabled = True
        self.fields["accion"].label = "Acción / avance"
        self.fields["ingresa_agenda"].label = "Mostrar la actividad realizada en agenda"
        self.fields["foto"].help_text = "Opcional. JPG, PNG o WEBP, hasta 5 MB. Requiere revisión del delegado."
        self.fields["fecha"].help_text = "Semana de lunes a domingo: cargue hasta el lunes siguiente inclusive, incluso feriados. Una fecha posterior a hoy: solicitud en el Tubo."
        self.fields["contacto"].help_text = "Obligatorio para una solicitud futura."
        self.fields["junta_vecinos"].help_text = "Solo para solicitudes futuras, si corresponde."
        self.fields["dependencia"].help_text = "Solo para solicitudes futuras; indique qué falta."
        self.order_fields(["fecha", "descripcion", "accion", "contacto", "telefono",
                           "item", "ingresa_agenda", "junta_vecinos", "dependencia", "foto"])

    def grupos(self):
        for titulo, nombres in (
            ("Fecha y actividad", ("fecha", "descripcion", "accion")),
            ("Contacto", ("contacto", "telefono")),
            ("Territorio", ("territorio",)),
            ("Ítem y agenda", ("item", "junta_vecinos", "dependencia")),
            ("Solicitud futura", ("origen", "area_persona")),
            ("Evidencia", ("foto",)),
        ):
            campos = [self[nombre] for nombre in nombres if nombre in self.fields]
            if campos:
                yield titulo, campos

    def clean(self):
        datos = super().clean()
        # El flujo nuevo (botones de guardado) no ofrece ni acepta la junta
        # histórica; los POST antiguos (``fecha`` ISO sin botones y la ruta
        # vieja) la siguen aceptando.
        if self.flujo_guardado_nuevo and datos.get("junta_vecinos"):
            self.add_error("junta_vecinos", JUNTA_NO_ACEPTADA)
            return datos
        fecha = datos.get("fecha")
        if not fecha:
            return datos
        try:
            validar_carga_original(fecha, self.hoy)
        except ValidationError as error:
            self.add_error("fecha", error)
            return datos
        self.es_futura = fecha > self.hoy
        if self.solo_realizada and self.es_futura:
            self.add_error("fecha", "La actividad realizada no admite fechas futuras.")
            return datos
        canonicos = self.data.copy()
        # El calendario nativo ya envía ``fecha`` ISO; el destino canónico la lee.
        canonicos["fecha"] = fecha.isoformat()
        accion_guardado = self.data.get("accion_guardado")
        if accion_guardado is not None:
            if accion_guardado not in ("guardar", "tubo"):
                self.add_error(None, "Acción de guardado desconocida.")
            if datos.get("ingresa_agenda"):
                self.add_error(None, "No combine la opción antigua de agenda con los botones de guardado.")
            # Las solicitudes futuras siempre conservan su único flujo canónico.
            canonicos["ingresa_agenda"] = "on" if accion_guardado == "tubo" and not self.es_futura else ""
        if self.es_futura:
            if datos.get("ingresa_agenda"):
                self.add_error("ingresa_agenda", "Desmarque esta opción: las fechas futuras se ingresan automáticamente en el Tubo.")
            canonicos["fecha_limite"] = fecha.isoformat()
            # Solicitud conserva avances en dependencia; nunca se pierde la acción.
            canonicos["dependencia"] = "\n".join(
                valor for valor in (datos.get("accion"), datos.get("dependencia")) if valor)
            self.destino = FormularioSolicitud(canonicos, usuario=self.funcionario)
        else:
            for campo in ("junta_vecinos", "dependencia"):
                if datos.get(campo):
                    self.add_error(campo, "Este dato requiere una fecha futura para conservarse en el Tubo.")
            self.destino = FormularioActividad(canonicos, self.files, funcionario=self.funcionario)
            self.destino.fields["foto"].required = False
        if not self.destino.is_valid():
            for campo, errores in self.destino.errors.items():
                self.add_error(campo if campo in self.fields else None, errores)
        return datos


class FormularioActividadRealizada(FormularioIngreso):
    """Limita el formulario canónico de actividad a fechas hasta hoy."""

    solo_realizada = True

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Configura el calendario y omite los campos exclusivos de solicitud."""
        super().__init__(*args, **kwargs)
        self.fields["fecha"].widget.attrs["max"] = self.hoy.isoformat()
        self.fields["fecha"].help_text = (
            "Semana de lunes a domingo: cargue hasta el lunes siguiente inclusive, incluso feriados.")
        self.fields["accion"].label = "Acción realizada"
        self.fields["contacto"].help_text = ""
        for campo in ("junta_vecinos", "dependencia", "origen", "area_persona"):
            self.fields.pop(campo)
