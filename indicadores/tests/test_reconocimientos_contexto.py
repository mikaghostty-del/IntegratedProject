"""S5: desde la asignación y el resumen nominal autorizado a los reconocimientos personales.

Se recorre la interfaz pública con el cliente HTTP autenticado: la pantalla de
asignaciones y el resumen nominal del Administrador llevan a los registros de una persona
concreta conservando persona y período, sin ofrecer controles de alta ni rutas exclusivas
del Delegado. ``BaseAsignaciones`` aporta delegación, cargo, funcionarios y período abierto.
"""
from datetime import date
from html import unescape
from urllib.parse import urlsplit

from django.test import override_settings
from django.urls import reverse

from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from indicadores.tests.test_integracion_plantillas import enlaces, href_de, parametros
from organizacion.models import FelicitacionReclamo

ASIGNACIONES = 'indicadores:metas'
LISTA = 'organizacion:felicitacion_reclamo_list'
CREAR = 'organizacion:felicitacion_reclamo_create'
RESUMEN = 'agenda:delegacion_detalle'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ReconocimientosDesdeAsignacionesTests(BaseAsignaciones):
    def setUp(self):
        self.titular = self.registro(self.funcionario, 'Del titular')
        self.companero = self.registro(self.funcionario_2, 'Del compañero')

    def registro(self, funcionario, asunto):
        return FelicitacionReclamo.objects.create(
            tipo='reclamo', fecha=date(2026, 10, 15), asunto=asunto, descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario, delegacion=self.delegacion,
            creado_por=self.delegado)

    def abrir(self, nombre, datos=None, usuario=None, args=()):
        self.client.force_login(usuario or self.delegado)
        respuesta = self.client.get(reverse(nombre, args=args), datos or {})
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode()

    def enlace_personal(self, contenido, persona):
        """Enlace al listado de reconocimientos de esa persona."""
        for href, _ in enlaces(contenido):
            destino = unescape(href)
            if (urlsplit(destino).path == reverse(LISTA)
                    and parametros(destino).get('funcionario') == str(persona.pk)):
                return destino
        return None

    def test_la_asignacion_lleva_a_los_reconocimientos_de_esa_persona(self):
        """Desde la asignación se ve el registro de la persona, no el de sus compañeros."""
        contenido = self.abrir(ASIGNACIONES, {'funcionario': self.funcionario_2.pk,
                                              'periodo': self.periodo.pk})
        destino = self.enlace_personal(contenido, self.funcionario_2)
        self.assertIsNotNone(destino, 'la asignación no ofrece los reconocimientos de la persona')
        self.assertEqual(parametros(destino).get('periodo'), str(self.periodo.pk))
        listado = self.client.get(destino)
        self.assertEqual(listado.status_code, 200)
        texto = listado.content.decode()
        self.assertIn('Del compañero', texto)
        self.assertNotIn('Del titular', texto)
        self.assertIn(f'name="periodo" value="{self.periodo.pk}"', texto)

    def test_el_administrador_usa_su_resumen_nominal_y_no_recibe_controles_de_alta(self):
        """S4: el Administrador va al resumen nominal autorizado, no a una ruta del Delegado."""
        contenido = self.abrir(ASIGNACIONES, {'delegacion': self.delegacion.pk,
                                              'funcionario': self.funcionario_2.pk,
                                              'periodo': self.periodo.pk},
                               usuario=self.administrador)
        resultado = unescape(href_de(contenido, 'Detalle de la delegación'))
        self.assertIsNotNone(resultado, 'la asignación no ofrece el resumen de resultados')
        self.assertIn(reverse(RESUMEN, args=[self.delegacion.pk]), resultado)
        self.assertNotIn(reverse('agenda:funcionario_detalle', args=[self.funcionario_2.pk]),
                         resultado)
        resumen = self.client.get(resultado)
        self.assertEqual(resumen.status_code, 200)
        self.assertIn(self.funcionario_2.get_full_name(), resumen.content.decode())
        self.assertNotIn(reverse(CREAR), contenido)
        self.assertNotIn('+ Nuevo registro', contenido)
        destino = self.enlace_personal(contenido, self.funcionario_2)
        self.assertIsNotNone(destino, 'el Administrador no llega a los registros de la persona')
        listado = self.client.get(destino)
        self.assertEqual(listado.status_code, 200)
        texto = listado.content.decode()
        self.assertIn('Del compañero', texto)
        self.assertNotIn(reverse(CREAR), texto)
        self.assertNotIn('+ Nuevo registro', texto)

    def test_el_resumen_nominal_del_administrador_ofrece_los_reconocimientos(self):
        """S5: desde el resultado autorizado se ven los reconocimientos de esa persona."""
        contenido = self.abrir(RESUMEN, {'periodo': self.periodo.pk},
                               usuario=self.administrador, args=[self.delegacion.pk])
        destino = self.enlace_personal(contenido, self.funcionario_2)
        self.assertIsNotNone(destino, 'el resumen nominal no ofrece los reconocimientos de la persona')
        self.assertEqual(parametros(destino).get('periodo'), str(self.periodo.pk))
        listado = self.client.get(destino)
        self.assertEqual(listado.status_code, 200)
        texto = listado.content.decode()
        self.assertIn('Del compañero', texto)
        self.assertNotIn('Del titular', texto)
