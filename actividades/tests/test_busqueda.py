"""Búsqueda parcial integrada, sin ampliar permisos ni modificar datos."""
from django.apps import apps
from django.test import override_settings
from django.urls import NoReverseMatch, reverse

from . import base
from . import test_vistas as fixtures


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BusquedaIntegradaTests(fixtures.BaseVistas):
    def setUp(self):
        self.propia = self.crear_actividad(descripcion='PropiaCentinela')
        self.ev = self.crear_evidencia(self.propia)
        self.ev.rechazar(self.delegado, 'Motivo visible')
        self.otra = self.crear_actividad(descripcion='OtraCentinela', asignada_por=self.delegado)
        self.par = self.crear_actividad(funcionario=self.companero, descripcion='ColegaCentinela')
        self.ev_par = self.crear_evidencia(self.par)
        self.ev_par.aprobar(self.delegado)
        self.ajena = self.evidencia_ajena()
        self.ajena.aprobar(self.delegado_ajeno)

    def estado(self):
        return {model._meta.label: list(model.objects.order_by('pk').values())
                for app in ('actividades', 'indicadores')
                for model in apps.get_app_config(app).get_models()}

    def abrir(self, usuario, nombre, **params):
        self.entrar(usuario)
        return self.client.get(fixtures.url(nombre), params)

    def test_ruta_y_nombre_retirados_para_todos(self):
        self.assertEqual(self.client.get('/actividades/buscar/').status_code, 404)
        for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
            self.entrar(usuario)
            self.assertEqual(self.client.get('/actividades/buscar/').status_code, 404)
            self.assertEqual(self.client.post('/actividades/buscar/').status_code, 404)
            self.assertNotContains(self.client.get(reverse('cuentas:inicio'), follow=True),
                                   '/actividades/buscar/')
        with self.assertRaises(NoReverseMatch):
            reverse('actividades:buscar_codigo')

    def test_codigo_completo_normalizado_en_ambas_listas_y_formulario(self):
        for usuario, nombre, clave in ((self.funcionario, 'mis_actividades', 'actividades'),
                                       (self.delegado, 'historial_validaciones', 'registros')):
            respuesta = self.abrir(usuario, nombre, codigo='  ' + self.propia.codigo.lower() + '  ')
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.context[clave].paginator.count, 1)
            self.assertContains(respuesta, 'PropiaCentinela' if clave == 'actividades' else 'Motivo visible')
            self.assertNotContains(respuesta, self.par.codigo)
            self.assertContains(respuesta, 'Código de la actividad')
            self.assertContains(respuesta, 'method="get"')
            self.assertContains(respuesta, 'name="codigo"')
            self.assertContains(respuesta, 'maxlength="20"')
            self.assertContains(respuesta, 'placeholder="Código o fragmento"')
            self.assertContains(respuesta, f'value="{self.propia.codigo}"')
            self.assertContains(respuesta, f'href="{fixtures.url(nombre)}">Limpiar búsqueda</a>')
            self.assertContains(respuesta, fixtures.url('historial_actividad', self.propia.pk))
            self.assertContains(respuesta, fixtures.url('corregir', self.ev.pk) if clave == 'actividades'
                                else fixtures.url('validar', self.ev.pk))
        self.assertContains(self.abrir(self.funcionario, 'mis_actividades', codigo=self.propia.codigo),
                            fixtures.url('archivo_evidencia', self.ev.pk))
        self.assertContains(self.abrir(self.funcionario, 'mis_actividades', codigo=self.otra.codigo),
                            fixtures.url('entregar', self.otra.pk))

    def test_fragmentos_normalizados_respetan_alcance_sin_mutaciones(self):
        antes = self.estado()
        for usuario, nombre, clave, todos, uno in (
                (self.funcionario, 'mis_actividades', 'actividades',
                 {self.propia.pk, self.otra.pk}, {self.propia.pk}),
                (self.delegado, 'historial_validaciones', 'registros',
                 {self.ev.validaciones.get().pk, self.ev_par.validaciones.get().pk},
                 {self.ev.validaciones.get().pk})):
            for fragmento, esperados in ((self.propia.codigo[:-6], todos),
                                         (self.propia.codigo[2:-1], todos),
                                         (self.propia.codigo[-6:], uno)):
                respuesta = self.abrir(usuario, nombre, codigo='  ' + fragmento.lower() + '  ')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual({r.pk for r in respuesta.context[clave]}, esperados)
                self.assertEqual(respuesta.context[clave].paginator.count, len(esperados))
                self.assertContains(respuesta, f'value="{fragmento.upper()}"')
                self.assertNotContains(respuesta, self.ajena.actividad.descripcion)
        self.assertEqual(antes, self.estado())

    def test_inexistente_largo_y_ajeno_son_vacios_sin_mutaciones(self):
        antes = self.estado()
        for usuario, nombre, clave, prohibido in (
                (self.funcionario, 'mis_actividades', 'actividades', self.par.codigo),
                (self.delegado_ajeno, 'historial_validaciones', 'registros', self.propia.codigo)):
            for codigo in (self.propia.codigo + 'X' * 30,
                           'ACT-2026-999999', prohibido):
                respuesta = self.abrir(usuario, nombre, codigo=codigo, pagina=9)
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.context[clave].paginator.count, 0)
                self.assertContains(respuesta, 'No hay registros con ese código.')
                for texto in ('PropiaCentinela', 'ColegaCentinela', 'Motivo visible', '/archivo/'):
                    self.assertNotContains(respuesta, texto)
        self.assertEqual(antes, self.estado())

    def test_vacio_preserva_lista_orden_y_post_tolerado(self):
        antes = self.estado()
        for usuario, nombre, clave, cantidad in (
                (self.funcionario, 'mis_actividades', 'actividades', 2),
                (self.delegado, 'historial_validaciones', 'registros', 2)):
            for codigo in ('', '   '):
                respuesta = self.abrir(usuario, nombre, codigo=codigo)
                self.assertEqual(respuesta.context[clave].paginator.count, cantidad)
                self.assertNotContains(respuesta, 'Limpiar búsqueda')
                self.assertEqual(respuesta.context[clave][0].pk,
                                 self.otra.pk if clave == 'actividades' else self.ev_par.validaciones.get().pk)
            self.assertEqual(self.client.post(fixtures.url(nombre), {'codigo': 'inexistente'}).status_code, 200)
        self.assertEqual(antes, self.estado())

    def test_historial_conserva_todas_las_decisiones_y_pagina20(self):
        for n in range(20):
            self.ev.corregir(self.funcionario, base.imagen_png(f'corregida{n}.png'))
            self.ev.rechazar(self.delegado, f'Decisión {n:02}')
        codigo = self.propia.codigo
        primera = self.abrir(self.delegado, 'historial_validaciones', codigo=codigo)
        self.assertEqual(len(primera.context['registros']), 20)
        self.assertEqual(primera.context['registros'].paginator.count, 21)
        self.assertContains(primera, f'codigo={codigo}&amp;pagina=2')
        segunda = self.abrir(self.delegado, 'historial_validaciones', codigo=codigo, pagina=2)
        self.assertEqual(len(segunda.context['registros']), 1)
        self.assertContains(segunda, 'Motivo visible')
        self.assertContains(segunda, f'href="{fixtures.url("historial_validaciones")}">Limpiar búsqueda</a>')

    def test_permisos_y_acciones_protegidas_no_cambian(self):
        antes = self.estado()
        for nombre, permitido in (('mis_actividades', self.funcionario),
                                  ('historial_validaciones', self.delegado)):
            self.client.logout()
            self.assertEqual(self.client.get(fixtures.url(nombre), {'codigo': self.propia.codigo}).status_code, 302)
            for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
                if usuario != permitido:
                    self.assertEqual(self.abrir(usuario, nombre, codigo=self.propia.codigo).status_code, 403)
        for usuario, esperado in ((self.companero, 404), (self.delegado_ajeno, 404),
                                  (self.coordinador, 403), (self.administrador, 403)):
            self.entrar(usuario)
            self.assertEqual(self.client.get(fixtures.url('archivo_evidencia', self.ev.pk)).status_code, esperado)
        self.entrar(self.delegado_ajeno)
        self.assertEqual(self.client.post(fixtures.url('validar', self.ev.pk), {'accion': 'aprobar'}).status_code, 404)
        self.assertEqual(antes, self.estado())

    def test_cambios_conserva_busqueda_parcial_y_accion(self):
        respuesta = self.abrir(self.funcionario, 'cambios', codigo='  act-2026-  ', accion='rechazada')
        self.assertContains(respuesta, self.propia.codigo)
        self.assertContains(respuesta, 'Motivo visible')
        self.assertNotContains(respuesta, self.otra.codigo)
        self.assertEqual(self.abrir(self.funcionario, 'cambios', accion='inventada').status_code, 400)
