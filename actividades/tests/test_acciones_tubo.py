"""Acciones HTTP del Tubo; base y archivos exclusivamente temporales."""
from datetime import timedelta
from unittest.mock import patch

from django.test import Client
from django.urls import reverse

from actividades.models import Actividad, Solicitud, Validacion
from .base import HOY, crear_asignacion
from .test_vistas import BaseVistas, url


class AccionesTubo(BaseVistas):
    def setUp(self):
        self.entrar(self.funcionario)
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))

    def retirar(self, actividad, cliente=None):
        return (cliente or self.client).post(url("retirar_tubo", actividad.pk))

    def test_botones_y_dos_destinos_sin_duplicados(self):
        pagina = self.client.get(url("registrar"))
        self.assertContains(pagina, "Guardar actividad")
        self.assertContains(pagina, "Guardar e ingresar al Tubo")
        respuesta_tubo = self.client.post(url("registrar"), self.datos(foto="", accion_guardado="tubo"))
        self.assertTrue(Actividad.objects.latest("pk").ingresa_agenda)
        self.assertRedirects(respuesta_tubo, reverse("agenda:tubo") + "?seccion=realizadas",
                             fetch_redirect_response=False)
        respuesta_guardado = self.client.post(url("registrar"), self.datos(foto="", accion_guardado="guardar"))
        self.assertFalse(Actividad.objects.latest("pk").ingresa_agenda)
        self.assertRedirects(respuesta_guardado, url("mis_actividades"), fetch_redirect_response=False)
        self.assertEqual(Actividad.objects.count(), 2)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_guardado_con_tubo_publica_y_lleva_a_la_pestaña_publicadas(self):
        """S8/T7: guardar con el botón del Tubo lleva pestaña publicadas y se ve sin evidencia."""
        respuesta = self.client.post(url("registrar"), self.datos(foto="", accion_guardado="tubo"))
        actividad = Actividad.objects.latest("pk")
        self.assertTrue(actividad.ingresa_agenda)
        destino = reverse("agenda:tubo") + "?seccion=realizadas"
        self.assertRedirects(respuesta, destino, fetch_redirect_response=False)
        registros = (Actividad.objects.count(), Solicitud.objects.count())
        listado = self.client.get(destino)
        self.assertContains(listado, actividad.descripcion)
        self.assertContains(listado, actividad.codigo)
        self.assertContains(listado, "Sin evidencia")
        # Solo lectura del listado público: el guardado no cambia datos.
        self.assertEqual((Actividad.objects.count(), Solicitud.objects.count()), registros)

    def test_checkbox_antiguo_y_futuro_conservan_flujo(self):
        self.assertEqual(self.client.post(url("registrar"), self.datos(
            foto="", ingresa_agenda="on")).status_code, 302)
        self.assertTrue(Actividad.objects.get().ingresa_agenda)
        for accion in ("guardar", "tubo"):
            respuesta = self.client.post(url("registrar"), self.datos(
                foto="", fecha=(HOY + timedelta(days=1)).isoformat(),
                accion_guardado=accion))
            self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Solicitud.objects.count(), 2)
        self.assertEqual(Actividad.objects.count(), 1)

    def test_accion_forjada_y_flag_contradictorio_no_escriben(self):
        for cambios in ({"accion_guardado": "aprobar"},
                        {"accion_guardado": "guardar", "ingresa_agenda": "on"}):
            respuesta = self.client.post(url("registrar"), self.datos(foto="", **cambios))
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context["form"].errors)
            self.assertEqual(Actividad.objects.count(), 0)
            self.assertEqual(Solicitud.objects.count(), 0)

    def test_retiro_aprobado_historico_preserva_datos_foto_puntaje_y_actor(self):
        actividad = self.crear_actividad(ingresa_agenda=True)
        evidencia = self.crear_evidencia(actividad)
        evidencia.aprobar(self.delegado)
        crear_asignacion(self.funcionario, self.item)
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo="ejecucion", beneficiario="otro", puntuar=True)
        antes = Actividad.objects.values().get(pk=actividad.pk)
        ev_antes = type(evidencia).objects.values().get(pk=evidencia.pk)
        validaciones = list(Validacion.objects.values())
        cambios = actividad.cambios.count()
        self.periodo.abierto = False
        self.periodo.save()
        respuesta = self.retirar(actividad)
        self.assertRedirects(respuesta, reverse("agenda:tubo"), fetch_redirect_response=False)
        despues = Actividad.objects.values().get(pk=actividad.pk)
        antes["ingresa_agenda"] = False
        self.assertEqual(antes, despues)
        self.assertEqual(ev_antes, type(evidencia).objects.values().get(pk=evidencia.pk))
        self.assertEqual(validaciones, list(Validacion.objects.values()))
        self.assertTrue(evidencia.archivo.storage.exists(evidencia.archivo.name))
        self.assertEqual(Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 1)
        self.assertEqual(actividad.cambios.count(), cambios + 1)
        cambio = actividad.cambios.first()
        self.assertEqual(cambio.usuario, self.funcionario)
        self.assertEqual(cambio.detalle, {"campos": {"Ingresa a la agenda": {"antes": "Sí", "despues": "No"}}})
        self.assertEqual(self.retirar(actividad).status_code, 302)
        self.assertEqual(actividad.cambios.count(), cambios + 1)
        self.assertContains(self.client.get(url("mis_actividades")), actividad.codigo)
        self.assertNotContains(self.client.get(reverse("agenda:tubo") + f"?periodo={self.periodo.pk}"), actividad.codigo)
        self.assertEqual(self.client.get(url("archivo_evidencia", evidencia.pk)).status_code, 200)

    def test_autorizacion_metodo_csrf_y_privacidad(self):
        actividad = self.crear_actividad(ingresa_agenda=True)
        evidencia = self.crear_evidencia(actividad)
        cambios = actividad.cambios.count()
        ruta = url("retirar_tubo", actividad.pk)
        self.assertEqual(self.client.get(ruta).status_code, 405)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.funcionario)
        self.assertEqual(self.retirar(actividad, csrf).status_code, 403)
        for usuario, estado in ((self.companero, 404), (self.funcionario_b, 404),
                                (self.delegado, 403), (self.delegado_ajeno, 403),
                                (self.coordinador, 403), (self.administrador, 403)):
            self.entrar(usuario)
            self.assertEqual(self.retirar(actividad).status_code, estado)
        self.entrar(self.companero)
        self.assertEqual(self.client.get(url("archivo_evidencia", evidencia.pk)).status_code, 404)
        self.client.logout()
        self.assertEqual(self.retirar(actividad).status_code, 302)
        self.funcionario.is_active = False
        self.funcionario.save()
        self.entrar(self.funcionario)
        self.assertIn(self.retirar(actividad).status_code, (302, 403))
        actividad.refresh_from_db()
        self.assertTrue(actividad.ingresa_agenda)
        self.assertEqual(actividad.cambios.count(), cambios)

    def test_retiro_abierto_sin_evidencia_y_validacion_de_ingreso(self):
        actividad = self.crear_actividad(ingresa_agenda=True)
        self.assertEqual(self.retirar(actividad).status_code, 302)
        actividad.refresh_from_db()
        self.assertFalse(actividad.ingresa_agenda)
        for cambios in ({"fecha": (HOY - timedelta(days=8)).isoformat()},
                        {"item": self.item_otra_delegacion.pk},
                        {"fecha": (HOY + timedelta(days=1)).isoformat(), "contacto": ""}):
            respuesta = self.client.post(url("registrar"), self.datos(
                foto="", accion_guardado="tubo", **cambios))
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context["form"].errors)
            self.assertEqual(Actividad.objects.count(), 1)
            self.assertEqual(Solicitud.objects.count(), 0)

    def test_solicitud_futura_no_tiene_retiro(self):
        self.client.post(url("registrar"), self.datos(
            foto="", fecha=(HOY + timedelta(days=1)).isoformat(), accion_guardado="tubo"))
        solicitud = Solicitud.objects.get()
        antes = Solicitud.objects.values().get()
        movimientos = solicitud.movimientos.count()
        self.assertEqual(self.client.post(url("retirar_tubo", solicitud.pk)).status_code, 404)
        self.assertEqual(antes, Solicitud.objects.values().get())
        self.assertEqual(movimientos, solicitud.movimientos.count())
        self.assertNotContains(self.client.get(reverse("agenda:tubo")), "Retirar del Tubo")

    def test_control_solo_en_actividad_propia_no_en_solicitudes(self):
        propia = self.crear_actividad(ingresa_agenda=True)
        ajena = self.crear_actividad(funcionario=self.companero, ingresa_agenda=True)
        self.client.post(url("registrar"), self.datos(
            foto="", fecha=(HOY + timedelta(days=1)).isoformat(), accion_guardado="tubo"))
        solicitudes = self.client.get(reverse("agenda:tubo"), {"seccion": "tubo"})
        self.assertContains(solicitudes, Solicitud.objects.get().codigo)
        self.assertNotContains(solicitudes, "Retirar del Tubo")
        self.assertNotContains(solicitudes, propia.codigo)
        respuesta = self.client.get(reverse("agenda:tubo"), {"seccion": "mis"})
        self.assertContains(respuesta, propia.codigo)
        self.assertNotContains(respuesta, ajena.codigo)
        self.assertContains(respuesta, url("retirar_tubo", propia.pk))
        self.assertNotContains(respuesta, url("retirar_tubo", ajena.pk))
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')
