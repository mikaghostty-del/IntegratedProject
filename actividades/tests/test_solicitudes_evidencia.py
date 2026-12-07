"""Public request photo/review contracts, using isolated media and database."""
import re

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from .base import crear_asignacion, imagen_png
from .test_solicitudes import SolicitudesTests


class EvidenciaSolicitudTests(SolicitudesTests):
    def assertPaginaIgual(self, url, anterior):
        patron = rb'name="csrfmiddlewaretoken" value="[^"]+"'
        self.assertEqual(re.sub(patron, b'csrf', self.client.get(url).content),
                         re.sub(patron, b'csrf', anterior))

    def nueva(self, **cambios):
        url = super().nueva(**cambios)
        self.client.get(url)  # Consume the one-time creation message.
        return url

    def enviar(self, url):
        respuesta = self.client.post(url + "foto/", {
            "revision": self.revision(url), "foto": imagen_png()})
        self.assertEqual(respuesta.status_code, 302)

    def resolver(self, url, accion="aprobar", **datos):
        return self.client.post(url + "revisar/", {
            "revision": self.revision(url), "accion": accion, **datos})

    def test_conversion_unica_y_fecha_de_aprobacion(self):
        from indicadores.models import MetaItem
        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=2)
        crear_asignacion(self.funcionario, self.item, objetivo=2)
        url = self.nueva()
        self.enviar(url)
        self.assertContains(self.client.get(url), "Por verificar")
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")
        self.client.force_login(self.delegado)
        revision = self.revision(url)
        metas_url = (reverse("indicadores:metas") +
                      f"?cargo={self.cargo.pk}&periodo={self.periodo.pk}"
                      f"&funcionario={self.funcionario.pk}")
        self.assertContains(self.client.get(metas_url), "0 / 2 ·")
        self.assertEqual(self.resolver(url).status_code, 302)
        from actividades.models import Solicitud
        actividad = Solicitud.objects.get(descripcion="Construir cruce peatonal").actividad
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo="ejecucion", beneficiario="otro", puntuar=True)
        self.assertContains(self.client.get(metas_url), "1 / 2 ·")
        detalle = self.client.get(url)
        self.assertContains(detalle, "Realizado · Ya suma a las metas")
        self.assertNotContains(detalle, "/media/")
        antes = detalle.content
        respuesta = self.client.post(url + "revisar/", {
            "revision": revision, "accion": "aprobar"})
        self.assertContains(respuesta, "La solicitud cambió.", status_code=409)
        self.assertPaginaIgual(url, antes)
        self.assertContains(self.client.get(metas_url), "1 / 2 ·")
        historial = self.client.get(reverse("actividades:historial_validaciones"))
        self.assertContains(historial, "ACT-2026-", count=1)
        self.client.force_login(self.funcionario)
        lista = self.client.get(reverse("actividades:mis_actividades"))
        self.assertContains(lista, "ACT-2026-", count=1)
        self.assertContains(lista, "15-10-2026")
        self.assertEqual(self.client.post(url + "estado/", {
            "revision": 3, "estado": "en_proceso"}).status_code, 409)
        self.assertEqual(self.client.post(url + "foto/", {
            "revision": 3, "foto": imagen_png()}).status_code, 409)

    def test_rechazo_sin_motivo_conserva_formulario_y_solicitud(self):
        url = self.nueva()
        self.enviar(url)
        self.client.force_login(self.delegado)
        antes = self.client.get(url).content
        revision = self.revision(url)
        for motivo in ("", "   "):
            with self.subTest(motivo=motivo):
                respuesta = self.resolver(url, "rechazar", motivo=motivo)
                self.assertEqual(respuesta.status_code, 400)
                self.assertTemplateUsed(respuesta, "actividades/solicitud_detalle.html")
                self.assertContains(respuesta, "El motivo del rechazo es obligatorio.", status_code=400)
                self.assertContains(respuesta, "Verificar resultado", status_code=400)
                formulario = respuesta.context["form_revision"]
                self.assertTrue(formulario.is_bound)
                self.assertEqual(formulario["accion"].value(), "rechazar")
                self.assertEqual(formulario["revision"].value(), revision)
                self.assertIn("motivo", formulario.errors)
                self.assertPaginaIgual(url, antes)
                self.assertContains(self.client.get(url), "Por verificar")
                self.assertNotContains(self.client.get(reverse("actividades:historial_validaciones")), "ACT-2026-")

    def test_rechazo_y_reenvio_y_bloqueo_avance(self):
        url = self.nueva()
        self.enviar(url)
        self.client.force_login(self.delegado)
        antes = self.client.get(url).content
        self.assertEqual(self.resolver(url, "rechazar", motivo="  ").status_code, 400)
        self.assertPaginaIgual(url, antes)
        self.assertEqual(self.client.post(url + "estado/",  {
            "revision": self.revision(url), "estado": "pendiente"}).status_code, 409)
        self.assertEqual(self.client.post(url + "reasignar/", {
            "revision": self.revision(url), "funcionario": self.funcionario.pk,
            "item": self.item.pk, "nota": "No reasignar"}).status_code, 409)
        self.assertPaginaIgual(url, antes)
        self.assertEqual(self.resolver(url, "rechazar", motivo="Foto borrosa").status_code, 302)
        self.assertContains(self.client.get(url), "Foto borrosa")
        self.assertContains(self.client.get(url), "En proceso")
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")
        self.enviar(url)
        self.client.force_login(self.delegado)
        self.assertEqual(self.resolver(url).status_code, 302)

    def test_foto_protegida_roles_y_validacion_sin_mutacion(self):
        url = self.nueva()
        antes = self.client.get(url).content
        respuesta = self.client.post(url + "foto/", {
            "revision": self.revision(url), "foto": SimpleUploadedFile("x.png", b"no imagen")})
        self.assertEqual(respuesta.status_code, 400)
        self.assertPaginaIgual(url, antes)
        self.enviar(url)
        self.assertEqual(self.client.get(url + "foto/").status_code, 200)
        self.assertEqual(self.client.post(url + "revisar/", {
            "revision": 2, "accion": "aprobar"}).status_code, 403)
        for usuario, codigo in ((self.delegado_ajeno, 404), (self.coordinador, 403),
                                (self.administrador, 403)):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(url + "foto/").status_code, codigo)
            self.assertEqual(self.client.get(url).status_code, codigo)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(url + "foto/", {
            "revision": self.revision(url), "foto": imagen_png()}).status_code, 403)

    def test_propiedad_y_archivo_obsoleto_no_cambian_historial(self):
        from cuentas.validadores import Rol
        from .base import crear_usuario
        url = self.nueva()
        revision = self.revision(url)
        otro = crear_usuario("otro.foto@example.com", Rol.FUNCIONARIO,
                             self.delegacion, self.cargo)
        self.client.force_login(otro)
        for ruta in (url, url + "foto/"):
            self.assertEqual(self.client.get(ruta).status_code, 404)
        self.assertEqual(self.client.post(url + "foto/", {
            "revision": revision, "foto": imagen_png()}).status_code, 404)
        self.client.force_login(self.funcionario)
        self.enviar(url)
        archivo = b"".join(self.client.get(url + "foto/").streaming_content)
        antes = self.client.get(url).content
        self.assertEqual(self.client.post(url + "foto/", {
            "revision": revision, "foto": imagen_png("otra.png")}).status_code, 409)
        self.assertPaginaIgual(url, antes)
        self.assertEqual(b"".join(self.client.get(url + "foto/").streaming_content), archivo)
        self.client.logout()
        self.assertEqual(self.client.get(url + "foto/").status_code, 302)

    def test_item_invalidado_no_crea_actividad_ni_evento(self):
        url = self.nueva()
        self.enviar(url)
        self.item.activo = False
        self.item.save()
        self.client.force_login(self.delegado)
        antes = self.client.get(url).content
        self.assertEqual(self.resolver(url).status_code, 409)
        self.assertPaginaIgual(url, antes)
        self.assertNotContains(self.client.get(reverse("actividades:historial_validaciones")), "ACT-2026-")
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")

    def test_periodo_cerrado_no_convierte_ni_decide(self):
        url = self.nueva()
        self.enviar(url)
        self.periodo.abierto = False
        self.periodo.save()
        self.client.force_login(self.delegado)
        antes = self.client.get(url).content
        self.assertContains(self.resolver(url), "período abierto", status_code=409)
        self.assertPaginaIgual(url, antes)
        self.assertNotContains(self.client.get(reverse("actividades:historial_validaciones")), "ACT-2026-")
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse("actividades:mis_actividades")),
                            "Sin registros todavía.")
