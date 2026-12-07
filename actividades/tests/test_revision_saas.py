"""Contratos públicos de presentación de la mesa de revisión."""
from django.urls import reverse

from .base import BaseActividades


class RevisionSaasTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.actividad = self.crear_actividad(tipo_declarado='ejecucion', beneficiario_declarado='otro')
        self.evidencia = self.crear_evidencia(self.actividad)
        self.cola = reverse('actividades:cola_validacion')
        self.detalle = f'{self.cola}?actividad={self.actividad.pk}'
        self.validar = reverse('actividades:validar', args=[self.evidencia.pk])
        self.puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])

    def test_recursos_compartidos_en_consumidores(self):
        self.evidencia.aprobar(self.delegado)
        for url in (self.detalle, self.validar, self.puntaje):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'agenda/ui-components.css?v=revision-saas-2')
                self.assertContains(response, 'agenda/revision.js')
                self.assertContains(response, 'ui-panel')

    def test_jerarquia_compacta_y_enlaces_de_contexto(self):
        response = self.client.get(self.detalle)
        self.assertContains(response, '<h1>Revisión</h1>')
        self.assertNotContains(response, 'class="hero"')
        self.assertContains(response, 'ui-row')
        self.assertContains(response, 'ui-button ui-button--text')
        self.assertNotContains(response, 'La aprobación de evidencia no asigna puntaje')

    def test_feedback_usa_region_existente_sin_anuncios_adicionales(self):
        response = self.client.get(self.detalle)
        self.assertContains(response, 'agenda/revision.js')
        self.assertNotContains(response, 'aria-live=')
        self.assertNotContains(response, 'role="status"')

    def test_feedback_real_despues_de_aprobar_usa_region_existente(self):
        response = self.client.post(self.validar, {
            'accion': 'aprobar', 'revision': 1, 'mesa': '1',
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="swal-pila"', count=1)
        self.assertContains(response, 'role="status"', count=1)
        self.assertContains(response, 'agenda/revision.js')
        self.assertNotContains(response, 'aria-live=')

    def test_detalle_compacto_y_acciones_secundarias(self):
        self.evidencia.aprobar(self.delegado)
        response = self.client.get(self.detalle)
        self.assertContains(response, '<dl class="revision-meta">')
        self.assertContains(response, '<dt>Responsable</dt>')
        self.assertContains(response, self.actividad.codigo)
        self.assertContains(response, self.actividad.descripcion)
        self.assertContains(response, 'ui-status')
        self.assertContains(response, 'Declaración: Ejecución · Otra persona', count=1)
        correccion = reverse('actividades:solicitar_correccion', args=[self.actividad.pk])
        self.assertContains(response, f'class="ui-button ui-button--text" href="{correccion}"')
        self.assertEqual(self.client.post(self.puntaje, {
            'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro',
            'puntuar': 'no', 'mesa': '1',
        }).status_code, 302)
        response = self.client.get(self.detalle)
        self.assertContains(response, f'class="ui-button ui-button--text" href="{self.puntaje}"')
        self.assertContains(response, 'Decisión guardada: No puntúa')

    def test_controles_compartidos_en_puntaje_inline_y_canonico(self):
        self.evidencia.aprobar(self.delegado)
        for url in (self.detalle, self.puntaje):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'revision-opcion ui-radio', count=2)
                self.assertContains(response, 'revision-campo ui-field', count=2)
                self.assertContains(response, 'ui-button ui-button--primary')
                self.assertContains(response, 'name="puntuar"', count=2)
                self.assertNotContains(response, 'checked')

    def test_seleccion_y_acciones_reales(self):
        response = self.client.get(self.detalle)
        self.assertContains(response, 'aria-current="true"')
        self.assertContains(response, f'action="{self.validar}"')
        self.assertContains(response, 'name="mesa" value="1"')
        self.assertContains(response, 'name="accion" value="aprobar"')
        self.assertContains(response, 'name="accion" value="rechazar"')
        self.assertContains(response, reverse('actividades:historial_actividad', args=[self.actividad.pk]))
