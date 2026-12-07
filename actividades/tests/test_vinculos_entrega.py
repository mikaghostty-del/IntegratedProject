"""Vínculo comunal en asignación, entrega y corrección (T2, S1-S2).

Segunda entrega del vínculo en el flujo del Tubo, después del ingreso
unificado y la conversión. Los ids del catálogo viajan en campos ocultos del
mismo POST y se validan con el alcance del T1 (organización viva en la
delegación del responsable y contacto vigente en esa organización). Sobre
registros ya guardados, un POST que omite ambos ids (pantallas anteriores al
vínculo formal) conserva el vínculo y su instantánea congelada; el vínculo sin
cambios nunca reescribe el nombre histórico. Las pantallas muestran el mismo
autocompletado nativo del ingreso.
"""
from unittest.mock import patch

from django.urls import reverse

from actividades.models import Actividad, Evidencia
from organizacion.models import AsignacionDirectiva, OrganizacionComunitaria, Persona

from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url

ORGANIZACION_NO_VIGENTE = "La organización comunal no está vigente en su delegación."
CONTACTO_NO_VIGENTE = "La persona de contacto no está vigente en esa organización."
CONTACTO_SIN_ORGANIZACION = "Elija también la organización de la persona de contacto."


class ContratoVinculoTubo(BaseVistas):
    """Autocompletado nativo visible en asignación y corrección; en la entrega
    solo cuando la actividad todavía no lleva vínculo (T2c)."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre="Junta de Vecinos Unión (ficticia)", delegacion=cls.delegacion)
        cls.contacto = Persona.objects.create(
            rut="12.345.677-7", nombre="Contacto Vigente", telefono="+56912345678")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto, organizacion=cls.junta, fecha_inicio=HOY)
        cls.actividad_vinculada = Actividad.objects.create(
            funcionario=cls.funcionario, item=cls.item, fecha=HOY,
            descripcion="Atención a un vecino (dato ficticio)",
            contacto="Vecino Demo", organizacion=cls.junta,
            contacto_persona=cls.contacto,
            organizacion_nombre=cls.junta.nombre)

    def _contrato(self, html):
        self.assertRegex(html, r'<script[^>]*actividades/vinculos-comunales\.js[^>]*></script>')
        self.assertRegex(html, r'<input[^>]*type="hidden"[^>]*name="organizacion_id"')
        self.assertRegex(html, r'<input[^>]*type="hidden"[^>]*name="contacto_persona_id"')
        self.assertIn('id="vinculo-organizacion"', html)
        self.assertIn('list="vinculo-lista-organizaciones"', html)
        self.assertIn('<datalist id="vinculo-lista-organizaciones"></datalist>', html)
        self.assertIn('id="vinculo-contacto"', html)
        self.assertIn('list="vinculo-lista-contactos"', html)
        self.assertIn('<label for="vinculo-organizacion">', html)
        self.assertIn('<label for="vinculo-contacto">', html)
        self.assertRegex(html, r'aria-live="polite"[^>]*data-vinculo-estado|'
                               r'data-vinculo-estado[^>]*aria-live="polite"')
        self.assertRegex(html, r'data-sugerencias-org="([^"]+)"')
        self.assertRegex(html, r'data-sugerencias-contactos="([^"]+)"')

    def test_asignar_renderiza_el_autocompletado(self):
        self.client.force_login(self.delegado)
        self._contrato(self.client.get(url("asignar")).content.decode())

    def _sin_ids(self, html):
        """El selector y los ids ocultos no viajan cuando el selector no existe."""
        self.assertNotRegex(html, r'name="organizacion_id"')
        self.assertNotRegex(html, r'name="contacto_persona_id"')
        self.assertNotIn('id="vinculo-organizacion"', html)
        self.assertNotIn('id="vinculo-lista-organizaciones"', html)
        self.assertNotIn('id="vinculo-contacto"', html)
        self.assertNotIn('list="vinculo-lista-contactos"', html)

    def test_entregar_sin_vinculo_renderiza_el_autocompletado(self):
        self.client.force_login(self.funcionario)
        actividad = self.crear_actividad()
        self._contrato(self.client.get(url("entregar", actividad.pk)).content.decode())

    def test_entregar_con_vinculo_guardado_muestra_la_referencia_sin_selector(self):
        self.client.force_login(self.funcionario)
        html = self.client.get(
            url("entregar", self.actividad_vinculada.pk)).content.decode()
        self.assertIn(self.junta.nombre, html)
        self.assertIn(self.contacto.nombre, html)
        self._sin_ids(html)

    def test_reenviar_correccion_renderiza_el_autocompletado_y_el_vinculo(self):
        evidencia_vinculada = Evidencia.objects.create(
            actividad=self.actividad_vinculada, archivo=imagen_png())
        evidencia_vinculada.aprobar(self.delegado)
        self.client.force_login(self.delegado)
        self.client.post(url("solicitar_correccion", self.actividad_vinculada.pk),
                         {"motivo": "Corregir (ficticio)", "revision": 1})
        self.client.force_login(self.funcionario)
        html = self.client.get(url("reenviar_correccion", self.actividad_vinculada.pk)).content.decode()
        self._contrato(html)
        self.assertIn(self.junta.nombre, html)


class AsignacionConVinculo(BaseVistas):
    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))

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
            persona=cls.contacto, organizacion=cls.junta, fecha_inicio=HOY)
        cls.contacto_ajeno = Persona.objects.create(rut="12.345.679-3", nombre="Contacto Ajeno")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto_ajeno, organizacion=cls.junta_ajena, fecha_inicio=HOY)

    def datos(self, **cambios):
        datos = dict(funcionario=self.funcionario.pk, item=self.item.pk,
                     fecha=HOY.isoformat(), descripcion="Visita asignada (ficticia)")
        datos.update(cambios)
        return datos

    def asignar(self, **cambios):
        self.client.force_login(self.delegado)
        return self.client.post(url("asignar"), self.datos(**cambios))

    def test_asignacion_guarda_el_vinculo_validado(self):
        respuesta = self.asignar(organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto.pk)
        self.assertEqual(respuesta.status_code, 302)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, self.junta.nombre)
        self.assertEqual(actividad.asignada_por, self.delegado)

    def test_asignacion_antigua_sin_ids_crea_actividad_sin_vinculo(self):
        respuesta = self.asignar()
        actividad = Actividad.objects.get()
        self.assertEqual(respuesta.status_code, 302)
        self.assertIsNone(actividad.organizacion_id)
        self.assertIsNone(actividad.contacto_persona_id)
        self.assertEqual(actividad.organizacion_nombre, "")

    def test_asignacion_rechaza_organizacion_ajena_sin_crear_nada(self):
        respuesta = self.asignar(organizacion_id=self.junta_ajena.pk,
                                 contacto_persona_id=self.contacto_ajeno.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(ORGANIZACION_NO_VIGENTE, str(respuesta.context["form"].errors))
        self.assertEqual(Actividad.objects.count(), 0)

    def test_asignacion_rechaza_persona_de_otra_organizacion(self):
        respuesta = self.asignar(organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto_ajeno.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(CONTACTO_NO_VIGENTE, str(respuesta.context["form"].errors))
        self.assertEqual(Actividad.objects.count(), 0)

    def test_asignacion_rechaza_persona_sin_organizacion(self):
        respuesta = self.asignar(contacto_persona_id=self.contacto.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(CONTACTO_SIN_ORGANIZACION, str(respuesta.context["form"].errors))
        self.assertEqual(Actividad.objects.count(), 0)


class EntregaConVinculo(BaseVistas):
    def setUp(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)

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
            persona=cls.contacto, organizacion=cls.junta, fecha_inicio=HOY)
        cls.otra_junta_local = OrganizacionComunitaria.objects.create(
            nombre="Comité de Salud", delegacion=cls.delegacion)
        cls.contacto_local = Persona.objects.create(
            rut="12.345.680-7", nombre="Contacto Local")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto_local, organizacion=cls.otra_junta_local, fecha_inicio=HOY)

    def _actividad(self, **vinculo):
        actividad = self.crear_actividad(**vinculo)
        return actividad

    def entrega(self, actividad, **cambios):
        datos = {"foto": imagen_png(), "tipo_declarado": "ejecucion",
                 "beneficiario_declarado": "otro"}
        datos.update(cambios)
        return self.client.post(url("entregar", actividad.pk), datos)

    def test_entrega_antigua_sin_ids_conserva_el_vinculo_y_la_instantanea(self):
        actividad = self.crear_actividad(
            organizacion=self.junta, contacto_persona=self.contacto,
            organizacion_nombre=self.junta.nombre)
        self.junta.nombre = "Junta Renombrada (ficticia)"
        self.junta.save()
        respuesta = self.entrega(actividad)
        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual(Evidencia.objects.count(), 1)
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, "Junta de Vecinos Unión")

    def test_entrega_sin_vinculo_previo_acepta_un_vinculo_validado(self):
        actividad = self.crear_actividad()
        respuesta = self.entrega(actividad, organizacion_id=self.otra_junta_local.pk,
                                 contacto_persona_id=self.contacto_local.pk)
        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual(Evidencia.objects.count(), 1)
        self.assertEqual(actividad.organizacion_id, self.otra_junta_local.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto_local.pk)
        self.assertEqual(actividad.organizacion_nombre, "Comité de Salud")

    def test_entrega_con_el_mismo_vinculo_no_reescribe_la_instantanea(self):
        actividad = self.crear_actividad(
            organizacion=self.junta, contacto_persona=self.contacto,
            organizacion_nombre=self.junta.nombre)
        self.junta.nombre = "Junta Renombrada (ficticia)"
        self.junta.save()
        respuesta = self.entrega(actividad, organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto.pk)
        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual(actividad.organizacion_nombre, "Junta de Vecinos Unión")

    def test_entrega_rechaza_organizacion_ajena_sin_persistir_nada(self):
        actividad = self.crear_actividad(
            organizacion=self.junta, organizacion_nombre=self.junta.nombre)
        respuesta = self.entrega(actividad, organizacion_id=self.junta_ajena.pk,
                                 contacto_persona_id=self.contacto_local.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(ORGANIZACION_NO_VIGENTE, str(respuesta.context["form"].errors))
        actividad.refresh_from_db()
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.organizacion_nombre, self.junta.nombre)

    def test_entrega_rechaza_persona_de_otra_organizacion(self):
        actividad = self.crear_actividad()
        respuesta = self.entrega(actividad, organizacion_id=self.otra_junta_local.pk,
                                 contacto_persona_id=self.contacto.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn(CONTACTO_NO_VIGENTE, str(respuesta.context["form"].errors))
        self.assertEqual(Evidencia.objects.count(), 0)
        self.assertIsNone(Actividad.objects.get(pk=actividad.pk).organizacion_id)

    def test_solo_el_dueno_entrega(self):
        actividad = self.crear_actividad()
        self.client.force_login(self.companero)
        self.assertEqual(
            self.client.post(url("entregar", actividad.pk),
                             {"foto": imagen_png(), "tipo_declarado": "ejecucion",
                              "beneficiario_declarado": "otro"}).status_code, 404)


class CorreccionConVinculo(BaseVistas):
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
            persona=cls.contacto, organizacion=cls.junta, fecha_inicio=HOY)
        cls.contacto_ajeno = Persona.objects.create(rut="12.345.679-3", nombre="Contacto Ajeno")
        AsignacionDirectiva.objects.create(
            persona=cls.contacto_ajeno, organizacion=cls.junta_ajena, fecha_inicio=HOY)

    def setUp(self):
        self.client.force_login(self.funcionario)

    def _correccion_abierta(self):
        actividad = self.crear_actividad(
            organizacion=self.junta, contacto_persona=self.contacto,
            organizacion_nombre=self.junta.nombre)
        evidencia = self.crear_evidencia(actividad)
        evidencia.aprobar(self.delegado)
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url("solicitar_correccion", actividad.pk),
                                     {"motivo": "Datos equivocados (ficticio)", "revision": 1})
        self.assertEqual(respuesta.status_code, 302)
        self.client.force_login(self.funcionario)
        return actividad

    def entrega(self, actividad, **cambios):
        datos = {"revision": 2, "descripcion": "Atención corregida", "accion": "Visita",
                 "contacto": "Vecino", "telefono": "+56912345678",
                 "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro"}
        datos.update(cambios)
        return self.client.post(url("reenviar_correccion", actividad.pk), datos)

    def test_correccion_antigua_sin_ids_conserva_el_vinculo_y_la_instantanea(self):
        actividad = self._correccion_abierta()
        self.junta.nombre = "Junta Renombrada (ficticia)"
        self.junta.save()
        respuesta = self.entrega(actividad, foto=imagen_png("corregida.png"))
        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, "Junta de Vecinos Unión")

    def test_correccion_actualiza_el_vinculo_con_validacion_acotada(self):
        actividad = self._correccion_abierta()
        respuesta = self.entrega(actividad, organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto.pk)
        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual(actividad.organizacion_id, self.junta.pk)
        self.assertEqual(actividad.contacto_persona_id, self.contacto.pk)
        self.assertEqual(actividad.organizacion_nombre, "Junta de Vecinos Unión")

    def test_correccion_rechaza_organizacion_ajena_sin_cambios(self):
        actividad = self._correccion_abierta()
        respuesta = self.entrega(actividad, organizacion_id=self.junta_ajena.pk,
                                 contacto_persona_id=self.contacto_ajeno.pk)
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn(ORGANIZACION_NO_VIGENTE, str(respuesta.context["form"].errors))
        actividad.refresh_from_db()
        self.assertEqual(actividad.descripcion, "Atención a un vecino (dato ficticio)")
        self.assertEqual(actividad.correccion_activa.estado, "solicitada")

    def test_correccion_rechaza_persona_de_otra_organizacion(self):
        actividad = self._correccion_abierta()
        respuesta = self.entrega(actividad, organizacion_id=self.junta.pk,
                                 contacto_persona_id=self.contacto_ajeno.pk)
        self.assertEqual(respuesta.status_code, 409)
        self.assertIn(CONTACTO_NO_VIGENTE, str(respuesta.context["form"].errors))
        actividad.refresh_from_db()
        self.assertEqual(actividad.descripcion, "Atención a un vecino (dato ficticio)")
