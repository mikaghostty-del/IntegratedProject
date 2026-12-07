"""Contrato HTTP de la mesa municipal, sin datos de demostración."""
from django.urls import reverse
from agenda.tests.test_tubo_delegacion import TuboDelegacionTests


class TuboReferenciaTests(TuboDelegacionTests):
    def test_destinos_especificos_de_la_ficha(self):
        from .test_tubo_delegacion import Tags
        url = reverse('actividades:solicitud_detalle', args=[self.peer.pk])
        for usuario in (self.delegado, self.par):
            self.client.force_login(usuario)
            for estado, ancla in (('ingresado', 'actualizar-avance'),
                                  ('por_verificar', 'historial-seguimiento'),
                                  ('realizado', 'historial-seguimiento')):
                self.peer.estado = estado
                self.peer.actividad = self.act if estado == 'realizado' else None
                self.peer.save(update_fields=['estado', 'actividad'])
                html = self.abrir().content.decode().split(
                    f'<template id="tubo-ficha-{self.peer.pk}">')[1].split('</template>')[0]
                destinos = [a['href'] for tag, a in Tags(html).tags if tag == 'a']
                self.assertEqual(destinos.count(url), 1, destinos)
                self.assertIn(url + '#' + ancla, destinos)
                detalle = self.client.get(url)
                self.assertContains(detalle, f'id="{ancla}"')
        self.client.force_login(self.funcionario)
        self.assertNotContains(self.abrir(), url)

    def test_composicion_referencia_y_filtros_reales(self):
        for usuario in (self.funcionario, self.delegado):
            self.client.force_login(usuario)
            r = self.abrir()
            for texto in ('Realizadas', 'N.º / ingreso', 'Actividad / solicitud / problema',
                          'Solicitante / territorio', 'Compromiso / plazo', 'Estado / evidencia',
                          'href="?seccion=tubo" aria-current="page"',
                          'href="?seccion=compromisos"', 'Sin informar',
                          'name="solicitud_busqueda"', 'name="solicitud_funcionario"',
                          'name="solicitud_territorio"', 'name="solicitud_origen"',
                          'name="solicitud_area"'):
                self.assertContains(r, texto)
            # S23b: los pestañas históricas ya no aparecen para ningún rol.
            self.assertNotContains(r, 'href="?seccion=realizadas"')
            self.assertNotContains(r, 'href="?seccion=mis"')
            self.assertNotContains(r, 'Contacto histórico colega')
            self.assertContains(r, '<aside id="tubo-ficha" class="tubo-ficha" aria-labelledby="tubo-ficha-titulo" hidden>')
            self.assertContains(r, 'id="tubo-ficha-cerrar"')
            historico = self.abrir(seccion='realizadas')
            self.assertContains(historico, 'Contacto histórico colega')
            self.assertNotContains(historico, 'name="solicitud_busqueda"')
            self.assertNotContains(historico, f'id="tubo-ficha-{self.peer.pk}"')
            if usuario == self.funcionario:
                for nombre, pk in (('solicitud_detalle', self.peer.pk),
                                   ('archivo_evidencia', self.evidencia.pk),
                                   ('validar', self.evidencia.pk)):
                    ruta = reverse('actividades:' + nombre, args=[pk])
                    self.assertNotContains(r, ruta)
                    self.assertNotContains(historico, ruta)

    def test_revision_solo_delegado_foto_y_estado_pendiente(self):
        self.client.force_login(self.delegado)
        url = reverse('actividades:solicitud_detalle', args=[self.peer.pk]) + '#revision-evidencia'
        self.assertNotContains(self.abrir(), url)
        self.peer.estado = 'por_verificar'
        self.peer.save(update_fields=['estado'])
        self.assertContains(self.abrir(), url)
        self.peer.foto = ''
        self.peer.save(update_fields=['foto'])
        self.assertNotContains(self.abrir(), url)
        self.client.force_login(self.par)
        self.assertNotContains(self.abrir(), 'Revisar evidencia')
        self.client.force_login(self.funcionario)
        self.assertNotContains(self.abrir(), url)

    def test_ultimo_movimiento_autorizado_y_valores_filtros(self):
        from actividades.solicitudes import MovimientoSolicitud
        MovimientoSolicitud.objects.create(solicitud=self.peer, actor=self.par,
                                            detalle='Avance privado verificable')
        self.peer.territorio = 'Sector municipal'
        self.peer.area_persona = 'Equipo municipal'
        self.peer.origen = 'interna_municipal'
        self.peer.save(update_fields=['territorio', 'area_persona', 'origen'])
        datos = dict(solicitud_busqueda='Contacto colega', solicitud_territorio='municipal',
                     solicitud_area='Equipo', solicitud_origen='interna_municipal',
                     solicitud_funcionario=str(self.par.pk))
        self.client.force_login(self.delegado)
        r = self.abrir(**datos)
        self.assertContains(r, 'Avance privado verificable')
        for valor in ('Contacto colega', 'municipal', 'Equipo'):
            self.assertContains(r, f'value="{valor}"')
        self.assertContains(r, '<option value="interna_municipal" selected>Interna municipal</option>', html=True)
        self.client.force_login(self.funcionario)
        self.assertNotContains(self.abrir(), 'Avance privado verificable')
        self.client.force_login(self.par)
        self.assertContains(self.abrir(), 'Avance privado verificable')
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            r = self.abrir()
            for texto in ('Avance privado verificable', 'solicitud_funcionario',
                          'solicitud_territorio', 'solicitud_busqueda', 'tubo-ficha-'):
                self.assertNotContains(r, texto)

    def test_leyenda_semantica_de_plazos(self):
        for usuario in (self.funcionario, self.delegado):
            self.client.force_login(usuario)
            r = self.abrir()
            self.assertContains(r, 'aria-label="Leyenda de plazos"')
            for texto in ('Atención', 'Hasta 7 días', 'Trabajo ejecutado'):
                self.assertContains(r, texto)

    def test_trazabilidad_solo_eventos_reales_y_autorizados(self):
        from actividades.solicitudes import MovimientoSolicitud
        from django.utils import timezone

        def ficha(respuesta):
            return respuesta.content.decode().split(
                f'<template id="tubo-ficha-{self.peer.pk}">')[1].split('</template>')[0]

        self.client.force_login(self.delegado)
        html = ficha(self.abrir())
        self.assertIn('aria-label="Trazabilidad de la solicitud"', html)
        self.assertEqual(html.count('data-evento="ingreso"'), 1)
        self.assertNotIn('data-evento="movimiento"', html)
        self.assertIn(timezone.localtime(self.peer.creada_en).strftime('%d-%m-%Y %H:%M'), html)
        movimiento = MovimientoSolicitud.objects.create(
            solicitud=self.peer, actor=self.par, detalle='Movimiento cronológico privado')
        for usuario in (self.delegado, self.par):
            self.client.force_login(usuario)
            html = ficha(self.abrir())
            self.assertEqual(html.count('data-evento="ingreso"'), 1)
            self.assertEqual(html.count('data-evento="movimiento"'), 1)
            self.assertIn('Movimiento cronológico privado', html)
            self.assertIn(timezone.localtime(movimiento.creada_en).strftime('%d-%m-%Y %H:%M'), html)
        self.client.force_login(self.funcionario)
        html = ficha(self.abrir())
        self.assertEqual(html.count('data-evento="ingreso"'), 1)
        self.assertNotIn('data-evento="movimiento"', html)
        self.assertNotIn('Movimiento cronológico privado', html)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            self.assertNotContains(self.abrir(), 'Trazabilidad de la solicitud')

    def test_revision_historica_solo_pendiente(self):
        self.client.force_login(self.delegado)
        url = reverse('actividades:validar', args=[self.evidencia.pk])
        # T7/S8: any published (ingresa_agenda=True) performed activity now shows
        # regardless of evidence state, with its own label; the review access in
        # the completed section stays pendiente-only.
        cola = reverse('actividades:cola_validacion')
        for estado in ('pendiente', 'aprobada', 'rechazada'):
            pendiente = self.crear_actividad(
                ingresa_agenda=True, descripcion=f'Revisión centinela {estado}')
            evidencia = self.crear_evidencia(pendiente)
            revisar = reverse('actividades:validar', args=[evidencia.pk])
            if estado == 'aprobada':
                evidencia.aprobar(self.delegado)
            elif estado == 'rechazada':
                evidencia.rechazar(self.delegado, 'Revisar antecedente')
            realizadas = self.abrir(seccion='realizadas')
            self.assertContains(realizadas, self.act.codigo)
            self.assertNotContains(realizadas, url)
            bandeja = self.client.get(cola)
            self.assertContains(realizadas, f'Revisión centinela {estado}')
            if estado == 'pendiente':
                self.assertContains(realizadas, revisar)
                self.assertContains(bandeja, f'actividad={pendiente.pk}&amp;estado=')
                detalle = self.client.get(cola, {'actividad': pendiente.pk})
                self.assertContains(detalle, revisar)
                self.assertContains(self.client.get(revisar), pendiente.descripcion)
            else:
                self.assertNotContains(realizadas, revisar)
                self.assertNotContains(bandeja, revisar)
