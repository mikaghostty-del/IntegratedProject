"""Contrato HTTP de la agenda canónica: cálculo, alcance y navegación."""
from datetime import date
from decimal import Decimal

from django.apps import apps
from django.test import SimpleTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.db import connection
from django.urls import reverse

from actividades.models import Actividad, Evidencia, Validacion
from actividades.tests.base import BaseActividades, crear_asignacion, crear_usuario
from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, Item, MetaItem, Periodo


def confirmar_puntaje(actividad, delegado):
    actividad.tipo_declarado = 'ejecucion'
    actividad.beneficiario_declarado = 'otro'
    actividad.save(update_fields=['tipo_declarado', 'beneficiario_declarado'])
    actividad.revisar_puntaje(delegado, revision=actividad.revision_puntaje,
                             tipo='ejecucion', beneficiario='otro', puntuar=True)


class CalculoTests(SimpleTestCase):
    def test_ejemplos_y_limites_del_origen(self):
        from agenda.cumplimiento import (porcentaje_item, ponderado_item,
                                   redondear, nivel, promedio)
        pct = porcentaje_item(214, 270)
        self.assertEqual(redondear(pct), 79)
        self.assertEqual(ponderado_item(25, pct).quantize(Decimal('.01')), Decimal('19.81'))
        self.assertEqual(porcentaje_item(400, 270), 120)
        self.assertEqual(porcentaje_item(1, 0), 0)
        self.assertEqual(promedio([]), 0)
        self.assertEqual(promedio([20, 80]), 50)
        for valor, esperado in [('79.5', 'verde'), ('59.5', 'ambar'), ('59.4', 'rojo')]:
            self.assertEqual(nivel(Decimal(valor)), esperado)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PortalTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.funcionario.first_name = 'PropioCentinela'
        cls.funcionario.save()
        cls.par = crear_usuario('par@example.com', Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.par.first_name = 'ColegaCentinela'
        cls.par.save()
        cls.ajeno = crear_usuario('ajeno@example.com', Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)
        cls.ajeno.first_name = 'AjenoCentinela'
        cls.ajeno.save()
        cls.meta = MetaItem.objects.create(item=cls.item, periodo=cls.periodo, objetivo=4, peso=100)
        MetaItem.objects.create(item=cls.item_otra_delegacion, periodo=cls.periodo, objetivo=2, peso=100)
        # Cada persona necesita su propia asignación para que sus registros aporten.
        crear_asignacion(cls.funcionario, cls.item, objetivo=4)
        crear_asignacion(cls.par, cls.item, objetivo=4)
        crear_asignacion(cls.ajeno, cls.item_otra_delegacion, objetivo=2)

    def setUp(self):
        self.propia = self.crear_actividad(ingresa_agenda=True, descripcion='DescripcionPropia')
        self.evidencia = self.crear_evidencia(self.propia)
        self.colega = self.crear_actividad(funcionario=self.par, ingresa_agenda=True,
            descripcion='DescripcionColega', contacto='ContactoColega', telefono='+56922222222')
        self.evidencia_colega = self.crear_evidencia(self.colega)
        self.ajena = self.crear_actividad(funcionario=self.ajeno, item=self.item_otra_delegacion,
            ingresa_agenda=True, descripcion='DescripcionAjena', contacto='ContactoAjeno', telefono='+56933333333')
        self.evidencia_ajena = self.crear_evidencia(self.ajena)
        self.sin_agenda = self.crear_actividad(descripcion='NoMarcada')

    def estado_dominio(self):
        return [list(modelo.objects.order_by('pk').values())
                for modelo in (Actividad, Evidencia, Validacion, Item, MetaItem, Periodo)]

    def abrir(self, usuario, ruta, datos=None):
        self.client.force_login(usuario)
        return self.client.get(ruta, datos or {})

    def sin_ajenos(self, respuesta, propios=False):
        for texto in ['AjenoCentinela', 'DescripcionAjena', 'ContactoAjeno', '+56933333333',
                      'Visitas B', reverse('actividades:archivo_evidencia', args=[self.evidencia_ajena.pk])]:
            self.assertNotContains(respuesta, texto)
        if propios:
            for texto in ['ColegaCentinela', 'DescripcionColega', 'ContactoColega', '+56922222222',
                          reverse('actividades:archivo_evidencia', args=[self.evidencia_colega.pk])]:
                self.assertNotContains(respuesta, texto)

    def test_entrada_por_rol_y_login(self):
        self.assertEqual(self.client.get('/agenda/').status_code, 302)
        for usuario, destino in [(self.funcionario, '/agenda/perfil/'),
                                 (self.delegado, '/cuentas/inicio/'),
                                 (self.coordinador, '/agenda/delegaciones/'),
                                 (self.administrador, '/agenda/administrador/')]:
            self.assertRedirects(self.abrir(usuario, '/agenda/'), destino)

    def test_perfil_cuenta_solo_aprobacion_actual_en_periodo(self):
        respuesta = self.abrir(self.funcionario, '/agenda/perfil/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, '<b>0%</b>', html=True)
        self.assertContains(respuesta, 'Pendientes')
        self.sin_ajenos(respuesta, propios=True)
        # La decisión canónica actualiza inmediatamente el cálculo, sin sincronización.
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(reverse('actividades:validar', args=[self.evidencia.pk]),
                                         {'accion': 'aprobar'}).status_code, 302)
        confirmar_puntaje(self.propia, self.delegado)
        respuesta = self.abrir(self.funcionario, '/agenda/perfil/')
        self.assertContains(respuesta, '<b>25%</b>', html=True)  # 1 aprobada de meta 4 en el cargo
        self.evidencia_colega.rechazar(self.delegado, 'No corresponde')
        respuesta = self.abrir(self.delegado, '/agenda/delegado/')
        self.assertContains(respuesta, '25%')  # el cargo comparte el resultado
        self.assertEqual(Validacion.objects.count(), 2)
        self.assertEqual([m.__name__ for m in apps.get_app_config('agenda').get_models()], [])

    def test_periodo_cerrado_mantiene_identidad_y_avance_tras_editar_meta_actual(self):
        self.evidencia.aprobar(self.delegado)
        confirmar_puntaje(self.propia, self.delegado)
        self.periodo.abierto = False
        self.periodo.save()
        nuevo = Periodo.objects.create(nombre='Siguiente', fecha_inicio=date(2027, 1, 1),
                                       fecha_fin=date(2027, 3, 31), abierto=True)
        meta_nueva = MetaItem.objects.create(item=self.item, periodo=nuevo, objetivo=80, peso=100)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(reverse('indicadores:pautas'), {
            'accion': 'guardar', 'cargo': self.cargo.pk, 'periodo': nuevo.pk,
            'filas-TOTAL_FORMS': '1', 'filas-INITIAL_FORMS': '1',
            'filas-0-meta': meta_nueva.pk, 'filas-0-nombre': self.item.nombre,
            'filas-0-peso': '100', 'filas-0-objetivo': '40',
        }).status_code, 302)
        for usuario, url in [(self.funcionario, '/agenda/perfil/')]:
            respuesta = self.abrir(usuario, url, {'periodo': self.periodo.pk})
            self.assertContains(respuesta, self.periodo.nombre)
            self.assertContains(respuesta, '25%')
        # La delegación promedia los resultados individuales: (25 + 0) / 2 = 12,5 → 13 %.
        respuesta = self.abrir(self.coordinador, '/agenda/delegaciones/', {'periodo': self.periodo.pk})
        self.assertContains(respuesta, self.periodo.nombre)
        self.assertContains(respuesta, '13%')
        self.assertContains(self.abrir(self.funcionario, '/agenda/perfil/'), '0%')

    def test_no_periodo_no_convierte_todo_el_historial_en_avance(self):
        self.evidencia.aprobar(self.delegado)
        Periodo.objects.update(abierto=False)
        respuesta = self.abrir(self.funcionario, '/agenda/perfil/')
        self.assertContains(respuesta, 'No hay un período abierto')
        self.assertContains(respuesta, '0%')
        self.assertNotContains(self.abrir(self.funcionario, '/agenda/tubo/'), 'DescripcionPropia')

    def test_limites_inclusivos_y_exclusion_fuera_de_periodo(self):
        for fecha in [self.periodo.fecha_inicio, self.periodo.fecha_fin]:
            self.crear_evidencia(self.crear_actividad(fecha=fecha)).aprobar(self.delegado)
        # Evidencia válida en otro período, sin cambiar el contrato de escritura.
        anterior = Periodo.objects.create(nombre='Anterior', fecha_inicio=date(2026, 7, 1),
                                         fecha_fin=date(2026, 9, 30), abierto=False)
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        Periodo.objects.filter(pk=anterior.pk).update(abierto=True)
        self.crear_evidencia(self.crear_actividad(fecha=date(2026, 9, 30))).aprobar(self.delegado)
        respuesta = self.abrir(self.funcionario, '/agenda/perfil/', {'periodo': self.periodo.pk})
        self.assertContains(respuesta, '100%')
        self.assertContains(self.abrir(self.funcionario, '/agenda/perfil/'), '0%')

    def test_tubo_funcionario_listado_delegacion_sin_fotos_de_pares(self):
        self.evidencia.aprobar(self.delegado)
        self.evidencia_colega.aprobar(self.delegado)
        respuesta = self.abrir(self.funcionario, '/agenda/tubo/', {'seccion': 'realizadas'})
        self.assertContains(respuesta, 'DescripcionPropia')
        self.assertContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
        self.assertNotContains(respuesta, 'NoMarcada')
        self.sin_ajenos(respuesta)
        self.assertContains(respuesta, 'DescripcionColega')
        self.assertContains(respuesta, 'ContactoColega')
        self.assertNotContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia_colega.pk]))
        respuesta = self.abrir(self.funcionario, '/agenda/tubo/', {'funcionario': self.par.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, 'DescripcionPropia')
        self.sin_ajenos(respuesta)
        self.assertContains(respuesta, 'DescripcionColega')
        self.assertNotContains(respuesta, reverse('actividades:archivo_evidencia', args=[self.evidencia_colega.pk]))

    def test_tubo_delegado_solo_su_delegacion_y_filtros(self):
        self.evidencia.aprobar(self.delegado)
        self.evidencia_colega.aprobar(self.delegado)
        respuesta = self.abrir(self.delegado, '/agenda/tubo/', {'seccion': 'realizadas'})
        self.assertContains(respuesta, 'DescripcionColega')
        self.sin_ajenos(respuesta)
        filtrado = self.abrir(self.delegado, '/agenda/tubo/', {'funcionario': self.par.pk})
        self.assertContains(filtrado, 'DescripcionColega')
        self.assertNotContains(filtrado, 'DescripcionPropia')
        vacio = self.abrir(self.delegado, '/agenda/tubo/', {'item': self.item_otra_delegacion.pk})
        self.assertEqual(vacio.status_code, 200)
        self.sin_ajenos(vacio)
        self.assertNotContains(vacio, 'DescripcionColega')

    def test_estados_del_tubo_tampoco_filtran_metadatos_ajenos(self):
        self.evidencia_ajena.aprobar(self.delegado_ajeno)
        self.evidencia_colega.rechazar(self.delegado, 'Revisar')
        self.crear_evidencia().rechazar(self.delegado, 'Revisar propia')
        respuesta = self.abrir(self.funcionario, '/agenda/tubo/', {'seccion': 'mis'})
        self.assertContains(respuesta, '<option value="pendiente">Pendiente</option>', html=True)
        self.assertNotContains(respuesta, 'value="aprobada"')
        self.assertContains(respuesta, '<option value="rechazada">Rechazada</option>', html=True)
        self.sin_agenda.ingresa_agenda = True
        self.sin_agenda.save(update_fields=['ingresa_agenda'])
        respuesta = self.abrir(self.funcionario, '/agenda/tubo/', {'seccion': 'mis', 'estado': 'sin_evidencia'})
        self.assertContains(respuesta, 'NoMarcada')
        self.assertNotContains(respuesta, 'DescripcionPropia')
        vacio = self.abrir(self.funcionario, '/agenda/tubo/', {'estado': 'aprobada'})
        self.assertNotContains(vacio, 'DescripcionPropia')
        self.assertNotContains(vacio, 'NoMarcada')
        self.sin_ajenos(vacio)
        self.assertNotContains(vacio, 'DescripcionColega')
        self.assertNotContains(vacio, reverse('actividades:archivo_evidencia', args=[self.evidencia_colega.pk]))

    def test_globales_solo_agregados_incluso_tubo_y_detalle_delegacion(self):
        for usuario in [self.coordinador, self.administrador]:
            for ruta in ['/agenda/delegaciones/', f'/agenda/delegaciones/{self.delegacion.pk}/', '/agenda/tubo/']:
                respuesta = self.abrir(usuario, ruta)
                self.assertEqual(respuesta.status_code, 200)
                if ruta != f'/agenda/delegaciones/{self.delegacion.pk}/':
                    for nombre in ['PropioCentinela', 'ColegaCentinela']:
                        self.assertNotContains(respuesta, nombre)
                for texto in ['AjenoCentinela', 'DescripcionPropia', 'DescripcionColega', 'DescripcionAjena',
                              'ContactoColega', 'ContactoAjeno', '+56922222222', '+56933333333',
                              '/archivo/', '/agenda/delegado/funcionario/', 'name="funcionario"']:
                    self.assertNotContains(respuesta, texto)
            self.assertEqual(self.abrir(usuario, '/agenda/tubo/', {'funcionario': self.funcionario.pk}).status_code, 400)

    def test_detalle_delegado_exige_funcionario_y_misma_delegacion(self):
        ruta = f'/agenda/delegado/funcionario/{self.par.pk}/'
        respuesta = self.abrir(self.delegado, ruta)
        self.assertContains(respuesta, 'ColegaCentinela')
        self.assertContains(respuesta, reverse('actividades:cola_validacion'))
        self.assertContains(respuesta, reverse('actividades:historial_validaciones'))
        self.assertContains(respuesta, reverse('indicadores:metas'))
        self.assertContains(respuesta, reverse('actividades:asignar'))
        self.sin_ajenos(respuesta)
        for pk in [self.ajeno.pk, self.delegado.pk, self.coordinador.pk, 999999]:
            self.assertEqual(self.abrir(self.delegado, f'/agenda/delegado/funcionario/{pk}/').status_code, 404)

    def test_matriz_roles_directos_y_post_no_escribe(self):
        rutas = {'/agenda/perfil/': [Rol.FUNCIONARIO], '/agenda/delegado/': [Rol.DELEGADO],
                 f'/agenda/delegado/funcionario/{self.par.pk}/': [Rol.DELEGADO],
                 '/agenda/delegaciones/': [Rol.COORDINADOR, Rol.ADMINISTRADOR],
                 f'/agenda/delegaciones/{self.delegacion.pk}/': [Rol.COORDINADOR, Rol.ADMINISTRADOR],
                 '/agenda/administrador/': [Rol.ADMINISTRADOR],
                 '/agenda/tubo/': list(Rol.values), '/agenda/': list(Rol.values)}
        antes = self.estado_dominio()
        for usuario in [self.funcionario, self.delegado, self.coordinador, self.administrador]:
            self.client.force_login(usuario)
            for ruta, roles in rutas.items():
                with self.subTest(rol=usuario.rol, ruta=ruta):
                    respuesta = self.client.get(ruta)
                    self.assertEqual(respuesta.status_code, (302 if ruta == '/agenda/' else 200)
                                     if usuario.rol in roles else 403)
                    self.assertEqual(self.client.post(ruta, {'objetivo': 999}).status_code,
                                     405 if usuario.rol in roles else 403)
        self.assertEqual(antes, self.estado_dominio())

    def test_filtros_malformados_y_periodos_solapados_controlados(self):
        antes = self.estado_dominio()
        for ruta in ['/agenda/tubo/', '/agenda/perfil/', '/agenda/delegado/', '/agenda/delegaciones/']:
            usuario = (self.delegado if ruta == '/agenda/delegado/' else
                       self.coordinador if ruta == '/agenda/delegaciones/' else self.funcionario)
            for valor in ['abc', '-1', '1.5', '9' * 100, '0']:
                self.assertEqual(self.abrir(usuario, ruta, {'periodo': valor}).status_code, 400)
        for campo in ['item', 'funcionario']:
            for valor in ['abc', '-1', '1.5', '9' * 100]:
                self.assertEqual(self.abrir(self.delegado, '/agenda/tubo/', {campo: valor}).status_code, 400)
        self.assertEqual(self.abrir(self.funcionario, '/agenda/tubo/', {'estado': 'inventado'}).status_code, 400)
        self.assertEqual(self.abrir(self.funcionario, '/agenda/perfil/', {'periodo': 999999}).status_code, 404)
        Periodo.objects.create(nombre='Solapado', fecha_inicio=self.periodo.fecha_inicio,
                               fecha_fin=self.periodo.fecha_fin, abierto=False)
        self.assertEqual(self.abrir(self.funcionario, '/agenda/perfil/').status_code, 400)
        # El período solapado es una fixture deliberada, no un efecto de GET.
        despues = self.estado_dominio()
        despues[-1] = [p for p in despues[-1] if p['id'] == self.periodo.pk]
        self.assertEqual(antes, despues)

    def test_fotos_siguen_endpoint_canonico_sin_apertura_por_agenda(self):
        ruta = reverse('actividades:archivo_evidencia', args=[self.evidencia_ajena.pk])
        for usuario, codigo in [(self.funcionario, 404), (self.delegado, 404),
                                (self.coordinador, 403), (self.administrador, 403)]:
            self.assertEqual(self.abrir(usuario, ruta).status_code, codigo)
        for usuario in [self.funcionario, self.delegado]:
            respuesta = self.abrir(usuario, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
            self.assertEqual(respuesta.status_code, 200)
            respuesta.close()
        rutas_fuera_de_alcance = [f'/agenda/evidencias/{self.evidencia.pk}/', '/agenda/compromiso/',
            '/agenda/administrador/parametros/', '/agenda/avisos/1/leer/', '/agenda/actividades/',
            '/agenda/actividades/nueva/', '/agenda/actividades/1/editar/', '/agenda/actividades/1/evidencia/',
            '/agenda/actividades/1/tubo/', '/agenda/actividades/1/desactivar/', '/agenda/delegado/ponderaciones/',
            '/agenda/delegado/validacion/', '/agenda/delegado/validacion/1/', '/agenda/administrador/periodos/']
        for usuario in [self.funcionario, self.delegado, self.coordinador, self.administrador]:
            self.client.force_login(usuario)
            for ruta in rutas_fuera_de_alcance:
                self.assertEqual(self.client.get(ruta).status_code, 404)
                self.assertEqual(self.client.post(ruta, {'accion': 'aprobar'}).status_code, 404)

    def test_sesion_revocada_no_accede(self):
        self.client.force_login(self.funcionario)
        self.funcionario.is_active = False
        self.funcionario.save(update_fields=['is_active'])
        self.funcionario.is_active = True
        self.funcionario.save(update_fields=['is_active'])
        self.assertEqual(self.client.get('/agenda/perfil/').status_code, 302)

    def test_navegacion_preserva_operaciones_canonicas(self):
        for usuario, ruta in [(self.funcionario, 'agenda:perfil'), (self.delegado, 'cuentas:inicio'),
                                (self.coordinador, 'agenda:delegaciones'), (self.administrador, 'agenda:panel_admin')]:
            self.client.force_login(usuario)
            respuesta = self.client.get(reverse('cuentas:inicio'), follow=True)
            self.assertContains(respuesta, reverse(ruta))
            self.assertContains(respuesta, reverse('agenda:tubo'))
            self.assertContains(respuesta, reverse('cuentas:mi_cuenta'))
            self.assertContains(respuesta, reverse('cuentas:salir'))
        respuesta = self.abrir(self.administrador, '/agenda/administrador/')
        for nombre in ['cuentas:usuarios_list', 'organizacion:delegacion_list', 'organizacion:cargo_list', 'indicadores:periodos']:
            self.assertContains(respuesta, reverse(nombre))
        self.assertNotContains(respuesta, 'acciones de negocio no implementados')

    def test_cada_funcionario_conserva_su_propio_resultado_y_los_inactivos_no_lo_cambian(self):
        # El resultado es personal: no depende de quién hizo las actividades del cargo.
        for _ in range(3):
            evidencia = self.crear_evidencia()
            evidencia.aprobar(self.delegado)
            confirmar_puntaje(evidencia.actividad, self.delegado)
        tablero = self.abrir(self.delegado, '/agenda/delegado/')
        self.assertContains(tablero, '<span class="sem a">75%</span>', html=True)  # propia: 3 de 4
        self.assertContains(tablero, '<span class="sem r">0%</span>', html=True)  # el par no tiene avance propio
        self.assertContains(tablero, '<b>38%</b>', html=True)  # promedio de 75 % y 0 % = 37,5 %
        respuesta = self.abrir(self.coordinador, f'/agenda/delegaciones/{self.delegacion.pk}/')
        self.assertContains(respuesta, 'Cumplimiento por cargo')
        # El resumen global promedia los resultados individuales: (75 + 0) / 2 = 37,5 → 38 %.
        self.assertContains(respuesta, '<span class="sem r">38%</span>', html=True)
        self.par.is_active = False
        self.par.save(update_fields=['is_active'])
        # Desactivar a una persona no cambia el resultado propio de otra: 3 de 4 = 75 %.
        self.assertContains(self.abrir(self.funcionario, '/agenda/perfil/'), '<b>75%</b>', html=True)
        self.assertContains(self.abrir(self.delegado, '/agenda/delegado/'), '<b>75%</b>', html=True)

    def test_catalogos_inactivos_conservan_lecturas_historicas(self):
        self.evidencia.aprobar(self.delegado)
        confirmar_puntaje(self.propia, self.delegado)
        self.item.activo = False
        self.item.save(update_fields=['activo'])
        self.cargo.desactivar()
        self.delegacion.desactivar()
        respuesta = self.abrir(self.funcionario, '/agenda/perfil/')
        self.assertContains(respuesta, self.item.nombre)
        self.assertContains(respuesta, '<b>25%</b>', html=True)
        self.assertContains(self.abrir(self.funcionario, '/agenda/tubo/', {'seccion': 'realizadas'}), 'DescripcionPropia')
        self.assertContains(self.abrir(self.coordinador, '/agenda/delegaciones/'), self.delegacion.nombre)

    def test_consultas_no_crecen_por_cada_miembro(self):
        self.client.force_login(self.delegado)
        with CaptureQueriesContext(connection) as inicial:
            self.assertEqual(self.client.get('/agenda/delegado/').status_code, 200)
        for indice in range(8):
            crear_usuario(f'carga{indice}@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        with CaptureQueriesContext(connection) as ampliado:
            self.assertEqual(self.client.get('/agenda/delegado/').status_code, 200)
        self.assertLessEqual(len(ampliado), len(inicial) + 1)
        # El inicio del delegado integra resumen, mesa y tablero: el tope es fijo, no por miembro.
        self.assertLessEqual(len(ampliado), 30)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class CalculoIndividualTests(BaseActividades):
    """S1, S4 y S5: perfil y equipo usan la meta y el avance propios de cada persona."""

    def setUp(self):
        self.par = crear_usuario('par.individual@example.com', Rol.FUNCIONARIO,
                                 self.delegacion, self.cargo)

    def plantilla(self, objetivo, item=None, peso=100):
        """Plantilla del cargo: ya no es la base personal, pero se conserva igual."""
        return MetaItem.objects.create(item=item or self.item, periodo=self.periodo,
                                       objetivo=objetivo, peso=peso)

    def aprobar(self, cantidad=1, persona=None, item=None):
        """Deja ``cantidad`` evidencias aprobadas y puntuables de esa persona."""
        for _ in range(cantidad):
            evidencia = self.crear_evidencia(self.crear_actividad(
                funcionario=persona or self.funcionario, item=item or self.item))
            evidencia.aprobar(self.delegado)
            confirmar_puntaje(evidencia.actividad, self.delegado)

    def abrir(self, usuario, ruta='/agenda/perfil/'):
        self.client.force_login(usuario)
        respuesta = self.client.get(ruta)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def test_dos_funcionarios_del_mismo_cargo_cuentan_su_propia_asignacion(self):
        self.plantilla(objetivo=4)
        crear_asignacion(self.funcionario, self.item, objetivo=4)
        crear_asignacion(self.par, self.item, objetivo=2)
        self.aprobar(1, persona=self.funcionario)
        self.aprobar(2, persona=self.par)
        # Mismo cargo y mismo ítem: cada uno responde por su propia cantidad exigida.
        self.assertContains(self.abrir(self.funcionario), '<b>25%</b>', html=True)
        self.assertContains(self.abrir(self.funcionario), '1/4')
        self.assertContains(self.abrir(self.par), '<b>100%</b>', html=True)
        self.assertContains(self.abrir(self.par), '2/2')

    def test_sin_asignacion_propia_el_total_es_cero_y_la_companera_conserva_el_suyo(self):
        self.plantilla(objetivo=4)
        crear_asignacion(self.funcionario, self.item, objetivo=4)
        self.aprobar(4, persona=self.funcionario)
        self.aprobar(4, persona=self.par)
        self.assertContains(self.abrir(self.funcionario), '<b>100%</b>', html=True)
        # Sin fila propia no hay base personal: la plantilla del cargo no la reemplaza.
        self.assertContains(self.abrir(self.par), '<b>0%</b>', html=True)
        self.assertContains(self.abrir(self.par), 'No hay una pauta para este cargo y período.')
        tablero = self.abrir(self.delegado, '/agenda/delegado/')
        self.assertContains(tablero, '<span class="sem v">100%</span>', html=True)
        self.assertContains(tablero, '<span class="sem r">0%</span>', html=True)
        # El promedio del equipo usa los resultados individuales: (100 + 0) / 2.
        self.assertContains(tablero, '<b>50%</b>', html=True)
        # Los registros aprobados de quien no tiene asignación siguen guardados.
        self.assertEqual(Actividad.objects.filter(funcionario=self.par, evidencia__estado='aprobada').count(), 4)

    def test_tope_ciento_veinte_por_persona(self):
        self.plantilla(objetivo=10)
        crear_asignacion(self.funcionario, self.item, objetivo=2)
        crear_asignacion(self.par, self.item, objetivo=10)
        self.aprobar(3, persona=self.funcionario)
        self.aprobar(5, persona=self.par)
        # 3 de 2 = 150 % se recorta a 120 % solo para quien tiene esa meta exigida.
        perfil = self.abrir(self.funcionario)
        self.assertContains(perfil, '<b>120%</b>', html=True)
        self.assertContains(perfil, '3/2')
        self.assertContains(self.abrir(self.par), '<b>50%</b>', html=True)

    def test_traslado_no_resucita_el_avance_de_los_items_anteriores(self):
        self.plantilla(objetivo=1)
        self.plantilla(objetivo=4, item=self.item_otro_cargo)
        crear_asignacion(self.funcionario, self.item, objetivo=1)
        self.aprobar(1, persona=self.funcionario)
        self.assertContains(self.abrir(self.funcionario), '<b>100%</b>', html=True)
        # Una compañera del cargo nuevo ya tiene avance propio: no se le hereda al trasladado.
        par = crear_usuario('par.nuevo@example.com', Rol.FUNCIONARIO, self.delegacion,
                            self.otro_cargo)
        crear_asignacion(par, self.item_otro_cargo, objetivo=4)
        self.aprobar(2, persona=par, item=self.item_otro_cargo)
        Usuario.objects.filter(pk=self.funcionario.pk).update(cargo=self.otro_cargo)
        self.funcionario.refresh_from_db()
        crear_asignacion(self.funcionario, self.item_otro_cargo, objetivo=4)
        respuesta = self.abrir(self.funcionario)
        self.assertContains(respuesta, '<b>0%</b>', html=True)
        self.assertContains(respuesta, self.item_otro_cargo.nombre)
        self.assertContains(respuesta, '0/4')
        # La fila y la actividad del alcance anterior se conservan, pero no vuelven a sumar.
        self.assertNotContains(respuesta, self.item.nombre)
        self.assertEqual(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario, item=self.item).count(), 1)
        self.assertEqual(Actividad.objects.filter(funcionario=self.funcionario).count(), 1)

    def test_equipo_usa_el_avance_propio_y_promedia_los_resultados_individuales(self):
        self.plantilla(objetivo=4)
        crear_asignacion(self.funcionario, self.item, objetivo=4)
        crear_asignacion(self.par, self.item, objetivo=2)
        self.aprobar(1, persona=self.funcionario)
        self.aprobar(2, persona=self.par)
        tablero = self.abrir(self.delegado, '/agenda/delegado/')
        self.assertContains(tablero, '<span class="sem r">25%</span>', html=True)
        self.assertContains(tablero, '<span class="sem v">100%</span>', html=True)
        # El total del equipo es el promedio de los totales individuales: 62,5 → 63 %.
        self.assertContains(tablero, '<b>63%</b>', html=True)
        self.assertContains(tablero, 'Base de su resultado 25% · ajuste personal 0 puntos')
        self.assertContains(tablero, 'Base de su resultado 100% · ajuste personal 0 puntos')
