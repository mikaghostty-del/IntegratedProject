"""Contrato HTTP del ingreso único; medios siempre en el temporal de BaseActividades."""
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.conf import settings

from actividades.models import Actividad, Evidencia, Solicitud, Validacion
from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url


class IngresoFuncionario(BaseVistas):
    def setUp(self):
        self.entrar(self.funcionario)
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))

    def enviar(self, fecha=HOY, **cambios):
        datos = self.datos(fecha=fecha.isoformat(), foto="")
        datos.update(cambios)
        return self.client.post(url("registrar"), datos)

    def enviar_nuevo(self, fecha=HOY, accion_guardado="guardar", **cambios):
        """POST del flujo nuevo: calendario nativo (``fecha`` ISO) y botones de guardado.

        Los botones ``accion_guardado`` son la marca del flujo visible actual;
        los POST históricos sin ellos y la ruta antigua siguen aceptando la junta.
        """
        cambios["accion_guardado"] = accion_guardado
        return self.enviar(fecha, **cambios)

    def test_calendario_nativo_previo_con_minimo_semanal(self):
        """S7: vuelve el calendario nativo de la vista con su mínimo semanal."""
        respuesta = self.client.get(url("registrar"))
        self.assertContains(respuesta, '<input type="date" name="fecha"')
        # Mínimo semanal en el control nativo; el servidor igualmente revalida.
        self.assertContains(respuesta, 'min="2026-10-12"', msg_prefix="Falta el mínimo semanal del lunes: ")
        self.assertContains(respuesta, 'value="2026-10-15"', msg_prefix="La fecha inicial no es hoy: ")
        self.assertNotContains(respuesta, 'name="fecha_day"')
        self.assertNotContains(respuesta, 'name="fecha_month"')
        self.assertNotContains(respuesta, 'name="fecha_year"')

    def test_flujo_nuevo_crea_actividad_en_hoy(self):
        respuesta = self.enviar_nuevo()
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.fecha, HOY)

    def test_flujo_nuevo_crea_solicitud_futura(self):
        futura = HOY + timedelta(days=1)
        respuesta = self.enviar_nuevo(futura, accion_guardado="tubo")
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk),
                             fetch_redirect_response=False)
        self.assertEqual(solicitud.fecha_limite, futura)

    def test_dia_imposible_error_espanol_y_datos_conservados(self):
        archivos = set(Path(settings.MEDIA_ROOT).rglob("*"))
        # Fecha imposible del calendario nativo, escrita a mano en la URL: el
        # servidor la rechaza y conserva los demás campos.
        respuesta = self.client.post(
            url("registrar"), self.datos(fecha="2026-02-30", foto="", accion_guardado="guardar"))
        self.assertEqual(respuesta.status_code, 200)
        formulario = respuesta.context["form"]
        self.assertEqual(formulario.errors["fecha"], ["Ingrese una fecha válida."])
        self.assertContains(respuesta, "Ingrese una fecha válida.")
        # Los demás campos conservan lo enviado para corregir solo la fecha.
        self.assertEqual(formulario["descripcion"].value(), "Visita a un vecino (ficticio)")
        self.assertEqual(formulario["contacto"].value(), "Vecino Demo")
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*")), archivos)

    def test_flujo_nuevo_no_acepta_junta_de_vecinos(self):
        respuesta = self.enviar_nuevo(HOY + timedelta(days=1), accion_guardado="tubo",
                                      junta_vecinos="Junta demo")
        self.assertEqual(respuesta.status_code, 200)
        formulario = respuesta.context["form"]
        self.assertIn("junta_vecinos", formulario.errors)
        self.assertContains(respuesta, "no acepta Junta de vecinos")
        # Sin aceptar el dato, no acepta tampoco el registro; campos conservados.
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(formulario["contacto"].value(), "Vecino Demo")

    def test_hoy_y_lunes_sin_foto_no_avanzan_metas(self):
        for fecha in (HOY, HOY - timedelta(days=HOY.weekday())):
            with self.subTest(fecha=fecha):
                self.assertRedirects(self.enviar(fecha), url("mis_actividades"),
                                     fetch_redirect_response=False)
                actividad = Actividad.objects.get(fecha=fecha)
                self.assertEqual(actividad.funcionario, self.funcionario)
                self.assertFalse(Actividad.aprobadas_de(
                    self.funcionario, self.item, self.periodo).exists())
        self.assertEqual(Actividad.objects.count(), 2)
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)

    def test_foto_realizada_sigue_pendiente_aunque_forjen_estado_y_dueno(self):
        respuesta = self.enviar(foto=imagen_png(), funcionario=self.companero.pk,
                                estado="aprobada", validador=self.delegado.pk)
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(actividad.evidencia.estado, "pendiente")
        self.assertEqual(Validacion.objects.count(), 0)
        self.assertFalse(Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).exists())

    def test_rechazados_no_escriben_datos_archivos_ni_avance(self):
        archivos = set(Path(settings.MEDIA_ROOT).rglob("*"))
        for cambios in ({"fecha": HOY - timedelta(days=8)},
                        {"fecha": "fecha-invalida"},
                        {"item": self.item_otro_cargo.pk},
                        {"item": self.item_otra_delegacion.pk}):
            datos = self.datos(foto=imagen_png(), **cambios)
            respuesta = self.client.post(url("registrar"), datos)
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context["form"].errors)
            self.assertEqual(Actividad.objects.count(), 0)
            self.assertEqual(Evidencia.objects.count(), 0)
            self.assertEqual(Solicitud.objects.count(), 0)
            self.assertEqual(Validacion.objects.count(), 0)
            self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*")), archivos)

    def test_futuro_fuera_del_periodo_conserva_foto_y_avance_en_tubo(self):
        respuesta = self.enviar(self.periodo.fecha_fin + timedelta(days=10),
                                foto=imagen_png(), estado="realizado",
                                funcionario=self.companero.pk)
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk),
                             fetch_redirect_response=False)
        self.assertEqual(solicitud.fecha_limite, self.periodo.fecha_fin + timedelta(days=10))
        self.assertEqual(solicitud.funcionario, self.funcionario)
        self.assertEqual(solicitud.contacto, "Vecino Demo")
        self.assertEqual(solicitud.dependencia, "Se orientó al vecino")
        self.assertEqual(solicitud.estado, "por_verificar")
        self.assertTrue(solicitud.foto)
        self.assertEqual(solicitud.movimientos.count(), 2)
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)

    def test_futuro_con_agenda_rechaza_y_conserva_datos_sin_efectos(self):
        fecha = self.periodo.fecha_fin + timedelta(days=10)
        archivos = set(Path(settings.MEDIA_ROOT).rglob("*"))
        modelos = (Actividad, Solicitud, Evidencia, Validacion)
        conteos = [modelo.objects.count() for modelo in modelos]
        avance = Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).count()
        respuesta = self.enviar(fecha, foto=imagen_png(), ingresa_agenda="on",
                                junta_vecinos="Junta demo", dependencia="Respuesta externa")
        self.assertEqual(respuesta.status_code, 200)
        formulario = respuesta.context["form"]
        mensaje = "Desmarque esta opción: las fechas futuras se ingresan automáticamente en el Tubo."
        self.assertEqual(formulario.errors["ingresa_agenda"], [mensaje])
        self.assertContains(respuesta, mensaje)
        for campo, valor in (("fecha", fecha.isoformat()), ("contacto", "Vecino Demo"),
                             ("junta_vecinos", "Junta demo"),
                             ("dependencia", "Respuesta externa")):
            self.assertEqual(formulario[campo].value(), valor)
            if campo != "fecha":
                self.assertContains(respuesta, valor)
        # POST histórico sin botones: la fecha ISO vuelve al calendario nativo.
        self.assertEqual(respuesta.context["form"]["fecha"].value(), fecha.isoformat())
        self.assertContains(respuesta, f'value="{fecha.isoformat()}"',
                            msg_prefix="La fecha histórica no vuelve al calendario nativo: ")
        self.assertTrue(formulario["ingresa_agenda"].value())
        self.assertIn('checked', str(formulario["ingresa_agenda"]))
        self.assertEqual([modelo.objects.count() for modelo in modelos], conteos)
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), avance)
        self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*")), archivos)

    def test_realizada_con_agenda_conserva_opcion_y_respuesta_exitosa(self):
        respuesta = self.enviar(ingresa_agenda="on", foto=imagen_png())
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        self.assertTrue(actividad.ingresa_agenda)
        self.assertEqual(actividad.fecha, HOY)
        self.assertEqual(actividad.evidencia.estado, "pendiente")
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)
        self.assertFalse(Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).exists())

    def test_url_antigua_get_redirige_y_post_conserva_datos(self):
        self.assertRedirects(self.client.get(url("solicitud_nueva")), url("registrar"),
                             fetch_redirect_response=False)
        datos = dict(fecha_limite="2027-01-10", item=self.item.pk,
                     descripcion="Solicitud heredada", contacto="Contacto",
                     telefono="123456789", junta_vecinos="Junta demo",
                     dependencia="Respuesta externa", tipo_declarado="ejecucion",
                     beneficiario_declarado="otro", funcionario=self.companero.pk,
                     estado="realizado")
        respuesta = self.client.post(url("solicitud_nueva"), datos)
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk),
                             fetch_redirect_response=False)
        self.assertEqual(solicitud.junta_vecinos, "Junta demo")
        self.assertEqual(solicitud.dependencia, "Respuesta externa")
        self.assertEqual(solicitud.funcionario, self.funcionario)
        self.assertEqual(solicitud.estado, "ingresado")
        self.assertFalse(solicitud.foto)
        datos["fecha_limite"] = (HOY - timedelta(days=8)).isoformat()
        self.assertEqual(self.client.post(url("solicitud_nueva"), datos).status_code, 200)
        self.assertEqual(Solicitud.objects.count(), 1)
        self.assertEqual(Actividad.objects.count(), 0)

    def test_futuro_sin_foto_no_crea_actividad_ni_validacion(self):
        respuesta = self.enviar(HOY + timedelta(days=1))
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk),
                             fetch_redirect_response=False)
        self.assertEqual(solicitud.estado, "ingresado")
        self.assertFalse(solicitud.foto)
        self.assertEqual(solicitud.movimientos.count(), 1)
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Validacion.objects.count(), 0)

    def test_conserva_validacion_de_periodo_item_y_contacto(self):
        self.periodo.abierto = False
        self.periodo.save()
        self.assertContains(self.enviar(), "La fecha debe caer dentro de un período abierto.")
        self.assertEqual(Actividad.objects.count(), 0)
        futura = HOY + timedelta(days=1)
        for cambios in ({"item": self.item_otro_cargo.pk},
                        {"item": self.item_otra_delegacion.pk},
                        {"contacto": ""}, {"telefono": "no es teléfono"},
                        {"foto": imagen_png("foto.gif")}):
            respuesta = self.enviar(futura, **cambios)
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context["form"].errors)
            self.assertEqual(Solicitud.objects.count(), 0)
        self.item.activo = False
        self.item.save()
        self.assertEqual(self.enviar(futura).status_code, 200)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(Evidencia.objects.count(), 0)

    def test_legacy_no_descarta_datos_no_representables_en_actividad(self):
        respuesta = self.client.post(url("solicitud_nueva"), {
            "fecha_limite": HOY.isoformat(), "item": self.item.pk,
            "descripcion": "Solicitud previa", "contacto": "Contacto",
            "junta_vecinos": "Junta a conservar", "dependencia": "Avance a conservar"})
        self.assertContains(respuesta, "Este dato requiere una fecha futura")
        self.assertContains(respuesta, "Junta a conservar")
        self.assertContains(respuesta, "Avance a conservar")
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_delegado_conserva_formulario_futuro_y_asignacion(self):
        self.entrar(self.delegado)
        respuesta = self.client.get(url("solicitud_nueva"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("funcionario", respuesta.context["form"].fields)
        respuesta = self.client.post(url("solicitud_nueva"), {
            "funcionario": self.funcionario.pk, "item": self.item.pk,
            "descripcion": "Solicitud del delegado", "contacto": "Contacto",
            "fecha_limite": "2027-01-10"})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Solicitud.objects.get().creador, self.delegado)

    def test_formulario_unico_sin_asignacion_y_enlaces(self):
        respuesta = self.client.get(url("registrar"))
        self.assertContains(respuesta, "<h1", count=1)
        self.assertNotContains(respuesta, 'name="funcionario"')
        self.assertNotContains(respuesta, 'name="cargo"')
        for ruta in (url("mis_actividades"),):
            respuesta = self.client.get(ruta)
            self.assertContains(respuesta, url("registrar"))
            self.assertNotContains(respuesta, url("solicitud_nueva"))
