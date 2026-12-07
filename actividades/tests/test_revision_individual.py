"""Contratos de las revisiones individuales canónicas."""
from django.urls import reverse

from .base import BaseActividades


class RevisionIndividualTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.actividad = self.crear_actividad(tipo_declarado='ejecucion', beneficiario_declarado='otro')
        self.evidencia = self.crear_evidencia(self.actividad)
        self.validar = reverse('actividades:validar', args=[self.evidencia.pk])
        self.puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])

    def test_evidencia_get_y_rechazo_invalido(self):
        respuesta = self.client.get(self.validar)
        self.assertTemplateUsed(respuesta, 'actividades/revision_individual.html')
        self.assertContains(respuesta, self.actividad.codigo)
        self.assertContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
        respuesta = self.client.post(self.validar, {'accion': 'rechazar', 'observacion': '   ', 'revision': 1, 'mesa': '1'})
        self.assertTemplateUsed(respuesta, 'actividades/revision_individual.html')
        self.assertContains(respuesta, 'El rechazo exige un motivo.')
        self.assertContains(respuesta, '>   </textarea>')
        self.assertContains(respuesta, 'name="mesa" value="1"')
        self.evidencia.refresh_from_db()
        self.assertEqual(self.evidencia.estado, 'pendiente')

    def test_puntaje_get_y_conflicto_conservan_elecciones(self):
        self.evidencia.aprobar(self.delegado)
        respuesta = self.client.get(self.puntaje)
        self.assertTemplateUsed(respuesta, 'actividades/revision_individual.html')
        self.assertContains(respuesta, self.actividad.contacto)
        self.assertNotContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
        respuesta = self.client.post(self.puntaje, {'revision': 1, 'tipo': 'preparacion', 'beneficiario': 'otro', 'puntuar': 'si', 'mesa': '1'})
        self.assertTemplateUsed(respuesta, 'actividades/revision_individual.html')
        self.assertContains(respuesta, 'Esta gestión está excluida del puntaje.', status_code=409)
        self.assertContains(respuesta, '<option value="preparacion" selected>', status_code=409)
        self.assertContains(respuesta, '<option value="otro" selected>', status_code=409)
        self.assertContains(respuesta, 'name="mesa" value="1"', status_code=409)
        self.assertContains(respuesta, 'name="revision" value="1"', status_code=409)
        self.assertEqual(respuesta.context['form']['puntuar'].value(), 'si')
        self.actividad.refresh_from_db()
        self.assertIsNone(self.actividad.puntuar)
        self.assertEqual(self.actividad.revision_puntaje, 1)
