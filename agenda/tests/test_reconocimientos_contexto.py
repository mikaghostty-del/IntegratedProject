"""S5: desde el resultado propio y el detalle del Delegado a los reconocimientos personales.

El resultado individual es el propio de cada persona: la página de resultado ofrece sus
felicitaciones y reclamos conservando persona y período, y el detalle del Delegado llega
solo a personas de su delegación. ``BaseActividades`` aporta delegación, cargo y período.
"""
from datetime import date
from html import unescape
from urllib.parse import urlsplit

from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades, crear_usuario
from cuentas.validadores import Rol
from indicadores.tests.test_integracion_plantillas import enlaces, parametros
from organizacion.models import FelicitacionReclamo


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ReconocimientosDesdeElResultadoTests(BaseActividades):
    def setUp(self):
        self.companero = crear_usuario('companero@example.com', Rol.FUNCIONARIO,
                                       self.delegacion, self.cargo)
        self.propio = self.registro(self.funcionario, 'Mala atención propia')
        self.ajeno = self.registro(self.companero, 'Del compañero')

    def registro(self, funcionario, asunto):
        return FelicitacionReclamo.objects.create(
            tipo='reclamo', fecha=date(2026, 10, 15), asunto=asunto, descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario, delegacion=self.delegacion,
            creado_por=self.delegado)

    def abrir(self, nombre, usuario, datos=None, args=()):
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse(nombre, args=args), datos or {})
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode()

    def enlace_personal(self, contenido, persona):
        """Enlace al listado de reconocimientos de esa persona."""
        for href, _ in enlaces(contenido):
            destino = unescape(href)
            if (urlsplit(destino).path == reverse('organizacion:felicitacion_reclamo_list')
                    and parametros(destino).get('funcionario') == str(persona.pk)):
                return destino
        return None

    def test_el_resultado_propio_lleva_a_los_reconocimientos_de_esa_persona(self):
        """S5: quien ya puede consultar ve sus propios registros desde su resultado."""
        contenido = self.abrir('agenda:perfil', self.funcionario,
                              {'periodo': self.periodo.pk})
        destino = self.enlace_personal(contenido, self.funcionario)
        self.assertIsNotNone(destino, 'el resultado propio no ofrece sus felicitaciones y reclamos')
        self.assertEqual(parametros(destino).get('periodo'), str(self.periodo.pk))
        listado = self.client.get(destino)
        self.assertEqual(listado.status_code, 200)
        texto = listado.content.decode()
        self.assertIn('Mala atención propia', texto)
        self.assertNotIn('Del compañero', texto)
        self.assertIn(f'name="periodo" value="{self.periodo.pk}"', texto)

    def test_el_detalle_del_delegado_conserva_persona_y_periodo(self):
        contenido = self.abrir('agenda:funcionario_detalle', self.delegado,
                               {'periodo': self.periodo.pk}, args=[self.funcionario.pk])
        destino = self.enlace_personal(contenido, self.funcionario)
        self.assertIsNotNone(destino, 'el detalle no ofrece los reconocimientos de la persona')
        self.assertEqual(parametros(destino).get('periodo'), str(self.periodo.pk))
        listado = self.client.get(destino)
        self.assertEqual(listado.status_code, 200)
        texto = listado.content.decode()
        self.assertIn('Mala atención propia', texto)
        self.assertNotIn('Del compañero', texto)

    def test_un_delegado_ajeno_no_llega_al_detalle_de_otra_delegacion(self):
        """El alcance no se amplía: la persona ajena no existe para ese Delegado."""
        self.client.force_login(self.delegado_ajeno)
        respuesta = self.client.get(reverse('agenda:funcionario_detalle',
                                            args=[self.funcionario.pk]))
        self.assertEqual(respuesta.status_code, 404)
