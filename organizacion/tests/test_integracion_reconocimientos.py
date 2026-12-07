"""Filtro por funcionario dentro del alcance autorizado (S5).

Se recorre la lista real de felicitaciones y reclamos con el cliente autenticado: el
filtro personal solo angosta lo que el actor ya podía ver, se conserva al buscar y
paginar, no revela personas ajenas y no modifica puntajes, contadores ni registros. El
período de evaluación viaja como contexto de navegación y nunca se convierte en trimestre
calendario.
"""
from datetime import date
from html import unescape
from urllib.parse import parse_qsl, urlsplit

from django.test import TestCase, override_settings
from django.urls import reverse

from actividades.tests.base import crear_usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo
from indicadores.tests.test_integracion_plantillas import absoluto, enlaces, href_de
from organizacion.models import Cargo, Delegacion, FelicitacionReclamo

LISTA = 'organizacion:felicitacion_reclamo_list'


def parametros(href):
    return dict(parse_qsl(urlsplit(unescape(href or '')).query))


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FiltroReconocimientosTests(TestCase):
    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.delegado = crear_usuario('delegado@x.cl', Rol.DELEGADO, self.norte)
        self.delegado_ajeno = crear_usuario('delegado.b@x.cl', Rol.DELEGADO, self.sur)
        self.funcionario = crear_usuario('f1@x.cl', Rol.FUNCIONARIO, self.norte, self.cargo)
        self.companero = crear_usuario('f2@x.cl', Rol.FUNCIONARIO, self.norte, self.cargo)
        self.ajeno = crear_usuario('f3@x.cl', Rol.FUNCIONARIO, self.sur, self.cargo)
        self.inactivo = crear_usuario('f4@x.cl', Rol.FUNCIONARIO, self.norte, self.cargo)
        self.inactivo.is_active = False
        self.inactivo.save(update_fields=['is_active'])
        self.administrador = crear_usuario('admin@x.cl', Rol.ADMINISTRADOR)

    def registro(self, funcionario, asunto, delegacion=None, tipo='reclamo'):
        return FelicitacionReclamo.objects.create(
            tipo=tipo, fecha=date(2026, 10, 15), asunto=asunto, descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario,
            delegacion=delegacion or self.norte, creado_por=self.delegado)

    def abrir(self, datos=None, usuario=None):
        self.client.force_login(usuario or self.delegado)
        respuesta = self.client.get(reverse(LISTA), datos or {})
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode()

    def test_filtra_una_persona_y_conserva_el_filtro_al_buscar_y_paginar(self):
        for indice in range(26):
            self.registro(self.funcionario, f'Hacia uno {indice}')
        self.registro(self.companero, 'Del compañero')
        html = self.abrir({'funcionario': self.funcionario.pk, 'q': 'Hacia uno'})
        self.assertIn('Hacia uno', html)
        self.assertNotIn('Del compañero', html)
        self.assertIn(f'funcionario={self.funcionario.pk}', html)
        self.assertIn('page=2', html)   # el enlace de la página siguiente conserva el filtro
        segunda = self.abrir({'funcionario': self.funcionario.pk, 'q': 'Hacia uno', 'page': 2})
        self.assertIn('Hacia uno', segunda)
        self.assertNotIn('Del compañero', segunda)

    def test_sin_filtro_se_mantiene_la_lista_autorizada_completa(self):
        self.registro(self.funcionario, 'Uno')
        self.registro(None, 'Histórico sin persona')
        html = self.abrir()
        self.assertIn('Uno', html)
        self.assertIn('Histórico sin persona', html)

    def test_persona_ajena_o_desconocida_no_revela_nada(self):
        self.registro(self.funcionario, 'Propio')
        self.registro(self.ajeno, 'Ajeno', delegacion=self.sur)
        self.client.force_login(self.delegado)
        for pedido in (self.ajeno.pk, 999999):
            with self.subTest(pedido=pedido):
                respuesta = self.client.get(reverse(LISTA), {'funcionario': pedido})
                self.assertEqual(respuesta.status_code, 404)
                contenido = respuesta.content.decode() if respuesta.content else ''
                self.assertNotIn('Ajeno', contenido)
                self.assertNotIn(self.ajeno.get_full_name(), contenido)

    def test_historial_de_una_persona_inactiva_sigue_legible(self):
        self.registro(self.inactivo, 'Historial conservado')
        html = self.abrir({'funcionario': self.inactivo.pk})
        self.assertIn('Historial conservado', html)

    def test_leer_con_filtro_no_cambia_registros_ni_contadores(self):
        self.registro(self.funcionario, 'Estable')
        antes = list(FelicitacionReclamo.objects.order_by('pk')
                     .values_list('pk', 'tipo', 'funcionario_id', 'delegacion_id'))
        self.abrir({'funcionario': self.funcionario.pk})
        self.assertEqual(list(FelicitacionReclamo.objects.order_by('pk')
                              .values_list('pk', 'tipo', 'funcionario_id', 'delegacion_id')),
                         antes)

    def test_periodo_de_evaluacion_se_distingue_del_trimestre_calendario(self):
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        self.registro(self.funcionario, 'Con período')
        html = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk})
        self.assertIn('10-02-2027', html)
        self.assertIn('17-05-2027', html)
        self.assertIn('trimestre calendario', html)
        self.assertIn(f'name="periodo" value="{propio.pk}"', html)

    def test_admin_conserva_la_lectura_global_y_el_filtro(self):
        self.registro(self.funcionario, 'Norte uno')
        self.registro(self.ajeno, 'Sur uno', delegacion=self.sur)
        html = self.abrir(usuario=self.administrador)
        self.assertIn('Norte uno', html)
        self.assertIn('Sur uno', html)
        filtrado = self.abrir({'funcionario': self.ajeno.pk}, usuario=self.administrador)
        self.assertIn('Sur uno', filtrado)
        self.assertNotIn('Norte uno', filtrado)

    def href(self, html, marcador):
        import re

        encontrados = re.findall(r'href="([^"]*%s[^"]*)"' % re.escape(marcador), html)
        return encontrados[0] if encontrados else None

    def test_persona_autorizada_sin_registros_responde_200(self):
        """B1: un compañero autorizado sin registros no es un 404."""
        html = self.abrir({'funcionario': self.companero.pk})
        self.assertIn(self.companero.get_full_name(), html)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.get(reverse(LISTA),
                                         {'funcionario': self.ajeno.pk}).status_code, 404)

    def test_enlace_de_creacion_conserva_persona_y_periodo(self):
        """B2: el alta se abre con la persona y el período del recorrido.

        Los enlaces se leen del HTML real y se siguen como un navegador: el ``&`` del
        atributo llega escapado por la plantilla y debe desescaparse antes de pedirlo.
        """
        propio = Periodo.objects.create(nombre='Corte', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        listado = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk})
        alta = unescape(href_de(listado, '+ Nuevo registro'))
        self.assertIsNotNone(alta)
        self.assertIn(f'funcionario={self.funcionario.pk}', alta)
        self.assertIn(f'periodo={propio.pk}', alta)
        formulario = self.client.get(alta)
        self.assertEqual(formulario.status_code, 200)
        contenido = formulario.content.decode()
        self.assertIn(f'value="{self.funcionario.pk}" selected', contenido)
        cancelar = unescape(href_de(contenido, 'Cancelar'))
        self.assertIsNotNone(cancelar, 'el alta no ofrece volver al recorrido')
        vuelta = parametros(cancelar)
        self.assertEqual(vuelta.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(vuelta.get('periodo'), str(propio.pk))
        regreso = self.client.get(cancelar)
        self.assertEqual(regreso.status_code, 200)
        self.assertIn(f'name="periodo" value="{propio.pk}"', regreso.content.decode())

    def test_crear_registro_conserva_el_contexto(self):
        """B2: el POST real crea el registro para la persona elegida."""
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse('organizacion:felicitacion_reclamo_create'), {
            'tipo': 'reclamo', 'fecha': '2026-10-15', 'asunto': 'Nuevo del recorrido',
            'descripcion': 'Detalle', 'procedencia': 'Vecino',
            'funcionario': self.funcionario.pk})
        self.assertEqual(respuesta.status_code, 302)
        registro = FelicitacionReclamo.objects.get(asunto='Nuevo del recorrido')
        self.assertEqual(registro.funcionario_id, self.funcionario.pk)

    def test_detalle_vuelve_al_listado_con_contexto(self):
        """B3: el detalle regresa con persona y período."""
        propio = Periodo.objects.create(nombre='Corte', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        registro = self.registro(self.funcionario, 'Con vuelta')
        self.client.force_login(self.delegado)
        detalle = self.client.get(reverse('organizacion:felicitacion_reclamo_detail',
                                         args=[registro.pk]), {'periodo': propio.pk})
        self.assertEqual(detalle.status_code, 200)
        volver = self.href(detalle.content.decode(), 'felicitaciones-reclamos/?')
        self.assertIsNotNone(volver, 'el detalle no ofrece volver al listado con contexto')
        self.assertIn(f'funcionario={self.funcionario.pk}', volver)
        self.assertIn(f'periodo={propio.pk}', volver)
        self.assertEqual(self.client.get(volver).status_code, 200)

    def test_el_listado_no_ofrece_pantallas_de_metas_trimestrales(self):
        """S3: la pantalla trimestral se retiró y el listado ya no la enlaza."""
        html = self.abrir()
        self.assertNotIn('felicitaciones-reclamos/metas/', html)
        self.assertNotIn('Metas de referencia', html)

    def hrefs_personales(self, contenido, persona):
        """Enlaces reales que llevan el filtro de esa persona, sin reemplazos a mano."""
        return [unescape(href) for href, _ in enlaces(contenido)
                if parametros(href).get('funcionario') == str(persona.pk)]

    def test_alta_exitosa_vuelve_con_persona_y_periodo_y_el_post_manda(self):
        """B3: guardar desde el recorrido personal vuelve con la persona elegida y su período."""
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        listado = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk})
        alta = unescape(href_de(listado, '+ Nuevo registro'))
        self.assertIsNotNone(alta)
        self.assertEqual(self.client.get(alta).status_code, 200)
        # Mismo destino que envía el formulario, con un GET de otra persona que no manda.
        destino = alta.split('?', 1)[0] + '?' + f'periodo={propio.pk}&funcionario={self.companero.pk}'
        respuesta = self.client.post(destino, {
            'tipo': 'reclamo', 'fecha': '2026-10-15', 'asunto': 'Alta del recorrido',
            'descripcion': 'Detalle', 'procedencia': 'Vecino',
            'funcionario': self.funcionario.pk})
        self.assertEqual(respuesta.status_code, 302)
        registro = FelicitacionReclamo.objects.get(asunto='Alta del recorrido')
        self.assertEqual(registro.funcionario_id, self.funcionario.pk)
        detalle = self.client.get(respuesta.url)
        self.assertEqual(detalle.status_code, 200)
        contenido = detalle.content.decode()
        self.assertIn(self.funcionario.get_full_name(), contenido)
        volver = unescape(href_de(contenido, 'Volver al listado'))
        self.assertIsNotNone(volver, 'el detalle no ofrece volver al listado')
        vuelta = parametros(volver)
        self.assertEqual(vuelta.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(vuelta.get('periodo'), str(propio.pk))
        regreso = self.client.get(volver)
        self.assertEqual(regreso.status_code, 200)
        self.assertIn(f'name="periodo" value="{propio.pk}"', regreso.content.decode())

    def test_paginacion_sin_pantalla_de_metas_conserva_el_recorrido(self):
        """B3: sin la pantalla trimestral, el recorrido personal sigue completo."""
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        for indice in range(26):
            self.registro(self.funcionario, f'Hacia uno {indice}')
        listado = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk,
                              'q': 'Hacia uno', 'page': 2})
        self.assertIn('10-02-2027', listado)      # el período de evaluación se muestra aparte
        self.assertIn('17-05-2027', listado)
        self.assertNotIn('Metas de referencia', listado)
        self.assertIn(f'funcionario={self.funcionario.pk}', listado)
        self.assertIn('page=2', listado)

    def test_la_paginacion_conserva_persona_busqueda_y_periodo(self):
        """S5: buscar y paginar no pierde el filtro personal ni el período del recorrido."""
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        for indice in range(26):
            self.registro(self.funcionario, f'Hacia uno {indice}')
        listado = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk,
                              'q': 'Hacia uno'})
        siguiente = [href for href in self.hrefs_personales(listado, self.funcionario)
                     if parametros(href).get('page') == '2']
        self.assertTrue(siguiente, 'la paginación debería conservar el filtro personal')
        self.assertEqual(parametros(siguiente[0]).get('periodo'), str(propio.pk))
        self.assertEqual(parametros(siguiente[0]).get('q'), 'Hacia uno')
        segunda = self.client.get(absoluto(reverse(LISTA), siguiente[0]))
        self.assertEqual(segunda.status_code, 200)
        self.assertIn(f'name="periodo" value="{propio.pk}"', segunda.content.decode())

    def test_el_detalle_conserva_busqueda_y_periodo_al_volver(self):
        """B3: la vuelta desde el detalle conserva persona, búsqueda y período."""
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        registro = self.registro(self.funcionario, 'Con vuelta propia')
        self.client.force_login(self.delegado)
        detalle = self.client.get(reverse('organizacion:felicitacion_reclamo_detail',
                                         args=[registro.pk]), {'periodo': propio.pk, 'q': 'vuelta'})
        self.assertEqual(detalle.status_code, 200)
        volver = unescape(href_de(detalle.content.decode(), 'Volver al listado'))
        self.assertIsNotNone(volver, 'el detalle no ofrece volver al listado')
        vuelta = parametros(volver)
        self.assertEqual(vuelta.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(vuelta.get('periodo'), str(propio.pk))
        self.assertEqual(vuelta.get('q'), 'vuelta')
        regreso = self.client.get(volver)
        self.assertEqual(regreso.status_code, 200)
        contenido = regreso.content.decode()
        self.assertIn('Con vuelta propia', contenido)
        self.assertIn(f'name="periodo" value="{propio.pk}"', contenido)

    def test_limpiar_conserva_el_periodo(self):
        """B3: limpiar la búsqueda no pierde el período del recorrido."""
        propio = Periodo.objects.create(nombre='Corte', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        html = self.abrir({'funcionario': self.funcionario.pk, 'periodo': propio.pk, 'q': 'x'})
        import re

        limpia = [href for href in re.findall(r'href="([^"]*felicitaciones-reclamos/[^"]*)"', html)
                  if 'Limpiar' in html and f'periodo={propio.pk}' in href]
        self.assertTrue(limpia, 'Limpiar debería conservar el período')

    def test_el_enlace_real_de_fila_y_regreso_conservan_el_contexto(self):
        """La segunda página abre la fila real y vuelve al mismo recorrido."""
        periodo = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        registros = [self.registro(self.funcionario, f'Recorrido de vuelta {indice}')
                     for indice in range(26)]
        esperado = {'funcionario': str(self.funcionario.pk), 'periodo': str(periodo.pk),
                    'q': 'Recorrido de vuelta', 'page': '2'}
        listado = self.abrir(esperado)
        rutas = {reverse('organizacion:felicitacion_reclamo_detail', args=[registro.pk])
                 for registro in registros}
        enlace = next((unescape(href) for href, _ in enlaces(listado)
                       if urlsplit(unescape(href)).path in rutas), None)
        self.assertIsNotNone(enlace, 'la página no ofrece el detalle de su fila')
        for clave, valor in esperado.items():
            self.assertEqual(parametros(enlace).get(clave), valor)
        detalle = self.client.get(enlace)
        self.assertEqual(detalle.status_code, 200)
        volver = href_de(detalle.content.decode(), 'Volver al listado')
        self.assertIsNotNone(volver)
        for clave, valor in esperado.items():
            self.assertEqual(parametros(volver).get(clave), valor)
        regreso = self.client.get(unescape(volver))
        self.assertEqual(regreso.status_code, 200)
        self.assertContains(regreso, 'Página 2 de 2')
        self.assertContains(regreso, f'name="periodo" value="{periodo.pk}"')
