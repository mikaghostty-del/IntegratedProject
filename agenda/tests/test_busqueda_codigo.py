"""Contrato HTTP: fragmentos de código dentro del alcance antes de agregar/paginar."""
from datetime import date

from django.apps import apps
from django.test import override_settings
from django.urls import reverse

from actividades.tests import base
from cuentas.validadores import Rol
from indicadores.models import Periodo


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BusquedaAgendaTests(base.BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.par = base.crear_usuario('par@example.com', Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.ajeno = base.crear_usuario('ajeno@example.com', Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)

    def setUp(self):
        self.propia = self.crear_actividad(ingresa_agenda=True, descripcion='PropiaCentinela')
        self.ev = self.crear_evidencia(self.propia)
        self.colega = self.crear_actividad(funcionario=self.par, ingresa_agenda=True, descripcion='ColegaCentinela')
        self.ev_par = self.crear_evidencia(self.colega)
        self.ajena = self.crear_actividad(funcionario=self.ajeno, item=self.item_otra_delegacion,
                                         ingresa_agenda=True, descripcion='AjenaCentinela')
        self.ev_ajena = self.crear_evidencia(self.ajena)
        self.no_agenda = self.crear_actividad(descripcion='NoAgendaCentinela')
        for evidencia, delegado in ((self.ev, self.delegado), (self.ev_par, self.delegado),
                                     (self.ev_ajena, self.delegado_ajeno)):
            evidencia.aprobar(delegado)

    def abrir(self, usuario, **params):
        self.client.force_login(usuario)
        return self.client.get(reverse('agenda:tubo'), {'seccion': 'realizadas', **params})

    def estado(self):
        return {model._meta.label: list(model.objects.order_by('pk').values())
                for app in ('actividades', 'indicadores')
                for model in apps.get_app_config(app).get_models()}

    def test_codigo_completo_normalizado_para_cada_rol_sin_detalles_globales(self):
        for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
            respuesta = self.abrir(usuario, codigo='  ' + self.propia.codigo.lower() + '  ')
            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, 'Código de la actividad')
            self.assertContains(respuesta, 'name="codigo"')
            self.assertContains(respuesta, 'maxlength="20"')
            self.assertContains(respuesta, 'placeholder="Código o fragmento"')
            self.assertContains(respuesta, f'value="{self.propia.codigo}"')
            self.assertNotContains(respuesta, 'ColegaCentinela')
            if usuario.rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR):
                self.assertEqual(respuesta.context['conteos']['total'], 1)
                self.assertEqual(sum(g['numero'] for g in respuesta.context['grupos']), 1)
                self.assertNotIn('actividades', respuesta.context)
                self.assertEqual(respuesta.context['funcionarios'], [])
                for texto in ('PropiaCentinela', self.funcionario.email, self.funcionario.get_full_name(),
                              self.propia.contacto, self.propia.telefono, '/archivo/', '/validacion/'):
                    self.assertNotContains(respuesta, texto)
                contenido = respuesta.content.decode()
                self.assertEqual(contenido.count(self.propia.codigo), 1)  # one GET form: only its code input
            else:
                self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
                self.assertContains(respuesta, 'PropiaCentinela')
                enlace = reverse('actividades:validar', args=[self.ev.pk])
                self.assertNotContains(respuesta, enlace)  # aprobada: no ofrece nueva revisión

    def test_fragmentos_antes_de_agregar_respetan_los_cuatro_alcances(self):
        antes = self.estado()
        for usuario, pks in ((self.funcionario, {self.propia.pk, self.colega.pk}),
                             (self.delegado, {self.propia.pk, self.colega.pk}),
                             (self.coordinador, {self.propia.pk, self.colega.pk, self.ajena.pk}),
                             (self.administrador, {self.propia.pk, self.colega.pk, self.ajena.pk})):
            for fragmento in (self.propia.codigo[:-6], self.propia.codigo[2:-1]):
                respuesta = self.abrir(usuario, codigo='  ' + fragmento.lower() + '  ')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.context['codigo'], fragmento.upper())
                if respuesta.context['globales']:
                    self.assertEqual(respuesta.context['conteos']['total'], len(pks))
                    self.assertEqual(sum(g['numero'] for g in respuesta.context['grupos']), len(pks))
                    self.assertNotIn('actividades', respuesta.context)
                    self.assertEqual(respuesta.context['funcionarios'], [])
                    for texto in ('PropiaCentinela', 'ColegaCentinela', 'AjenaCentinela',
                                  self.funcionario.email, '/archivo/', '/validacion/'):
                        self.assertNotContains(respuesta, texto)
                else:
                    self.assertEqual({a.pk for a in respuesta.context['pagina']}, pks)
                    self.assertEqual(respuesta.context['pagina'].paginator.count, len(pks))
            respuesta = self.abrir(usuario, codigo=self.propia.codigo[-6:])
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.context['conteos']['total'] if respuesta.context['globales']
                             else respuesta.context['pagina'].paginator.count, 1)
        self.assertEqual(antes, self.estado())

    def test_alcances_sin_match_son_indistinguibles_y_no_mutan(self):
        antes = self.estado()
        for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
            codigos = [self.propia.codigo + 'X' * 30,
                       'ACT-2026-999999', self.no_agenda.codigo]
            if usuario in (self.funcionario, self.delegado):
                codigos += [self.ajena.codigo]
            if usuario == self.funcionario:
                autorizada = self.abrir(usuario, codigo=self.colega.codigo)
                self.assertEqual(autorizada.status_code, 200)
                self.assertEqual(autorizada.context['pagina'].paginator.count, 1)
                self.assertContains(autorizada, 'ColegaCentinela')
                self.assertNotContains(autorizada, reverse('actividades:archivo_evidencia', args=[self.ev_par.pk]))
                self.assertNotContains(autorizada, reverse('actividades:validar', args=[self.ev_par.pk]))
            for codigo in codigos:
                respuesta = self.abrir(usuario, codigo=codigo)
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'No hay actividades que coincidan con estos filtros.')
                if usuario.rol in (Rol.COORDINADOR, Rol.ADMINISTRADOR):
                    self.assertEqual(respuesta.context['conteos']['total'], 0)
                    self.assertEqual(respuesta.context['grupos'], [])
                else:
                    self.assertEqual(respuesta.context['pagina'].paginator.count, 0)
                    self.assertNotContains(respuesta, 'AjenaCentinela')
                    self.assertNotContains(respuesta, 'Visitas B')
                    self.assertNotContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.ev_ajena.pk]))
        self.assertEqual(antes, self.estado())

    def test_vacio_conserva_default_y_delegado_encuentra_colega(self):
        for usuario, cantidad in ((self.funcionario, 2), (self.delegado, 2),
                                  (self.coordinador, 3), (self.administrador, 3)):
            for codigo in ('', '   '):
                respuesta = self.abrir(usuario, codigo=codigo)
                self.assertEqual(respuesta.context['conteos']['total'] if respuesta.context['globales']
                                 else respuesta.context['pagina'].paginator.count, cantidad)
        self.assertContains(self.abrir(self.delegado, codigo=self.colega.codigo), 'ColegaCentinela')
        self.assertContains(self.abrir(self.coordinador, codigo=self.ajena.codigo), 'Visitas B')

    def test_combina_filtros_y_retiene_seleccion_y_limpia_sin_pagina(self):
        params = dict(codigo=self.colega.codigo, periodo=self.periodo.pk, item=self.item.pk,
                      funcionario=self.par.pk, estado='aprobada', pagina=9)
        respuesta = self.abrir(self.delegado, **params)
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        self.assertContains(respuesta, 'ColegaCentinela')
        for campo, valor in (('f_item', str(self.item.pk)), ('f_funcionario', str(self.par.pk)),
                             ('f_estado', 'aprobada')):
            self.assertEqual(respuesta.context[campo], valor)
        self.assertContains(respuesta, 'href="?seccion=realizadas">Limpiar filtros</a>')
        self.assertContains(respuesta, f'name="codigo" value="{self.colega.codigo}"')
        for cambio in ({'estado': 'pendiente'}, {'item': self.item_otra_delegacion.pk},
                       {'funcionario': self.funcionario.pk}):
            self.assertEqual(self.abrir(self.delegado, **(params | cambio)).context['pagina'].paginator.count, 0)
        # Invalid filters and HTTP method contracts are unchanged even with a code.
        for cambio in ({'estado': 'invalido'}, {'item': 'abc'}, {'periodo': 'abc'}):
            self.assertEqual(self.abrir(self.delegado, **(params | cambio)).status_code, 400)
        self.assertEqual(self.abrir(self.administrador, codigo=self.propia.codigo,
                                   funcionario=self.funcionario.pk).status_code, 400)
        self.assertEqual(self.client.post(reverse('agenda:tubo'), {'codigo': self.propia.codigo}).status_code, 405)

    def test_periodo_historico_y_revision_protegida(self):
        otro = Periodo.objects.create(nombre='Otro', fecha_inicio=date(2027, 1, 1),
                                      fecha_fin=date(2027, 3, 31), abierto=False)
        self.assertEqual(self.abrir(self.delegado, codigo=self.propia.codigo,
                                   periodo=otro.pk).context['pagina'].paginator.count, 0)
        # Evidence is submitted while open; closing must block its later approval.
        pendiente = self.crear_evidencia()
        self.periodo.abierto = False
        self.periodo.save()
        respuesta = self.abrir(self.delegado, codigo=self.propia.codigo, periodo=self.periodo.pk)
        self.assertContains(respuesta, self.propia.descripcion)
        self.assertNotContains(respuesta, reverse('actividades:validar', args=[self.ev.pk]))
        antes = self.estado()
        revisar = reverse('actividades:validar', args=[pendiente.pk])
        self.assertEqual(self.client.get(revisar).status_code, 200)
        self.assertContains(self.client.post(revisar, {'accion': 'aprobar'}),
                            'El período de esta actividad está cerrado.', status_code=409)
        self.assertEqual(antes, self.estado())
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(revisar).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('agenda:tubo'), {'codigo': self.propia.codigo}).status_code, 302)

    def test_otras_vistas_no_heredan_codigo_en_selector_periodo(self):
        self.client.force_login(self.funcionario)
        respuesta = self.client.get(reverse('agenda:perfil'), {'codigo': self.propia.codigo})
        self.assertNotContains(respuesta, 'name="codigo"')
