"""The default completed detail reflects the saved decision, not a new form."""
from django.urls import reverse

from .base import BaseActividades


class MesaEstadoGuardadoTests(BaseActividades):
    def test_decision_guardada_se_muestra_sin_formulario_neutro(self):
        self.client.force_login(self.delegado)
        cola = reverse('actividades:cola_validacion')
        for decision, etiqueta in [('si', 'Puntúa'), ('no', 'No puntúa')]:
            with self.subTest(decision=decision):
                actividad = self.crear_actividad()
                evidencia = self.crear_evidencia(actividad)
                validar = reverse('actividades:validar', args=[evidencia.pk])
                puntaje = reverse('actividades:revisar_puntaje', args=[actividad.pk])
                detalle = f'{cola}?actividad={actividad.pk}'
                self.assertEqual(self.client.post(validar, {
                    'accion': 'aprobar', 'revision': 1,
                }).status_code, 302)
                respuesta = self.client.post(puntaje, {
                    'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro',
                    'puntuar': decision, 'mesa': '1',
                })
                self.assertRedirects(respuesta, detalle, fetch_redirect_response=False)
                respuesta = self.client.get(detalle)
                self.assertEqual(respuesta.status_code, 200)
                self.assertNotContains(respuesta, 'name="puntuar"')
                self.assertNotContains(respuesta, 'Guardar decisión')
                self.assertContains(respuesta, f'Decisión guardada: {etiqueta}')
                self.assertContains(respuesta, 'Tipo de gestión: Ejecución')
                self.assertContains(respuesta, 'Persona atendida: Otra persona')
                self.assertContains(respuesta, f'href="{puntaje}"')
                # Intentional standalone re-review is an existing public capability.
                explicita = self.client.get(puntaje)
                self.assertEqual(explicita.status_code, 200)
                self.assertContains(explicita, 'name="puntuar"')
