"""Contrato renderizado del autocompletado comunal visible (T2, S2).

Sin navegador: verifica el HTML renderizado de los dos ingresos con vínculo
comunal (ingreso unificado del funcionario y solicitud nueva del delegado):
controles nativos accesibles (input + datalist), los campos ocultos del POST
que ya valida el backend, las URLs acotadas del catálogo en atributos data-*
y el script de mejora progresiva. El comportamiento HTTP del vínculo sigue
_contrato_ por ``test_vinculos_comunales``: la interfaz no cambia la
validación ni la persistencia.
"""
import re
from unittest.mock import patch

from django.urls import reverse

from organizacion.models import OrganizacionComunitaria

from .test_vistas import BaseVistas, url


class ContratoAutocompletado(BaseVistas):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre="Junta de Vecinos Unión (ficticia)", delegacion=cls.delegacion)

    # ------------------------------------------------------------ apoyos

    def _html(self, ruta):
        respuesta = self.client.get(ruta)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode("utf-8")

    def _afirma_contrato(self, html):
        self.assertRegex(
            html, r'<script[^>]*actividades/vinculos-comunales\.js[^>]*></script>',
            "Falta el script de mejora progresiva del autocompletado.")
        # Los campos ocultos del vínculo deben seguir viajando en el POST.
        self.assertRegex(html, r'<input[^>]*type="hidden"[^>]*name="organizacion_id"')
        self.assertRegex(html, r'<input[^>]*type="hidden"[^>]*name="contacto_persona_id"')
        # Control visible nativo adjudicado por atributo list (sin ARIA propia).
        self.assertIn('id="vinculo-organizacion"', html)
        self.assertIn('list="vinculo-lista-organizaciones"', html)
        self.assertIn('<datalist id="vinculo-lista-organizaciones"></datalist>', html)
        self.assertIn('id="vinculo-contacto"', html)
        self.assertIn('list="vinculo-lista-contactos"', html)
        self.assertIn('<datalist id="vinculo-lista-contactos"></datalist>', html)
        self.assertIn('<label for="vinculo-organizacion">', html)
        self.assertIn('<label for="vinculo-contacto">', html)
        self.assertRegex(html, r'aria-live="polite"[^>]*data-vinculo-estado|'
                               r'data-vinculo-estado[^>]*aria-live="polite"',
                         "Falta el estado accesible del autocompletado.")
        # El texto visible no viaja como campo del formulario.
        visible = re.search(r'<input[^>]*id="vinculo-organizacion"[^>]*>', html)
        self.assertIsNotNone(visible)
        self.assertNotIn('name=', visible.group(0))
        # URLs acotadas del catálogo (delegación vigente y contactos por organización).
        organizaciones = re.search(r'data-sugerencias-org="([^"]+)"', html)
        self.assertIsNotNone(organizaciones, "Falta la URL de organizaciones.")
        self.assertEqual(organizaciones.group(1), reverse("organizacion:sugerencias_actividad"))
        contactos = re.search(r'data-sugerencias-contactos="([^"]+)"', html)
        self.assertIsNotNone(contactos, "Falta la URL de contactos.")
        self.assertEqual(
            contactos.group(1), reverse("organizacion:contactos_actividad", args=[0]))

    # --------------------------------------------------------- contrato

    def test_ingreso_unificado_renderiza_el_autocompletado(self):
        self.entrar(self.funcionario)
        self._afirma_contrato(self._html(url("registrar")))

    def test_solicitud_nueva_renderiza_el_autocompletado(self):
        self.entrar(self.delegado)
        self._afirma_contrato(self._html(reverse("actividades:solicitud_nueva")))

    def test_error_del_post_conserva_el_identificador_vinculado(self):
        """Un POST rechazado por otros campos no pierde el id elegido."""
        self.entrar(self.funcionario)
        datos = {"fecha": "2026-10-15", "item": "", "descripcion": "", "accion": "",
                 "contacto": "", "telefono": "", "tipo_declarado": "ejecucion",
                 "beneficiario_declarado": "otro", "junta_vecinos": "", "dependencia": "",
                 "territorio": "", "origen": "", "area_persona": "",
                 "organizacion_id": self.junta.pk}
        respuesta = self.client.post(url("registrar"), datos)
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode("utf-8")
        self.assertRegex(
            html, r'name="organizacion_id"[^>]*value="%d"' % self.junta.pk,
            "El id de la organización elegida se perdió al re-renderizar el formulario.")
