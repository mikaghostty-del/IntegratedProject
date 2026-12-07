"""Vínculo comunal opcional: pruebas HTTP del ingreso, el Tubo y la conversión (T2, S1-S2).

Slice de backend: los identificadores llegan por POST y se validan con las
mismas consultas acotadas de las sugerencias (delegación activa de la
 organización y contacto vigente en esa organización). Sin interfaz gráfica:
esa es la segunda entrega.
"""
from datetime import date, timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.models import Actividad, Solicitud
from organizacion.models import AsignacionDirectiva, OrganizacionComunitaria, Persona

from .base import BaseActividades, HOY, imagen_png
from .test_vistas import BaseVistas, url

ORGANIZACION_NO_VIGENTE = "La organización comunal no está vigente en su delegación."
CONTACTO_NO_VIGENTE = "La persona de contacto no está vigente en esa organización."
CONTACTO_SIN_ORGANIZACION = "Elija también la organización de la persona de contacto."


class VinculosComunales(BaseVistas):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre="Junta de Vecinos Unión", delegacion=cls.delegacion)
        cls.junta_ajena = OrganizacionComunitaria.objects.create(
            nombre="Junta de Otra Delegación", delegacion=cls.otra_delegacion)
        cls.contacto = Persona.objects.create(
            rut="12.345.678-5", nombre="Contacto Vigente", telefono="+56912345678")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto, organizacion=cls.junta, fecha_inicio=date(2026, 9, 1))
        cls.contacto_ajeno = Persona.objects.create(rut="12.345.679-3", nombre="Contacto Ajeno")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto_ajeno, organizacion=cls.junta_ajena, fecha_inicio=HOY)
        cls.contacto_vencido = Persona.objects.create(rut="12.345.680-7", nombre="Contacto Vencido")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto_vencido, organizacion=cls.junta,
            fecha_inicio=date(2026, 8, 1), fecha_termino_prevista=date(2026, 9, 30))
        cls.fecha_futura = cls.periodo.fecha_fin + timedelta(days=10)

    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)

    def _sin_persistencia(self):
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)

    def _rechazo(self, respuesta, mensaje):
        self.assertEqual(respuesta.status_code, 200)
        formulario = respuesta.context["form"]
        self.assertIn(mensaje, str(formulario.errors))
        self._sin_persistencia()

    def _futuro(self, **cambios):
        datos = {"fecha": self.fecha_futura.isoformat(), "item": self.item.pk,
                 "descripcion": "Solicitud futura (ficticia)", "accion": "Trámite en curso",
                 "contacto": "Vecino Demo", "telefono": "+56912345678",
                 "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro",
                 "junta_vecinos": "", "dependencia": "", "foto": ""}
        datos.update(cambios)
        return self.client.post(url("registrar"), datos)

    # ------------------------------------------------------------ guardado

    def test_futuro_guarda_vinculo_instantanea_y_contacto_manual(self):
        respuesta = self._futuro(organizacion_id=self.junta.pk, contacto_persona_id=self.contacto.pk)
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk),
                             fetch_redirect_response=False)
        self.assertEqual(solicitud.organizacion_id, self.junta.pk)
        self.assertEqual(solicitud.contacto_persona_id, self.contacto.pk)
        self.assertEqual(solicitud.organizacion_nombre, self.junta.nombre)
        # El texto manual sigue siendo el dato del registro.
        self.assertEqual(solicitud.contacto, "Vecino Demo")
        self.assertEqual(solicitud.telefono, "+56912345678")

    def test_hoy_guarda_vinculo_en_la_actividad(self):
        respuesta = self._futuro(fecha=HOY.isoformat(), organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto.pk)
        actividad = Actividad.objects.get()
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, self.junta.nombre)
        self.assertEqual(actividad.contacto, "Vecino Demo")
        self.assertEqual(actividad.telefono, "+56912345678")

    # ------------------------------------------------------------ rechazos

    def test_organizacion_ajena_inactiva_o_inexistente_rechazada_sin_persistencia(self):
        for destino, organizacion in (("futura", self.junta_ajena),
                                      ("futura (inexistente)", OrganizacionComunitaria(pk=self.junta.pk + 5000)),
                                      ("hoy", self.junta_ajena)):
            with self.subTest(destino=destino):
                fecha = HOY.isoformat() if destino == "hoy" else self.fecha_futura.isoformat()
                respuesta = self._futuro(fecha=fecha, organizacion_id=organizacion.pk,
                                         contacto_persona_id=self.contacto_ajeno.pk)
                self._rechazo(respuesta, ORGANIZACION_NO_VIGENTE)

    def test_persona_de_otra_organizacion_rechazada_sin_persistencia(self):
        respuesta = self._futuro(organizacion_id=self.junta.pk, contacto_persona_id=self.contacto_ajeno.pk)
        self._rechazo(respuesta, CONTACTO_NO_VIGENTE)

    def test_contacto_vencido_rechazado_sin_persistencia(self):
        respuesta = self._futuro(organizacion_id=self.junta.pk, contacto_persona_id=self.contacto_vencido.pk)
        self._rechazo(respuesta, CONTACTO_NO_VIGENTE)

    def test_contacto_sin_organizacion_rechazado_sin_persistencia(self):
        respuesta = self._futuro(contacto_persona_id=self.contacto.pk)
        self._rechazo(respuesta, CONTACTO_SIN_ORGANIZACION)

    # --------------------------------------------------------- viejos POST

    def test_post_antiguo_sin_vinculo_conserva_junta_manual(self):
        respuesta = self._futuro(junta_vecinos="Junta Los Aromos")
        solicitud = Solicitud.objects.get()
        self.assertEqual(respuesta.status_code, 302)
        self.assertIsNone(solicitud.organizacion_id)
        self.assertIsNone(solicitud.contacto_persona_id)
        self.assertEqual(solicitud.organizacion_nombre, "")
        self.assertEqual(solicitud.junta_vecinos, "Junta Los Aromos")
        self.assertEqual(solicitud.contacto, "Vecino Demo")
        self.assertEqual(solicitud.telefono, "+56912345678")

    # ---------------------------------------------------------- conversión

    def _solicitud_delegado(self, **cambios):
        """El Delegado crea la solicitud con su vínculo por HTTP."""
        self.client.force_login(self.delegado)
        datos = {"item": self.item.pk, "descripcion": "Solicitud vinculada (ficticia)",
                 "contacto": "Vecino Demo", "telefono": "+56912345678",
                 "junta_vecinos": "", "fecha_limite": "2027-02-10",
                 "dependencia": "Oficio pendiente", "funcionario": self.funcionario.pk}
        datos.update(cambios)
        respuesta = self.client.post(reverse("actividades:solicitud_nueva"), datos)
        self.assertEqual(respuesta.status_code, 302)
        return Solicitud.objects.get()

    def _conversion(self, solicitud):
        """Ciclo HTTP completo: el Funcionario envía la foto y el Delegado aprueba."""
        import re
        detalle = self.client.get(url("solicitud_detalle", solicitud.pk)).content.decode()
        revision = re.search(r'name="revision" value="(\d+)"', detalle)[1]
        self.client.force_login(self.funcionario)
        respuesta = self.client.post(url("solicitud_foto", solicitud.pk), {
            "revision": revision, "foto": imagen_png(),
            "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"})
        self.assertEqual(respuesta.status_code, 302)
        self.client.force_login(self.delegado)
        detalle = self.client.get(url("solicitud_detalle", solicitud.pk)).content.decode()
        revision = re.search(r'name="revision" value="(\d+)"', detalle)[1]
        respuesta = self.client.post(url("solicitud_revisar", solicitud.pk),
                                     {"revision": revision, "accion": "aprobar"})
        self.assertEqual(respuesta.status_code, 302)
        return Solicitud.objects.get(pk=solicitud.pk)

    def test_conversion_copia_vinculo_instantanea_historica_y_contacto(self):
        solicitud = self._solicitud_delegado(organizacion_id=self.junta.pk,
                                             contacto_persona_id=self.contacto.pk)
        self.assertEqual(solicitud.organizacion_id, self.junta.pk)
        self.assertEqual(solicitud.contacto_persona_id, self.contacto.pk)
        self.assertEqual(solicitud.organizacion_nombre, self.junta.nombre)
        # La organización cambia de nombre mientras la solicitud espera: la
        # instantánea guardada en el registro no se reescribe con el nombre actual.
        self.junta.nombre = "Junta Renombrada (ficticia)"
        self.junta.save()
        solicitud = self._conversion(solicitud)
        self.assertEqual(solicitud.estado, Solicitud.Estado.REALIZADO)
        actividad = solicitud.actividad
        self.assertIsNotNone(actividad)
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, "Junta de Vecinos Unión")
        self.assertEqual(actividad.contacto, "Vecino Demo")
        self.assertEqual(actividad.telefono, "+56912345678")

    def test_telefono_largo_de_la_persona_no_se_copia_ni_se_trunca(self):
        """El teléfono de Persona admite 30 caracteres; el del registro lleva 20.

        La persona quedará vinculada pero su teléfono largo nunca se acorta en
        silencio: el teléfono del registro conserva solo el valor manual.
        """
        largo = "+56912345678901234567890123"
        contacto_largo = Persona.objects.create(rut="12.345.681-5", nombre="Contacto Largo",
                                                telefono=largo)
        AsignacionDirectiva.objects.create(
            persona=contacto_largo, organizacion=self.junta, fecha_inicio=date(2026, 9, 1))
        solicitud = self._conversion(self._solicitud_delegado(
            organizacion_id=self.junta.pk, contacto_persona_id=contacto_largo.pk, telefono=""))
        actividad = solicitud.actividad
        self.assertEqual(actividad.telefono, "")
        self.assertEqual(solicitud.telefono, "")
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        contacto_largo.refresh_from_db()
        self.assertEqual(contacto_largo.telefono, largo)
