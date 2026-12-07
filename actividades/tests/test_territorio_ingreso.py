"""Territorio opcional en el ingreso unificado y en la solicitud nueva (T8, S9).

Reglas cubiertas: el territorio es opcional en ambas rutas del ingreso unificado
(actividad realizada y solicitud futura) con el mismo input, sin deshabilitarlo
para la fecha pasada; con una organización comunal vinculada el valor canónico
del servidor es ``organizacion.delegacion.nombre`` del catálogo, sin aceptar un
texto forjado que disienta; sin organización se conserva el texto manual. La
conversión de la solicitud copia el territorio guardado en la actividad creada.
"""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.models import Actividad, Solicitud
from organizacion.models import OrganizacionComunitaria

from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url

DEMASIADO_LARGO = "x" * 201


class TerritorioIngreso(BaseVistas):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre="Junta Territorial", delegacion=cls.delegacion)
        cls.junta_ajena = OrganizacionComunitaria.objects.create(
            nombre="Junta de Otra Delegación", delegacion=cls.otra_delegacion)
        cls.fecha_futura = cls.periodo.fecha_fin + timedelta(days=10)

    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)

    def _datos(self, fecha, **cambios):
        datos = {"fecha": fecha.isoformat(), "item": self.item.pk,
                 "descripcion": "Gestión con territorio (ficticia)", "accion": "Trámite",
                 "contacto": "Vecino Demo", "telefono": "+56912345678",
                 "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro",
                 "junta_vecinos": "", "dependencia": "", "foto": ""}
        datos.update(cambios)
        return self.client.post(url("registrar"), datos)

    def _sin_persistencia(self):
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)

    # ------------------------------------------------------------ probadas

    def test_post_historico_sin_territorio_conserva_contrato_previo(self):
        """PRESERVE: un POST antiguo sin territorio deja el valor histórico vacío."""
        respuesta = self._datos(HOY)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Actividad.objects.get().territorio, "")
        respuesta = self._datos(self.fecha_futura)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Solicitud.objects.latest("pk").territorio, "")

    def test_vinculo_hook_con_territorio_conserva_contacto_manual(self):
        """PRESERVE (T2): el vínculo no sobrescribe contacto ni teléfono manuales."""
        respuesta = self._datos(HOY, organizacion_id=self.junta.pk, contacto_persona_id="",
                                contacto="Vecino Demo", telefono="+56912345678")
        self.assertEqual(respuesta.status_code, 302)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto, "Vecino Demo")
        self.assertEqual(actividad.telefono, "+56912345678")

    def test_actividad_hoy_guarda_territorio_manual(self):
        """Sin organización, el texto manual del territorio persiste en la actividad."""
        respuesta = self._datos(HOY, territorio="Sector vecinal")
        self.assertEqual(respuesta.status_code, 302)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.territorio, "Sector vecinal")
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_actividad_hoy_territorio_canonical_con_organizacion(self):
        """Con organización válida, el servidor no acepta un territorio forjado."""
        respuesta = self._datos(HOY, organizacion_id=self.junta.pk, territorio="Sector forjado")
        self.assertEqual(respuesta.status_code, 302)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.territorio, self.delegacion.nombre)
        self.assertEqual(actividad.organizacion_id, self.junta.pk)

    def test_solicitud_futura_territorio_manual_y_canonical(self):
        respuesta = self._datos(self.fecha_futura, territorio="Sector vecinal")
        self.assertEqual(respuesta.status_code, 302)
        manual = Solicitud.objects.latest("pk")
        self.assertEqual(manual.territorio, "Sector vecinal")
        respuesta = self._datos(self.fecha_futura, organizacion_id=self.junta.pk,
                                territorio="Sector forjado")
        self.assertEqual(respuesta.status_code, 302)
        vinculada = Solicitud.objects.exclude(pk=manual.pk).get()
        self.assertEqual(vinculada.territorio, self.delegacion.nombre)
        self.assertEqual(vinculada.organizacion_id, self.junta.pk)

    def test_delegado_solicitud_territorio_canonical_y_manual(self):
        datos = {"item": self.item.pk, "descripcion": "Solicitud territorial (ficticia)",
                 "contacto": "Vecino Demo", "telefono": "+56912345678",
                 "fecha_limite": "2027-02-10", "funcionario": self.funcionario.pk,
                 "territorio": "Sector forjado", "organizacion_id": self.junta.pk}
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse("actividades:solicitud_nueva"), datos)
        self.assertEqual(respuesta.status_code, 302)
        solicitud = Solicitud.objects.latest("pk")
        self.assertEqual(solicitud.territorio, self.delegacion.nombre)
        self.assertEqual(solicitud.organizacion_id, self.junta.pk)
        respuesta = self.client.post(reverse("actividades:solicitud_nueva"),
                                     {**datos, "territorio": "Sector manual",
                                      "organizacion_id": ""})
        self.assertEqual(respuesta.status_code, 302)
        manual = Solicitud.objects.exclude(pk=solicitud.pk).get()
        self.assertEqual(manual.territorio, "Sector manual")
        self.assertIsNone(manual.organizacion_id)

    def test_conversion_copia_territorio_a_la_actividad(self):
        datos = {"item": self.item.pk, "descripcion": "Solicitud territorial (ficticia)",
                 "contacto": "Vecino Demo", "telefono": "+56912345678",
                 "fecha_limite": "2027-02-10", "funcionario": self.funcionario.pk,
                 "territorio": "Sector vecinal"}
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(
            reverse("actividades:solicitud_nueva"), datos).status_code, 302)
        solicitud = Solicitud.objects.get()
        import re
        detalle = self.client.get(url("solicitud_detalle", solicitud.pk)).content.decode()
        revision = re.search(r'name="revision" value="(\d+)"', detalle)[1]
        self.client.force_login(self.funcionario)
        self.client.post(url("solicitud_foto", solicitud.pk),
                         {"revision": revision, "foto": imagen_png(),
                          "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"})
        self.client.force_login(self.delegado)
        detalle = self.client.get(url("solicitud_detalle", solicitud.pk)).content.decode()
        revision = re.search(r'name="revision" value="(\d+)"', detalle)[1]
        self.client.post(url("solicitud_revisar", solicitud.pk),
                         {"revision": revision, "accion": "aprobar"})
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, Solicitud.Estado.REALIZADO)
        self.assertEqual(solicitud.actividad.territorio, "Sector vecinal")

    # ------------------------------------------------------------ límites

    def test_territorio_demasiado_largo_rechazado_sin_persistencia(self):
        modelos = (Actividad, Solicitud)
        antes = [modelo.objects.count() for modelo in modelos]
        for fecha in (HOY, self.fecha_futura):
            with self.subTest(destino="hoy" if fecha == HOY else "futuro"):
                respuesta = self._datos(fecha, territorio=DEMASIADO_LARGO)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn("territorio", respuesta.context["form"].errors)
                self.assertEqual([m.objects.count() for m in modelos], antes)

    def test_territorio_manual_con_organizacion_ajena_rechazado_sin_persistencia(self):
        respuesta = self._datos(HOY, organizacion_id=self.junta_ajena.pk,
                                territorio="Sector vecinal")
        self.assertEqual(respuesta.status_code, 200)
        self._sin_persistencia()

    def test_territorio_largo_con_organizacion_rechazado_sin_persistencia(self):
        """El límite del campo rige también con vínculo: no hay truncado silencioso."""
        respuesta = self._datos(HOY, organizacion_id=self.junta.pk, territorio=DEMASIADO_LARGO)
        self.assertEqual(respuesta.status_code, 200)
        self._sin_persistencia()
