"""Contratos públicos del contexto de la actividad seleccionada."""
import re

from django.urls import reverse
from django.utils import timezone

from cuentas.validadores import Rol
from .base import BaseActividades, crear_usuario, imagen_png


class RevisionContextualTests(BaseActividades):
    def setUp(self):
        self.actividad = self.crear_actividad(contacto='Contacto seleccionado', telefono='123456789')
        evidencia = self.crear_evidencia(self.actividad)
        evidencia.rechazar(self.delegado, 'Motivo seleccionado')
        evidencia.corregir(self.funcionario, imagen_png())
        hermana = self.crear_actividad(descripcion='Hermana privada')
        self.crear_evidencia(hermana).rechazar(self.delegado, 'Motivo hermano privado')
        extranjero = crear_usuario('extranjero@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        self.ajena = self.crear_actividad(funcionario=extranjero, item=self.item_otra_delegacion)
        self.crear_evidencia(self.ajena).rechazar(self.delegado_ajeno, 'Motivo extranjero privado')
        self.cola = reverse('actividades:cola_validacion')
        self.historial = reverse('actividades:historial_actividad', args=[self.actividad.pk])
        self.client.force_login(self.delegado)

    def test_historial_seleccionado_y_contacto_en_contexto(self):
        respuesta = self.client.get(self.cola, {'actividad': self.actividad.pk, 'estado': 'evidencia', 'pagina': 1})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, '<details class="revision-contacto">')
        self.assertContains(respuesta, 'Ver contacto')
        self.assertContains(respuesta, 'Contacto seleccionado', count=1)
        self.assertContains(respuesta, '123456789', count=1)
        self.assertContains(respuesta, '<dt>Responsable</dt>')
        self.assertContains(respuesta, f'href="{self.historial}"')
        self.assertContains(respuesta, '<dialog class="ui-drawer"')
        self.assertContains(respuesta, 'aria-labelledby="revision-historial-titulo"')
        self.assertContains(respuesta, f'Historial de {self.actividad.codigo}')
        self.assertContains(respuesta, 'type="button" data-drawer-close')
        self.assertContains(respuesta, 'Motivo seleccionado')
        self.assertContains(respuesta, self.delegado.get_full_name())
        cambio = self.actividad.cambios.first()
        self.assertContains(respuesta, timezone.localtime(cambio.registrado_en).strftime('%d-%m-%Y %H:%M'))
        self.assertNotContains(respuesta, 'Motivo hermano privado')
        self.assertNotContains(respuesta, 'Motivo extranjero privado')
        self.assertContains(respuesta, f'actividad={self.actividad.pk}&amp;estado=evidencia&amp;pagina=1')

    def test_contacto_no_disponible(self):
        actividad = self.crear_actividad(contacto='', telefono='')
        respuesta = self.client.get(self.cola, {'actividad': actividad.pk})
        self.assertContains(respuesta, 'Sin nombre')
        self.assertContains(respuesta, 'Sin teléfono')

    def test_historial_canonico_y_permisos(self):
        for usuario in (self.funcionario, self.delegado):
            self.client.force_login(usuario)
            respuesta = self.client.get(self.historial)
            self.assertContains(respuesta, 'Motivo seleccionado')
            self.assertContains(respuesta, 'Evidencia rechazada')
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.get(reverse('actividades:historial_actividad', args=[self.ajena.pk])).status_code, 404)
        self.assertEqual(self.client.get(self.cola, {'actividad': self.ajena.pk}).status_code, 404)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(self.historial).status_code, 403)
            self.assertEqual(self.client.get(self.cola).status_code, 403)

    def test_consulta_no_modifica_observaciones_publicas(self):
        def observable(url):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200)
            return re.sub(rb'name="csrfmiddlewaretoken" value="[^"]+"', b'name="csrfmiddlewaretoken" value="TOKEN"', response.content)

        antes_historial = observable(self.historial)
        antes_cola = observable(self.cola)
        self.assertEqual(self.client.get(self.cola, {'actividad': self.actividad.pk}).status_code, 200)
        self.assertEqual(observable(self.historial), antes_historial)
        self.assertEqual(observable(self.cola), antes_cola)
