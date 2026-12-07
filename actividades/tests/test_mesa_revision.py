"""Contratos públicos de la mesa de revisión."""
from django.urls import reverse
from .base import BaseActividades, crear_usuario
from cuentas.validadores import Rol


class MesaRevisionTests(BaseActividades):
    def setUp(self):
        self.actividad = self.crear_actividad()
        self.evidencia = self.crear_evidencia(self.actividad)
        self.cola = reverse('actividades:cola_validacion')
        self.detalle = f'{self.cola}?actividad={self.actividad.pk}'
        self.client.force_login(self.delegado)

    def test_seleccion_muestra_detalle_y_foto_protegida(self):
        respuesta = self.client.get(self.detalle)
        self.assertContains(respuesta, self.actividad.descripcion)
        self.assertContains(respuesta, self.actividad.accion)
        self.assertContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
        self.assertContains(respuesta, reverse('actividades:validar', args=[self.evidencia.pk]))

    def test_seleccion_ajena_no_revela_datos(self):
        otro = crear_usuario('externo@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        ajena = self.crear_actividad(funcionario=otro, item=self.item_otra_delegacion, descripcion='Texto privado')
        respuesta = self.client.get(self.cola, {'actividad': ajena.pk})
        self.assertEqual(respuesta.status_code, 404)
        self.assertNotContains(respuesta, 'Texto privado', status_code=404)

    def test_decision_neutra_y_post_canonico(self):
        self.evidencia.aprobar(self.delegado)
        respuesta = self.client.get(self.detalle)
        self.assertContains(respuesta, 'type="radio"', count=2)
        self.assertContains(respuesta, 'Puntúa')
        self.assertContains(respuesta, 'No puntúa')
        self.assertNotContains(respuesta, 'checked')
        url = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        datos = {'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro', 'puntuar': 'si'}
        self.assertRedirects(self.client.post(url, datos), self.cola)

    def test_correccion_activa_muestra_motivo_y_bloquea_puntaje(self):
        self.evidencia.aprobar(self.delegado)
        url = reverse('actividades:solicitar_correccion', args=[self.actividad.pk])
        self.assertEqual(self.client.post(url, {'revision': 1, 'motivo': 'Aclarar contexto'}).status_code, 302)
        respuesta = self.client.get(self.detalle)
        self.assertContains(respuesta, 'Aclarar contexto')
        self.assertContains(respuesta, 'Solicitada')
        self.assertNotContains(respuesta, 'name="puntuar"')
        historial = reverse('actividades:historial_actividad', args=[self.actividad.pk])
        antes = [registro.pk for registro in self.client.get(historial).context['registros']]
        puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        self.assertEqual(self.client.post(puntaje, {'revision': 2, 'tipo': 'ejecucion', 'beneficiario': 'otro', 'puntuar': 'si'}).status_code, 409)
        self.assertEqual([registro.pk for registro in self.client.get(historial).context['registros']], antes)

    def test_retorno_mesa_y_retorno_original(self):
        url = reverse('actividades:validar', args=[self.evidencia.pk])
        self.assertRedirects(self.client.post(url, {'accion': 'aprobar', 'mesa': '1', 'revision': 1}), self.detalle)
        otra = self.crear_evidencia(self.crear_actividad())
        self.assertRedirects(self.client.post(reverse('actividades:validar', args=[otra.pk]), {'accion': 'aprobar'}), self.cola)

    def test_periodo_cerrado_solo_consulta(self):
        self.evidencia.aprobar(self.delegado)
        self.periodo.abierto = False
        self.periodo.save()
        respuesta = self.client.get(self.detalle)
        self.assertContains(respuesta, 'Período cerrado')
        self.assertContains(respuesta, reverse('actividades:historial_actividad', args=[self.actividad.pk]))
        self.assertNotContains(respuesta, 'name="puntuar"')
        self.assertNotContains(respuesta, 'name="accion"')
        self.assertNotContains(respuesta, reverse('actividades:revisar_puntaje', args=[self.actividad.pk]))

    def test_seleccion_invalida_controlada(self):
        for valor in ('', '-1', 'abc', '９', '9' * 100):
            with self.subTest(valor=valor):
                self.assertEqual(self.client.get(self.cola, {'actividad': valor}).status_code, 404)

    def test_correccion_enviada_token_motivo_y_puntaje_suspendido(self):
        self.evidencia.aprobar(self.delegado)
        solicitud = reverse('actividades:solicitar_correccion', args=[self.actividad.pk])
        self.assertEqual(self.client.post(solicitud, {'revision': 1, 'motivo': 'Aclarar visita'}).status_code, 302)
        self.client.force_login(self.funcionario)
        envio = reverse('actividades:reenviar_correccion', args=[self.actividad.pk])
        datos = {'revision': 2, 'descripcion': 'Visita corregida', 'accion': 'Visita',
                 'contacto': 'Vecino', 'telefono': '+56912345678',
                 'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro'}
        self.assertEqual(self.client.post(envio, datos).status_code, 302)
        self.client.force_login(self.delegado)
        detalle = self.client.get(self.detalle)
        self.assertContains(detalle, 'Aclarar visita')
        self.assertContains(detalle, 'Enviada')
        self.assertContains(detalle, 'name="revision" value="3"')
        self.assertNotContains(detalle, 'name="puntuar"')
        validacion = reverse('actividades:validar', args=[self.evidencia.pk])
        conflicto = self.client.post(validacion, {'revision': 2, 'accion': 'rechazar',
            'observacion': 'Revisar contexto', 'mesa': '1'})
        self.assertContains(conflicto, 'name="observacion" rows="3" id="revision-observacion" aria-describedby="revision-observacion-ayuda revision-evidencia-error">Revisar contexto</textarea>', status_code=409)
        self.assertContains(conflicto, 'name="mesa" value="1"', status_code=409)
        puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        self.assertEqual(self.client.post(puntaje, {'revision': 3, 'tipo': 'ejecucion',
            'beneficiario': 'otro', 'puntuar': 'si', 'mesa': '1'}).status_code, 409)
        self.assertRedirects(self.client.post(reverse('actividades:validar', args=[self.evidencia.pk]),
            {'revision': 3, 'accion': 'aprobar', 'mesa': '1'}), self.detalle)
        self.assertContains(self.client.get(self.detalle), 'name="puntuar"', count=2)

    def test_error_evidencia_conserva_observacion_y_contexto(self):
        url = reverse('actividades:validar', args=[self.evidencia.pk])
        respuesta = self.client.post(url, {'accion': 'rechazar', 'observacion': '   ', 'revision': 1, 'mesa': '1'})
        self.assertContains(respuesta, 'El rechazo exige un motivo.')
        self.assertContains(respuesta, 'name="observacion" rows="3" id="revision-observacion" aria-describedby="revision-observacion-ayuda revision-evidencia-error">   </textarea>')
        self.assertContains(respuesta, 'name="mesa" value="1"')
        self.assertContains(respuesta, self.actividad.codigo)

    def test_error_puntaje_retiene_campos_y_no_modifica_historial_ni_contadores(self):
        self.evidencia.aprobar(self.delegado)
        historial = reverse('actividades:historial_actividad', args=[self.actividad.pk])
        antes = [r.pk for r in self.client.get(historial).context['registros']]
        inicio = reverse('cuentas:inicio')
        cantidad = self.client.get(inicio).context['mesa']['cantidad']
        url = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        respuesta = self.client.post(url, {'revision': 1, 'tipo': 'preparacion',
            'beneficiario': 'otro', 'puntuar': 'si', 'mesa': '1'})
        self.assertContains(respuesta, 'Esta gestión está excluida del puntaje.', status_code=409)
        self.assertContains(respuesta, '<option value="preparacion" selected>', status_code=409)
        self.assertContains(respuesta, '<option value="otro" selected>', status_code=409)
        self.assertContains(respuesta, 'value="si"', status_code=409)
        self.assertContains(respuesta, 'name="mesa" value="1"', status_code=409)
        self.assertEqual(respuesta.context['form']['puntuar'].value(), 'si')
        self.assertEqual([r.pk for r in self.client.get(historial).context['registros']], antes)
        self.assertEqual(self.client.get(inicio).context['mesa']['cantidad'], cantidad)
        detalle = self.client.get(self.detalle)
        self.assertContains(detalle, 'name="revision" value="1"')
        self.assertNotContains(detalle, 'checked')

    def test_retorno_puntaje_mesa_y_legacy(self):
        self.evidencia.aprobar(self.delegado)
        datos = {'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro', 'puntuar': 'si'}
        url = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        self.assertRedirects(self.client.post(url, dict(datos, mesa='1', next='https://externo.invalid/')), self.detalle)
        otra = self.crear_actividad()
        self.crear_evidencia(otra).aprobar(self.delegado)
        self.assertRedirects(self.client.post(reverse('actividades:revisar_puntaje', args=[otra.pk]), datos), self.cola)

    def test_puntaje_y_evidencias_accesibles_en_todas_las_paginas(self):
        self.evidencia.aprobar(self.delegado)
        actividades = [self.actividad]
        for _ in range(21):
            actividad = self.crear_actividad()
            self.crear_evidencia(actividad).aprobar(self.delegado)
            actividades.append(actividad)
        for _ in range(21):
            self.crear_evidencia(self.crear_actividad())
        respuesta = self.client.get(self.cola)
        self.assertEqual(len(respuesta.context['pagina'].object_list), 20)
        self.assertEqual(respuesta.context['pagina'].paginator.count, 43)
        for estado, total in [('puntaje', 22), ('evidencia', 21)]:
            with self.subTest(estado=estado):
                primera = self.client.get(self.cola, {'estado': estado})
                segunda = self.client.get(self.cola, {'estado': estado, 'pagina': 2})
                self.assertEqual(len(primera.context['pagina'].object_list), 20)
                self.assertEqual(len(segunda.context['pagina'].object_list), total - 20)
                self.assertContains(primera, f'estado={estado}&amp;pagina=2')
                for actividad in segunda.context['pagina']:
                    self.assertContains(segunda, f'actividad={actividad.pk}&amp;estado={estado}&amp;pagina=2')
                    detalle = self.client.get(self.cola, {'actividad': actividad.pk, 'estado': estado, 'pagina': 2})
                    if estado == 'puntaje':
                        self.assertContains(detalle, reverse('actividades:revisar_puntaje', args=[actividad.pk]))
                    else:
                        self.assertContains(detalle, reverse('actividades:validar', args=[actividad.evidencia.pk]))
