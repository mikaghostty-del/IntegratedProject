"""Presentación pública de los formularios de revisión."""
from django.urls import reverse
from .base import BaseActividades


class FormulariosRevisionTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.actividad = self.crear_actividad(tipo_declarado='ejecucion', beneficiario_declarado='otro')
        self.evidencia = self.crear_evidencia(self.actividad)
        self.cola = reverse('actividades:cola_validacion')
        self.detalle = f'{self.cola}?actividad={self.actividad.pk}'
        self.puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        self.validar = reverse('actividades:validar', args=[self.evidencia.pk])

    def test_puntaje_identidad_criterios_conocidos_y_decision_neutra(self):
        self.evidencia.aprobar(self.delegado)
        for url in (self.detalle, self.puntaje):
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                self.assertContains(respuesta, 'Puntaje para')
                self.assertContains(respuesta, self.funcionario.get_full_name())
                self.assertContains(respuesta, 'La persona atendida no recibe el puntaje')
                self.assertContains(respuesta, '<details class="revision-criterios">')
                self.assertContains(respuesta, 'Criterios de la gestión')
                self.assertContains(respuesta, 'Tipo de gestión')
                self.assertContains(respuesta, 'Persona atendida')
                self.assertContains(respuesta, 'Declaración: Ejecución · Otra persona')
                self.assertNotContains(respuesta, 'name="funcionario"')
                self.assertNotContains(respuesta, 'checked')
                self.assertContains(respuesta, 'name="puntuar"', count=2)

    def test_historica_abre_criterios_y_error_retiene_elecciones(self):
        self.actividad.tipo_declarado = ''
        self.actividad.beneficiario_declarado = ''
        self.actividad.save()
        self.evidencia.aprobar(self.delegado)
        for url in (self.detalle, self.puntaje):
            self.assertContains(self.client.get(url), '<details class="revision-criterios" open>')
        respuesta = self.client.post(self.puntaje, {'revision': 1, 'tipo': 'preparacion', 'beneficiario': 'otro', 'puntuar': 'si', 'mesa': '1'})
        self.assertContains(respuesta, '<details class="revision-criterios" open>', status_code=409)
        self.assertContains(respuesta, '<option value="preparacion" selected>', status_code=409)
        self.assertContains(respuesta, 'Esta gestión está excluida del puntaje.', status_code=409)
        self.assertEqual(respuesta.context['form']['puntuar'].value(), 'si')

    def test_criterios_faltantes_se_validan_y_abren_en_servidor(self):
        self.evidencia.aprobar(self.delegado)
        respuesta = self.client.post(self.puntaje, {'revision': 1, 'tipo': '', 'beneficiario': '', 'puntuar': 'no'})
        self.assertContains(respuesta, '<details class="revision-criterios" open>')
        self.assertContains(respuesta, 'Este campo es obligatorio.', count=2)
        self.assertEqual(respuesta.context['form']['puntuar'].value(), 'no')

    def test_evidencia_etiqueta_ayuda_y_acciones_en_ambas_pantallas(self):
        for url in (self.detalle, self.validar):
            with self.subTest(url=url):
                respuesta = self.client.get(url)
                self.assertContains(respuesta, 'for="revision-observacion"')
                self.assertContains(respuesta, 'id="revision-observacion"')
                self.assertContains(respuesta, 'Obligatoria para rechazar')
                self.assertContains(respuesta, 'value="aprobar"')
                self.assertContains(respuesta, 'value="rechazar"')
                self.assertContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
