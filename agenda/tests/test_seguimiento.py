"""Public HTTP checks for future intake alongside unchanged registered activities."""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo


class SeguimientoTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.client.force_login(self.funcionario)

    def solicitud(self, dias=0, **cambios):
        datos = dict(funcionario=self.funcionario, creador=self.funcionario,
                     item=self.item, descripcion='Cruce confidencial', contacto='Contacto reservado',
                     fecha_limite=HOY + timedelta(days=dias))
        datos.update(cambios)
        return Solicitud.objects.create(**datos)

    def tubo(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def test_limites_y_periodo_independiente(self):
        solicitudes = [self.solicitud(dias) for dias in (-1, 0, 7, 8, 400)]
        self.solicitud(-2, estado='por_verificar')
        actividad = self.crear_actividad()
        self.solicitud(-3, estado='realizado', actividad=actividad)
        for filtro, numero in [('vencida', 2), ('por_vencer', 2), ('en_plazo', 2), ('realizado', 1)]:
            respuesta = self.tubo(solicitud_urgencia=filtro)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.context['seguimiento']['pagina'].paginator.count, numero)
        respuesta = self.tubo()
        for texto in ('Por verificar', 'Realizado', 'Vencida', 'Por vencer',
                      'Solo suman a las metas cuando el delegado aprueba la foto'):
            self.assertContains(respuesta, texto)
        otro = Periodo.objects.create(nombre='Futuro', fecha_inicio=HOY + timedelta(days=500),
                                     fecha_fin=HOY + timedelta(days=600), abierto=False)
        self.assertEqual(self.tubo(periodo=otro.pk).context['seguimiento']['pagina'].paginator.count, 7)
        for solicitud, texto in zip(solicitudes, ('Vencida', 'Por vencer', 'Por vencer', 'En plazo', 'En plazo')):
            self.assertContains(self.client.get(reverse('actividades:solicitud_detalle', args=[solicitud.pk])), texto)
        self.assertEqual(self.tubo(solicitud_estado='por_verificar').context['seguimiento']['total'], 1)
        self.assertEqual(self.tubo(solicitud_estado='realizado').context['seguimiento']['total'], 1)
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        self.assertEqual(self.tubo().context['seguimiento']['pagina'].paginator.count, 7)

    def test_privacidad_y_alcance(self):
        propia = self.solicitud()
        otro = crear_usuario('otro.tubo@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        ajena = self.solicitud(funcionario=otro, descripcion='Solicitud del equipo')
        for usuario, cantidad in [(self.funcionario, 2), (self.delegado, 2), (self.delegado_ajeno, 0)]:
            self.client.force_login(usuario)
            respuesta = self.tubo()
            self.assertEqual(respuesta.context['seguimiento']['pagina'].paginator.count, cantidad)
            if cantidad:
                self.assertContains(respuesta, reverse('actividades:solicitud_detalle', args=[propia.pk]))
            if usuario == self.funcionario:
                self.assertContains(respuesta, 'Solicitud del equipo')
                self.assertNotContains(respuesta, reverse('actividades:solicitud_detalle', args=[ajena.pk]))
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            respuesta = self.tubo()
            self.assertEqual(respuesta.context['seguimiento']['total'], 2)
            self.assertEqual(dict(respuesta.context['seguimiento']['por_estado'])['Ingresado'], 2)
            self.assertEqual(respuesta.context['seguimiento']['avisos']['por_vencer'], 2)
            for privado in ('Cruce confidencial', 'Contacto reservado', 'Solicitud del equipo',
                            '/actividades/solicitudes/', 'foto.png'):
                self.assertNotContains(respuesta, privado)
            self.assertNotIn('pagina', respuesta.context['seguimiento'])

    def test_filtros_invalidos_y_preservacion_legacy(self):
        self.solicitud()
        actividad = self.crear_actividad(ingresa_agenda=True)
        for params in ({'solicitud_estado': 'aprobada'}, {'solicitud_urgencia': 'rojo'},
                       {'solicitud_pagina': '-1'}, {'solicitud_pagina': 'abc'}):
            respuesta_invalida = self.tubo(**params)
            self.assertEqual(respuesta_invalida.status_code, 400)
            self.assertEqual(self.tubo().context['seguimiento']['total'], 1)
            self.assertContains(self.client.get(reverse('actividades:mis_actividades')), actividad.codigo)
        self.crear_evidencia(actividad).aprobar(self.delegado)
        respuesta = self.tubo(codigo=actividad.codigo, estado='aprobada',
                              item=self.item.pk, funcionario=self.funcionario.pk)
        self.assertContains(respuesta, actividad.codigo)
        self.assertEqual(respuesta.context['pagina'].paginator.count, 1)
        self.assertNotIn('seguimiento', respuesta.context)
        self.assertContains(self.client.get(reverse('actividades:mis_actividades')), actividad.codigo)
        for nombre in ('actividades:registrar', 'agenda:perfil'):
            respuesta_ingreso = self.client.get(reverse(nombre))
            self.assertContains(respuesta_ingreso, f'href="{reverse("actividades:actividad_realizada")}"')
            self.assertNotContains(respuesta_ingreso, f'href="{reverse("actividades:solicitud_nueva")}"')
        self.client.force_login(self.delegado)
        for nombre in ('actividades:asignar', 'actividades:solicitud_nueva'):
            with self.subTest(ruta=nombre):
                respuesta_asignacion = self.client.get(reverse(nombre))
                self.assertContains(respuesta_asignacion, f'href="{reverse("actividades:compromiso_nuevo")}"')
                self.assertNotContains(respuesta_asignacion, f'href="{reverse("actividades:solicitud_nueva")}"')

    def test_orden_paginacion_y_parametros_independientes(self):
        for dias in range(22):
            self.solicitud(dias)
        params = dict(seccion='tubo', periodo=self.periodo.pk, codigo='ACT', estado='sin_evidencia',
                      solicitud_estado='ingresado', solicitud_urgencia='en_plazo')
        respuesta = self.tubo(**params)
        pagina = respuesta.context['seguimiento']['pagina']
        self.assertEqual(pagina.paginator.count, 14)
        self.assertEqual(pagina[0].fecha_limite, HOY + timedelta(days=8))
        respuesta = self.tubo(seccion='tubo', periodo=self.periodo.pk, codigo='ACT', solicitud_estado='ingresado')
        self.assertContains(respuesta, 'solicitud_pagina=2')
        self.assertContains(respuesta, 'codigo=ACT')
        self.assertContains(respuesta, f'periodo={self.periodo.pk}')
        self.assertContains(respuesta, 'solicitud_estado=ingresado')
        self.assertEqual(self.tubo(solicitud_estado='pendiente').context['seguimiento']['total'], 0)
