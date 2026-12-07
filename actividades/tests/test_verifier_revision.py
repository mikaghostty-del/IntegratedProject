"""Public-route regressions discovered during independent shared-UI verification."""
import re

from django.test import Client
from django.urls import reverse

from .base import BaseActividades


def timeline(response):
    return re.search(
        r'<ol class="linea-tiempo ui-timeline">.*?</ol>',
        response.content.decode(), re.S,
    ).group()


class SharedRevisionProbeTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.activity = self.crear_actividad(
            tipo_declarado='ejecucion', beneficiario_declarado='otro')
        self.evidence = self.crear_evidencia(self.activity)
        self.score = reverse('actividades:revisar_puntaje', args=[self.activity.pk])
        self.validate = reverse('actividades:validar', args=[self.evidence.pk])
        self.history = reverse('actividades:historial_actividad', args=[self.activity.pk])
        self.inbox = reverse('actividades:cola_validacion')

    def public_snapshot(self):
        history = self.client.get(self.history)
        self.assertEqual(history.status_code, 200)
        detail = self.client.get(self.inbox, {'actividad': self.activity.pk})
        self.assertEqual(detail.status_code, 200)
        html = re.sub(r'name="csrfmiddlewaretoken" value="[^"]+"',
                      'name="csrfmiddlewaretoken" value="TOKEN"', detail.content.decode())
        home = self.client.get(reverse('cuentas:inicio'))
        self.assertEqual(home.status_code, 200)
        return timeline(history), html, dict(home.context['conteos']), home.context['mesa']['cantidad']

    def test_rejections_and_csrf_leave_public_state_unchanged(self):
        before = self.public_snapshot()
        for data, status, text in [
            ({'accion': 'inventada'}, 400, 'Acción desconocida.'),
            ({'accion': 'aprobar', 'revision': 'abc'}, 400, 'Revisión inválida.'),
            ({'accion': 'rechazar', 'observacion': '  ', 'mesa': '1'}, 200, 'El rechazo exige un motivo.'),
        ]:
            with self.subTest(data=data):
                response = self.client.post(self.validate, data)
                self.assertContains(response, text, status_code=status)
                if status == 400:
                    self.assertEqual(response.content.decode(), text)
                self.assertEqual(self.public_snapshot(), before)
        protected = Client(enforce_csrf_checks=True)
        protected.force_login(self.delegado)
        self.assertEqual(protected.post(self.validate, {'accion': 'aprobar'}).status_code, 403)
        self.assertEqual(self.public_snapshot(), before)
        self.evidence.aprobar(self.delegado)
        before = self.public_snapshot()
        response = self.client.post(self.score, {
            'revision': 1, 'tipo': 'preparacion', 'beneficiario': 'otro',
            'puntuar': 'si', 'mesa': '1',
        })
        self.assertContains(response, 'Esta gestión está excluida del puntaje.', status_code=409)
        self.assertContains(response, '<option value="preparacion" selected>', status_code=409)
        self.assertContains(response, 'name="mesa" value="1"', status_code=409)
        self.assertEqual(self.public_snapshot(), before)

    def test_owner_delegate_and_drawer_share_real_chronology_and_protected_links(self):
        self.evidence.aprobar(self.delegado)
        response = self.client.post(
            reverse('actividades:solicitar_correccion', args=[self.activity.pk]),
            {'revision': 1, 'motivo': 'Aclarar la atención'},
        )
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.funcionario)
        response = self.client.post(
            reverse('actividades:reenviar_correccion', args=[self.activity.pk]), {
                'revision': 2, 'descripcion': 'Atención corregida', 'accion': 'Visita',
                'contacto': 'Vecino', 'telefono': '+56912345678',
                'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro',
            })
        self.assertEqual(response.status_code, 302)
        owner = self.client.get(self.history)
        self.assertEqual(owner.status_code, 200)
        self.client.force_login(self.delegado)
        delegate = self.client.get(self.history)
        drawer = self.client.get(self.inbox, {
            'actividad': self.activity.pk, 'estado': 'evidencia', 'pagina': 1})
        self.assertEqual(delegate.status_code, 200)
        self.assertEqual(drawer.status_code, 200)
        self.assertEqual(timeline(owner), timeline(delegate))
        self.assertEqual(timeline(owner), timeline(drawer))
        for text in ('Aclarar la atención', 'Atención corregida',
                     'Foto anterior a la solicitud', 'Foto de versión', 'Descripción'):
            self.assertContains(owner, text)
        links = re.findall(r'href="([^"]+)"', timeline(owner))
        self.assertEqual(len(links), 2)
        for user, expected in ((self.funcionario, 200), (self.delegado, 200),
                               (self.delegado_ajeno, 404)):
            self.client.force_login(user)
            for link in links:
                response = self.client.get(link)
                self.assertEqual(response.status_code, expected)
                response.close()
        self.client.force_login(self.delegado)
        self.assertEqual(self.public_snapshot(), self.public_snapshot())
