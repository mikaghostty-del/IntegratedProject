"""Etiquetas de organización comunal en la lectura del Tubo (T2, S1-S2).

Solo lectura y consulta: la instantánea al ingreso (``organizacion_nombre``)
tiene precedencia sobre el texto manual histórico ``junta_vecinos``, que sigue
siendo el respaldo de los registros sin vínculo. La búsqueda del seguimiento
(``solicitud_busqueda``) incluye la instantánea dentro del alcance ya aplicado;
nunca amplía la visibilidad ni expone contactos del catálogo.
"""
from datetime import date
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import AsignacionDirectiva, OrganizacionComunitaria, Persona


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class EtiquetaOrganizacionTubo(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.junta = OrganizacionComunitaria.objects.create(
            nombre='Junta Los Aromos', delegacion=cls.delegacion)
        cls.junta_ajena = OrganizacionComunitaria.objects.create(
            nombre='Junta Los Aromos B', delegacion=cls.otra_delegacion)
        cls.funcionario_ajeno = crear_usuario('funcionario.organizacion@example.com',
                                              Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)
        cls.catalogado = Persona.objects.create(
            rut='12.345.681-5', nombre='Vecina Catalogada', telefono='+56911122233',
            email='catalogada@example.org')
        AsignacionDirectiva.objects.create(persona=cls.catalogado, organizacion=cls.junta,
                                           fecha_inicio=date(2026, 9, 1))

    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.con_vinculo = self.solicitud('Solicitud con vinculo', organizacion=self.junta,
                                          organizacion_nombre=self.junta.nombre)
        self.legado = self.solicitud('Solicitud historica',
                                     junta_vecinos='Junta Centro Vecinal Historico')
        self.ajena = self.solicitud('Solicitud ajena', funcionario=self.funcionario_ajeno,
                                    creador=self.funcionario_ajeno,
                                    item=self.item_otra_delegacion, organizacion=self.junta_ajena,
                                    organizacion_nombre=self.junta_ajena.nombre)
        self.client.force_login(self.delegado)

    def solicitud(self, descripcion, **cambios):
        datos = dict(funcionario=self.funcionario, creador=self.funcionario, item=self.item,
                     descripcion=descripcion, contacto='Vecina referente',
                     telefono='+56987654321', junta_vecinos='', fecha_limite=HOY)
        datos.update(cambios)
        return Solicitud.objects.create(**datos)

    def tubo(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def ficha(self, respuesta, solicitud):
        return respuesta.content.decode().split(f'<template id="tubo-ficha-{solicitud.pk}">')[1].split('</template>')[0]

    def fila(self, respuesta):
        return respuesta.content.decode().split('<tbody>', 1)[1].split('</tbody>', 1)[0]

    # ------------------------------------------------------------ etiquetas

    def test_ficha_muestra_instantanea_o_respaldo(self):
        r = self.tubo()
        self.assertIn('Junta Los Aromos', self.ficha(r, self.con_vinculo))
        self.assertIn('Junta Centro Vecinal Historico', self.ficha(r, self.legado))
        # La fila compacta sigue sin repetir la organización ni la junta (S3 previo).
        fila = self.fila(r)
        self.assertNotIn('Junta Los Aromos', fila)
        self.assertNotIn('Junta Centro Vecinal Historico', fila)

    def test_instantanea_tiene_precedencia_sobre_respaldo(self):
        ambas = self.solicitud('Solicitud con ambos datos', organizacion=self.junta,
                               organizacion_nombre=self.junta.nombre,
                               junta_vecinos='Junta anterior que ya no se muestra')
        r = self.tubo()
        self.assertIn('Junta Los Aromos', self.ficha(r, ambas))
        self.assertNotIn('Junta anterior que ya no se muestra', r.content.decode())
        detalle = self.client.get(reverse('actividades:solicitud_detalle', args=[ambas.pk]))
        self.assertIn('Junta Los Aromos', detalle.content.decode())
        self.assertNotIn('Junta anterior que ya no se muestra', detalle.content.decode())

    def test_detalle_muestra_instantanea_o_respaldo(self):
        detalle = self.client.get(reverse('actividades:solicitud_detalle', args=[self.con_vinculo.pk]))
        self.assertIn('Junta Los Aromos', detalle.content.decode())
        detalle_legado = self.client.get(reverse('actividades:solicitud_detalle', args=[self.legado.pk]))
        self.assertIn('Junta Centro Vecinal Historico', detalle_legado.content.decode())

    # ------------------------------------------------------------ búsqueda

    def test_busqueda_por_instantanea_mantiene_el_alcance(self):
        r = self.tubo(solicitud_busqueda='aromos')
        # Dos juntas distintas comparten la raíz del nombre, pero solo la de la
        # delegación del alcance entra en el resultado.
        self.assertEqual(r.context['seguimiento']['total'], 1)
        self.assertIn('Solicitud con vinculo', r.content.decode())
        self.assertNotIn('Solicitud ajena', r.content.decode())

    def test_respaldo_y_datos_previos_siguen_buscables(self):
        r = self.tubo(solicitud_busqueda='Historica')
        self.assertEqual(r.context['seguimiento']['total'], 1)
        r = self.tubo(solicitud_busqueda='Vecina referente')
        self.assertEqual(r.context['seguimiento']['total'], 2)
        r = self.tubo(solicitud_busqueda='SOL-%06d' % self.con_vinculo.pk)
        self.assertEqual(r.context['seguimiento']['total'], 1)

    def test_busqueda_no_identifica_contactos_del_catalogo(self):
        r = self.tubo(solicitud_busqueda='Catalogada')
        self.assertEqual(r.context['seguimiento']['total'], 0)
        r = self.tubo()
        html = r.content.decode()
        for privado in ('Vecina Catalogada', '+56911122233', 'catalogada@example.org'):
            self.assertNotIn(privado, html)
        detalle = self.client.get(reverse('actividades:solicitud_detalle', args=[self.con_vinculo.pk]))
        for privado in ('Vecina Catalogada', '+56911122233', 'catalogada@example.org'):
            self.assertNotContains(detalle, privado)

    def test_fronteras_de_busqueda_previas_intactas(self):
        # Las funciones globales siguen sin poder buscar (filtros privados).
        self.client.force_login(self.coordinador)
        self.assertEqual(self.tubo(solicitud_busqueda='aromos').status_code, 400)
        # El funcionario solo encuentra lo suyo, no la fila del par delegacional.
        self.client.force_login(self.funcionario)
        r = self.tubo(solicitud_busqueda='vinculo')
        self.assertEqual(r.context['seguimiento']['total'], 1)
        self.client.force_login(self.delegado_ajeno)
        r = self.tubo(solicitud_busqueda='aromos')
        self.assertEqual(r.context['seguimiento']['total'], 1)
        self.assertIn('Solicitud ajena', r.content.decode())
        self.assertNotIn('Solicitud con vinculo', r.content.decode())
