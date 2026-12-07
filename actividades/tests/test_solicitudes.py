"""Future requests through authenticated HTTP; no production database is used."""
import re
from unittest.mock import patch

from django.urls import reverse

from cuentas.validadores import Rol
from actividades.models import Actividad
from actividades.solicitudes import Solicitud
from .base import BaseActividades, HOY, crear_usuario


class SolicitudesTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)

    def datos(self, **cambios):
        datos = dict(item=self.item.pk, descripcion="Construir cruce peatonal",
                     contacto="Ana Vecina", telefono="+56912345678",
                     junta_vecinos="Junta Los Aromos", fecha_limite="2027-02-10",
                     dependencia="Respuesta de Tránsito", tipo_declarado="ejecucion",
                     beneficiario_declarado="otro")
        datos.update(cambios)
        return datos

    def nueva(self, **cambios):
        respuesta = self.client.post("/actividades/solicitudes/nueva/", self.datos(**cambios))
        self.assertEqual(respuesta.status_code, 302)
        return respuesta.url

    def revision(self, url):
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        return re.search(r'name="revision" value="(\d+)"', respuesta.content.decode())[1]

    def test_registra_futuro_sin_foto_y_sin_sumar_a_metas(self):
        url = self.nueva(estado="realizado", funcionario=self.delegado.pk)
        detalle = self.client.get(url)
        for texto in ("Construir cruce peatonal", "Ana Vecina", "Junta Los Aromos",
                      "10-02-2027", "Ingresado", "Todavía no suma a las metas"):
            self.assertContains(detalle, texto)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")

    def test_alcance_y_destinatarios_al_crear(self):
        otro = crear_usuario("otro.solicitud@example.com", Rol.FUNCIONARIO,
                             self.delegacion, self.cargo)
        ajeno = crear_usuario("ajeno.solicitud@example.com", Rol.FUNCIONARIO,
                              self.otra_delegacion, self.cargo)
        self.client.force_login(self.delegado)
        for destino in (ajeno.pk, self.delegado.pk):
            respuesta = self.client.post("/actividades/solicitudes/nueva/",
                                         self.datos(funcionario=destino))
            self.assertContains(respuesta, "Escoja una opción válida.")
        url = self.nueva(funcionario=otro.pk)
        for usuario, estado in ((self.funcionario, 404), (self.delegado_ajeno, 404),
                                (self.coordinador, 403), (self.administrador, 403)):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(url).status_code, estado)
        self.client.force_login(otro)
        self.assertContains(self.client.get(url), "Ana Vecina")

    def test_telefono_obligatorio_en_compromiso_propio(self):
        """S23a: el compromiso propio exige teléfono de contacto."""
        sin_telefono = self.datos(telefono="", fecha_limite="2027-02-11", junta_vecinos="")
        respuesta = self.client.post(reverse("actividades:compromiso_nuevo"), sin_telefono)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context["form"].errors["telefono"],
                         ["Ingresa el teléfono de contacto."])
        self.assertFalse(Solicitud.objects.exists())
        # Con teléfono, el compromiso se registra igual que antes.
        respuesta = self.client.post(reverse("actividades:compromiso_nuevo"),
                                     self.datos(fecha_limite="2027-02-11", junta_vecinos=""))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Solicitud.objects.get().telefono, "+56912345678")

    def test_actividad_mantiene_telefono_opcional(self):
        """S23a: la exigencia es del compromiso; la actividad conserva el teléfono opcional."""
        from actividades.models import Actividad

        datos = {"fecha": HOY.isoformat(), "item": self.item.pk,
                 "descripcion": "Visita con teléfono opcional", "accion": "Orientación",
                 "contacto": "Vecino Demo", "telefono": "", "foto": ""}
        respuesta = self.client.post(reverse("actividades:registrar"), datos)
        self.assertRedirects(respuesta, reverse("actividades:mis_actividades"),
                             fetch_redirect_response=False)
        self.assertFalse(Solicitud.objects.exists())
        self.assertEqual(Actividad.objects.get().telefono, "")

    def test_progreso_y_reasignacion_con_historial_y_revision(self):
        url = self.nueva()
        revision = self.revision(url)
        self.assertEqual(self.client.get(url + "estado/").status_code, 405)
        self.assertEqual(self.client.post(url + "estado/", {
            "revision": revision, "estado": "pendiente", "nota": "Oficio enviado"}).status_code, 302)
        self.assertContains(self.client.get(url), "Oficio enviado")
        respuesta = self.client.post(url + "estado/", {
            "revision": revision, "estado": "en_proceso", "nota": "No guardar"})
        self.assertContains(respuesta, "La solicitud cambió. Recargue antes de reintentar.", status_code=409)
        self.assertNotContains(self.client.get(url), "No guardar")
        self.assertEqual(self.client.post(url + "estado/", {
            "revision": self.revision(url), "estado": "realizado"}).status_code, 400)
        nuevo = crear_usuario("nuevo.solicitud@example.com", Rol.FUNCIONARIO,
                              self.delegacion, self.cargo)
        self.client.force_login(self.delegado)
        revision = self.revision(url)
        respuesta = self.client.post(url + "reasignar/", {
            "revision": revision, "funcionario": nuevo.pk, "item": self.item.pk,
            "nota": "Cambio de responsable"})
        self.assertEqual(respuesta.status_code, 302)
        self.assertContains(self.client.get(url), "Cambio de responsable")
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(nuevo)
        self.assertContains(self.client.get(url), "Pendiente")

    def test_campos_obligatorios_y_cargo_incompatible_no_crean_solicitud(self):
        for cambios, error in (({"contacto": ""}, "Este campo es obligatorio."),
                               ({"fecha_limite": ""}, "Este campo es obligatorio."),
                               ({"item": self.item_otro_cargo.pk}, "Escoja una opción válida.")):
            respuesta = self.client.post("/actividades/solicitudes/nueva/", self.datos(**cambios))
            self.assertContains(respuesta, error)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")
