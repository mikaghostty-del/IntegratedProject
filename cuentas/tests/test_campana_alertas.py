from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from django.db import connection
from django.template.loader import render_to_string
from django.test import RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import ReglaAlerta


class CampanaTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def solicitud(self, dias=0, funcionario=None, item=None, **extra):
        funcionario = funcionario or self.funcionario
        return Solicitud.objects.create(funcionario=funcionario, creador=funcionario,
            item=item or self.item, descripcion='Descripcion secreta', contacto='Contacto secreto',
            fecha_limite=HOY + timedelta(days=dias), **extra)

    def campana(self, usuario, url=None):
        self.client.force_login(usuario)
        response = self.client.get(url or reverse('agenda:tubo'))
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('<!-- campana inicio -->', html)
        return html.split('<!-- campana inicio -->', 1)[1].split('<!-- campana fin -->', 1)[0]

    def test_funcionario_solo_propias_delegado_equipo_y_globales_resumen(self):
        propia = self.solicitud()
        otro = crear_usuario('otro.campana@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        equipo = self.solicitud(funcionario=otro)
        ajeno = crear_usuario('ajeno.campana@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        fuera = self.solicitud(funcionario=ajeno, item=self.item_otra_delegacion)
        urls = [reverse('actividades:solicitud_detalle', args=[s.pk]) for s in (propia, equipo, fuera)]
        html = self.campana(self.funcionario)
        self.assertIn(urls[0], html)
        self.assertNotIn(urls[1], html)
        self.assertNotIn(urls[2], html)
        html = self.campana(self.delegado)
        self.assertIn(urls[0], html)
        self.assertIn(urls[1], html)
        self.assertNotIn(urls[2], html)
        for usuario in (self.administrador, self.coordinador):
            html = self.campana(usuario)
            self.assertIn('solicitud_urgencia=por_vencer', html)
            self.assertIn('3', html)
            for texto in (*urls, 'Descripcion secreta', 'Contacto secreto', propia.codigo):
                self.assertNotIn(texto, html)

    def test_total_limite_orden_y_agenda(self):
        solicitudes = [self.solicitud(d) for d in (5, 4, 3, 2, 1, 0)]
        html = self.campana(self.funcionario)
        self.assertIn('6 alertas activas', html)
        for s in solicitudes[1:]:
            self.assertIn(reverse('actividades:solicitud_detalle', args=[s.pk]), html)
        self.assertNotIn(reverse('actividades:solicitud_detalle', args=[solicitudes[0].pk]), html)
        self.assertLess(html.index(reverse('actividades:solicitud_detalle', args=[solicitudes[-1].pk])),
                        html.index(reverse('actividades:solicitud_detalle', args=[solicitudes[1].pk])))
        self.assertIn(reverse('agenda:tubo'), html)
        self.assertIn('Esta solicitud vence hoy', html)

    def test_reglas_activas_desactivadas_ausentes_cambio_y_realizada(self):
        self.solicitud(0)
        self.solicitud(-1)
        self.solicitud(-2, estado='realizado', actividad=self.crear_actividad())
        regla = ReglaAlerta.objects.get(tipo='por_vencer')
        html = self.campana(self.funcionario)
        self.assertIn('2 alertas activas', html)
        regla.nombre = 'Regla editada'
        regla.save()
        self.assertIn('Regla editada', self.campana(self.funcionario))
        ReglaAlerta.objects.filter(tipo='vencida').delete()
        regla.activa = False
        regla.save()
        html = self.campana(self.funcionario)
        self.assertIn('0 alertas activas', html)
        self.assertIn('No hay alertas activas.', html)
        self.assertNotIn('Regla editada', html)

    def test_lectura_no_cambia_datos_y_consultas_constantes(self):
        self.solicitud()
        antes = list(Solicitud.objects.order_by('pk').values())
        self.client.force_login(self.funcionario)
        with CaptureQueriesContext(connection) as primera:
            self.assertEqual(self.client.get(reverse('agenda:tubo')).status_code, 200)
        self.assertEqual(list(Solicitud.objects.order_by('pk').values()), antes)
        for _ in range(7):
            self.solicitud()
        antes = list(Solicitud.objects.order_by('pk').values())
        with CaptureQueriesContext(connection) as segunda:
            self.assertEqual(self.client.get(reverse('agenda:tubo')).status_code, 200)
        self.assertEqual(len(primera), len(segunda))
        self.assertEqual(sum('organizacion_reglaalerta' in q['sql'].lower() for q in segunda), 1)
        self.assertEqual(list(Solicitud.objects.order_by('pk').values()), antes)

    def test_identidad_persistida_y_delegacion_inactiva(self):
        from cuentas.alertas_actuales import seleccionar_alertas
        self.solicitud()
        actor = self.funcionario
        self.assertEqual(seleccionar_alertas(actor)['total'], 1)
        self.delegacion.activa = False
        self.delegacion.save()
        self.assertEqual(seleccionar_alertas(actor)['total'], 0)
        self.delegacion.activa = True
        self.delegacion.save()
        persistido = type(actor).objects.get(pk=actor.pk)
        persistido.is_active = False
        persistido.save(update_fields=['is_active'])
        self.assertEqual(seleccionar_alertas(actor)['total'], 0)
        self.assertEqual(seleccionar_alertas(SimpleNamespace(is_authenticated=True))['total'], 0)

    def test_header_fake_sin_pk_no_consulta_y_conserva_enlaces(self):
        request = RequestFactory().get('/')
        request.user = SimpleNamespace(is_authenticated=True, rol='Funcionario')
        with self.assertNumQueries(0):
            html = render_to_string('base.html', request=request)
        self.assertIn(reverse('cuentas:mi_cuenta'), html)
        self.assertIn(reverse('cuentas:salir'), html)
        self.assertIn('tema', html)
