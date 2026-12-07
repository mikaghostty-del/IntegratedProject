from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse
from django.db import connection
from django.test.utils import CaptureQueriesContext

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import ReglaAlerta


class ReglasIntegracionTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.client.force_login(self.funcionario)
        self.regla = ReglaAlerta.objects.get(tipo='por_vencer')

    def solicitud(self, dias, **datos):
        return Solicitud.objects.create(funcionario=self.funcionario, creador=self.funcionario,
            item=self.item, descripcion='Dato privado singular', contacto='Contacto privado',
            fecha_limite=HOY + timedelta(days=dias), **datos)

    def tubo(self, **datos):
        return self.client.get(reverse('agenda:tubo'), datos)

    def seguimiento(self, respuesta):
        """Descarta la campana del encabezado: el resumen es la sección de seguimiento."""
        return respuesta.content.decode().split('<section id="tracking"', 1)[1]

    def test_fronteras_contadores_filtros_y_modelo(self):
        solicitudes = [self.solicitud(d) for d in (-1, 0, 2, 5, 7, 8)]
        verificacion = self.solicitud(-3, estado='por_verificar')
        realizada = self.solicitud(-2, estado='realizado', actividad=self.crear_actividad())
        for umbral in (7, 5, 2, 0):
            self.regla.dias_anticipacion = umbral
            self.regla.save()
            esperados = {'vencida': [solicitudes[0].pk, verificacion.pk],
                'por_vencer': [s.pk for s in solicitudes if 0 <= (s.fecha_limite - HOY).days <= umbral],
                'en_plazo': [s.pk for s in solicitudes if (s.fecha_limite - HOY).days > umbral],
                'realizado': [realizada.pk]}
            respuesta = self.tubo()
            self.assertEqual(respuesta.status_code, 200)
            for tipo, ids in esperados.items():
                self.assertEqual(respuesta.context['seguimiento']['avisos'][tipo], len(ids))
                filtrada = self.tubo(solicitud_urgencia=tipo)
                self.assertEqual(filtrada.status_code, 200)
                self.assertCountEqual([s.pk for s in filtrada.context['seguimiento']['pagina']], ids)
                for s in Solicitud.objects.filter(pk__in=ids):
                    self.assertEqual(s.alerta, tipo)
            self.assertContains(respuesta, f'hoy a {umbral} días')

    def test_avisos_prioridad_desactivacion_y_crud(self):
        proxima = self.solicitud(2)
        vencida = self.solicitud(-3)
        respuesta = self.tubo()
        self.assertContains(respuesta, 'Esta solicitud vence en 2 días')
        self.assertContains(respuesta, 'Está vencida hace 3 días')
        # Solo la regla de vencidas es crítica; la próxima conserva la marca de advertencia.
        self.assertEqual(self.seguimiento(respuesta).count('tubo-meta tubo-plazo plazo-vencida'), 1)
        self.client.force_login(self.administrador)
        url = reverse('organizacion:regla_alerta_update', args=[self.regla.pk])
        self.assertEqual(self.client.post(url, {'nombre': 'Prioridad nueva', 'tipo': 'por_vencer',
            'dias_anticipacion': 2, 'prioridad': 'critica'}).status_code, 302)
        self.client.force_login(self.funcionario)
        respuesta = self.tubo()
        # La prioridad configurada sigue decidiendo la severidad de la fila: la solicitud
        # próxima pasa de la marca de advertencia a la de plazo vencido. El nombre y la
        # etiqueta de la regla ya no se imprimen en el resumen (la campana los conserva).
        seguimiento = self.seguimiento(respuesta)
        self.assertEqual(seguimiento.count('tubo-meta tubo-plazo plazo-vencida'), 2)
        self.assertNotIn('Prioridad nueva', seguimiento)
        self.assertNotIn('critica', seguimiento)
        self.assertContains(self.client.get(reverse('actividades:solicitud_detalle', args=[proxima.pk])),
                            'Esta solicitud vence en 2 días')
        ReglaAlerta.objects.update(activa=False)
        respuesta = self.tubo()
        self.assertContains(respuesta, 'Aviso desactivado')
        self.assertNotContains(respuesta, 'Esta solicitud vence en 2 días')
        self.assertNotContains(respuesta, 'Está vencida hace 3 días')
        self.assertEqual(self.tubo(solicitud_urgencia='vencida').context['seguimiento']['total'], 1)
        self.assertEqual(Solicitud.objects.get(pk=vencida.pk).alerta, 'vencida')

    def test_privacidad_y_selectores_previos(self):
        propia = self.solicitud(0)
        otro = crear_usuario('equipo.reglas@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        ajena = Solicitud.objects.create(funcionario=otro, creador=otro, item=self.item,
            descripcion='Privada equipo', contacto='Reservado equipo', fecha_limite=HOY)
        respuesta = self.tubo(solicitud_estado='ingresado', solicitud_urgencia='por_vencer')
        self.assertEqual(respuesta.context['seguimiento']['total'], 2)
        self.assertNotContains(respuesta, reverse('actividades:solicitud_detalle', args=[ajena.pk]))
        self.assertEqual(self.client.get(reverse('actividades:solicitud_detalle', args=[ajena.pk])).status_code, 404)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(reverse('actividades:solicitud_detalle', args=[propia.pk])).status_code, 404)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            respuesta = self.tubo()
            self.assertNotContains(respuesta, 'Dato privado singular')
            self.assertNotContains(respuesta, 'Contacto privado')
            self.assertNotContains(respuesta, reverse('actividades:solicitud_detalle', args=[propia.pk]))

    def test_mensajes_hoy_singular_y_realizada(self):
        hoy = self.solicitud(0)
        manana = self.solicitud(1)
        ayer = self.solicitud(-1)
        realizada = self.solicitud(-5, estado='realizado', actividad=self.crear_actividad())
        for solicitud, mensaje in ((hoy, 'Esta solicitud vence hoy'),
                                   (manana, 'Esta solicitud vence en 1 día'),
                                   (ayer, 'Está vencida hace 1 día')):
            respuesta = self.client.get(reverse('actividades:solicitud_detalle', args=[solicitud.pk]))
            self.assertEqual(respuesta.status_code, 200)
            detalle = respuesta.content.decode().split('<article class="solicitud-detalle">', 1)[1]
            self.assertIn(mensaje, detalle)
        self.assertIsNone(realizada.aviso)
        respuesta = self.client.get(reverse('actividades:solicitud_detalle', args=[realizada.pk]))
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode()
        campana = html.split('<!-- campana inicio -->', 1)[1].split('<!-- campana fin -->', 1)[0]
        detalle = html.split('<article class="solicitud-detalle">', 1)[1]
        self.assertIn('Está vencida hace 1 día', campana)
        self.assertIn(reverse('actividades:solicitud_detalle', args=[ayer.pk]), campana)
        self.assertNotIn('Está vencida hace', detalle)
        self.assertNotIn('Aviso desactivado', detalle)

    def test_consultas_no_aumentan_con_filas(self):
        self.solicitud(0)
        with CaptureQueriesContext(connection) as una:
            self.assertEqual(self.tubo().status_code, 200)
        for dia in range(1, 12):
            self.solicitud(dia)
        with CaptureQueriesContext(connection) as varias:
            self.assertEqual(self.tubo().status_code, 200)
        self.assertEqual(len(una), len(varias))
        self.assertEqual(sum('organizacion_reglaalerta' in q['sql'].lower() for q in varias), 1)

    def test_lecturas_y_cambio_regla_no_mutan_solicitudes_metas_puntaje(self):
        from actividades.models import Actividad
        from indicadores.models import Item, MetaItem, Periodo
        solicitud = self.solicitud(1)
        actividad = self.crear_actividad()
        MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=5, peso=100)
        modelos = (Solicitud, Actividad, Item, MetaItem, Periodo)
        antes = [list(modelo.objects.order_by('pk').values()) for modelo in modelos]
        self.client.force_login(self.administrador)
        url = reverse('organizacion:regla_alerta_update', args=[self.regla.pk])
        self.assertEqual(self.client.post(url, {'nombre': 'Nueva regla', 'tipo': 'por_vencer',
            'dias_anticipacion': 5, 'prioridad': 'critica'}).status_code, 302)
        self.assertEqual(self.tubo().status_code, 200)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.tubo().status_code, 200)
        self.assertEqual(self.client.get(reverse('actividades:solicitud_detalle', args=[solicitud.pk])).status_code, 200)
        self.assertEqual([list(modelo.objects.order_by('pk').values()) for modelo in modelos], antes)
        actividad.refresh_from_db()

    def test_privacidad_campos_y_rutas_en_agregado_y_equipo(self):
        propia = self.solicitud(0, telefono='+56911112222', territorio='Territorio privado X',
            area_persona='Area privada X', junta_vecinos='Junta privada X', dependencia='Dependencia privada X')
        otro = crear_usuario('otros.reglas@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        ajena = Solicitud.objects.create(funcionario=otro, creador=otro, item=self.item,
            descripcion='Descripcion equipo X', contacto='Contacto equipo X', dependencia='Dependencia equipo X',
            fecha_limite=HOY)
        rutas = [reverse('actividades:solicitud_detalle', args=[propia.pk]),
                 reverse('actividades:solicitud_foto', args=[propia.pk])]
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            respuesta = self.tubo()
            for texto in ('Dato privado singular', 'Contacto privado', '+56911112222',
                          'Territorio privado X', 'Area privada X', 'Junta privada X',
                          'Dependencia privada X', 'Descripcion equipo X', 'Contacto equipo X',
                          'Dependencia equipo X', propia.codigo, *rutas):
                self.assertNotContains(respuesta, texto)
        self.client.force_login(self.funcionario)
        respuesta = self.tubo()
        for ruta in ('actividades:solicitud_detalle', 'actividades:solicitud_foto'):
            url = reverse(ruta, args=[ajena.pk])
            self.assertNotContains(respuesta, url)
            self.assertEqual(self.client.get(url).status_code, 404)
        self.assertNotContains(respuesta, 'Dependencia equipo X')

    def test_selectores_antes_de_filtros_operativos(self):
        primera = self.solicitud(-1, territorio='Norte', estado='pendiente')
        segunda = self.solicitud(7, territorio='Sur')
        respuesta = self.tubo(solicitud_territorio='Norte', solicitud_estado='pendiente',
                              solicitud_urgencia='vencida', cargo=str(self.cargo.pk))
        seguimiento = respuesta.context['seguimiento']
        self.assertEqual(seguimiento['avisos']['vencida'], 1)
        self.assertEqual(seguimiento['avisos']['por_vencer'], 1)
        self.assertEqual([s.pk for s in seguimiento['pagina']], [primera.pk])
        respuesta = self.tubo(solicitud_busqueda=segunda.codigo, solicitud_urgencia='por_vencer')
        self.assertEqual([s.pk for s in respuesta.context['seguimiento']['pagina']], [segunda.pk])
