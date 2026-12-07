"""S1-S10: resultado individual por funcionario y alertas de reclamos en la interfaz.

Todo se comprueba por la interfaz pública (HTTP): perfil, tablero del Delegado, detalle
de funcionario, listado R7 y los ítems fijos del período. El resultado es el propio de
cada funcionario y el ajuste de reconocimientos se aplica sobre esa base personal.
"""
from datetime import date
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades, HOY, crear_asignacion, crear_usuario, imagen_png
from agenda.tests.test_portal import confirmar_puntaje
from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import MetaItem, MetaReconocimientos, Periodo
from organizacion.felicitaciones_reclamos import crear
from organizacion.models import FelicitacionReclamo


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ResultadoIndividualTests(BaseActividades):
    """Perfil, tablero y detalle muestran la base propia, el ajuste personal y el resultado."""

    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def avance_propio(self, persona, avance, objetivo=10):
        """Meta y avance propios de una persona: la base individual de su resultado."""
        crear_asignacion(persona, self.item, objetivo=objetivo)
        for _ in range(avance):
            evidencia = self.crear_evidencia(self.crear_actividad(funcionario=persona))
            evidencia.aprobar(self.delegado)
            confirmar_puntaje(evidencia.actividad, self.delegado)

    def base_cargo(self, avance, objetivo=10):
        """Plantilla del cargo y, además, la meta y el avance propios de la persona."""
        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=objetivo)
        self.avance_propio(self.funcionario, avance, objetivo)

    def felicitacion(self, fecha=date(2026, 10, 20), funcionario=None):
        return crear(self.delegado, {
            'tipo': 'felicitacion', 'fecha': fecha, 'asunto': 'Felicitación',
            'descripcion': 'Detalle', 'procedencia': 'Vecino',
            'funcionario': str((funcionario or self.funcionario).pk),
        }, imagen_png('respaldo.png'))

    def reclamo(self, fecha=date(2026, 10, 20), funcionario=None, delegacion=None):
        return FelicitacionReclamo.objects.create(
            tipo='reclamo', fecha=fecha, asunto='Mala atención', descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario or self.funcionario,
            delegacion=delegacion or self.delegacion, creado_por=self.delegado)

    def abrir(self, nombre, usuario=None, args=(), **parametros):
        self.client.force_login(usuario or self.funcionario)
        respuesta = self.client.get(reverse(nombre, args=args), parametros)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def assert_individual(self, respuesta, base, felicitaciones, reclamos, puntaje):
        self.assertContains(
            respuesta, f'<dt>Base propia del funcionario</dt><dd>{base}%</dd>', html=True)
        self.assertContains(
            respuesta,
            f'<dt>Felicitaciones del período</dt><dd>{felicitaciones} × 10 puntos</dd>',
            html=True)
        self.assertContains(
            respuesta, f'<dt>Reclamos del período</dt><dd>{reclamos} × -30 puntos</dd>',
            html=True)
        self.assertContains(
            respuesta,
            f'<dt>Resultado individual (límite 0–120)</dt><dd><b>{puntaje}%</b></dd>',
            html=True)

    def test_felicitacion_y_reclamo_sobre_la_base_del_cargo(self):
        self.base_cargo(8)
        self.assert_individual(self.abrir('agenda:perfil'), 80, 0, 0, 80)
        self.felicitacion()
        self.assert_individual(self.abrir('agenda:perfil'), 80, 1, 0, 90)
        self.reclamo()
        # 80 + 10 − 30 = 60: la felicitación y el reclamo se suman sobre la misma base.
        self.assert_individual(self.abrir('agenda:perfil'), 80, 1, 1, 60)
        detalle = self.abrir('agenda:funcionario_detalle', self.delegado, args=[self.funcionario.pk])
        self.assert_individual(detalle, 80, 1, 1, 60)

    def test_cada_reclamo_resta_treinta_y_el_piso_es_cero(self):
        self.base_cargo(8)
        for cantidad, puntaje in ((1, 50), (2, 20), (3, 0)):
            with self.subTest(reclamos=cantidad):
                while FelicitacionReclamo.objects.filter(tipo='reclamo').count() < cantidad:
                    self.reclamo()
                respuesta = self.abrir('agenda:perfil')
                self.assert_individual(respuesta, 80, 0, cantidad, puntaje)
        self.assertContains(respuesta, 'sin tope serían -10%')

    def test_techo_ciento_veinte_y_companero_intacto(self):
        self.base_cargo(11)
        par = crear_usuario('par.resultado@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        # La compañera tiene su propia meta y su propio avance: no hereda los del cargo.
        self.avance_propio(par, 11)
        for _ in range(2):
            self.felicitacion()
        self.assert_individual(self.abrir('agenda:perfil'), 110, 2, 0, 120)
        self.assert_individual(self.abrir('agenda:perfil', par), 110, 0, 0, 110)
        tablero = self.abrir('agenda:dashboard', self.delegado)
        self.assertContains(tablero, '<span class="sem v">120%</span>', html=True)
        self.assertContains(tablero, 'Base de su resultado 110% · ajuste personal 20 puntos · '
                                     '2 felicitaciones y 0 reclamos del período')
        self.assertContains(tablero, 'Base de su resultado 110% · ajuste personal 0 puntos · '
                                     '0 felicitaciones y 0 reclamos del período')

    def test_registros_historicos_y_sin_respaldo_no_puntuan(self):
        self.base_cargo(8)
        historico = FelicitacionReclamo.objects.create(
            tipo='felicitacion', fecha=date(2025, 5, 5), asunto='Histórico', descripcion='Detalle',
            procedencia='Vecino', delegacion=self.delegacion, creado_por=self.delegado)
        sin_respaldo = FelicitacionReclamo.objects.create(
            tipo='felicitacion', fecha=date(2026, 10, 22), asunto='Sin respaldo',
            descripcion='Detalle', procedencia='Vecino', funcionario=self.funcionario,
            delegacion=self.delegacion, creado_por=self.delegado)
        respuesta = self.abrir('agenda:perfil')
        self.assert_individual(respuesta, 80, 0, 0, 80)
        # Los registros antiguos se conservan como información de la delegación.
        self.assertContains(self.abrir('organizacion:felicitacion_reclamo_list', self.delegado), 'Histórico')
        detalle = self.abrir('organizacion:felicitacion_reclamo_detail', self.delegado, args=[historico.pk])
        self.assertContains(detalle, 'Sin funcionario asignado')
        self.assertEqual(sin_respaldo.funcionario_id, self.funcionario.pk)

    def test_registros_fuera_del_periodo_y_de_otra_delegacion_no_cuentan(self):
        self.base_cargo(8)
        self.reclamo(fecha=date(2026, 9, 30))
        self.reclamo(fecha=date(2027, 1, 2))
        self.reclamo(delegacion=self.otra_delegacion)
        # El período seleccionado y la delegación del registro acotan el conteo.
        self.assert_individual(self.abrir('agenda:perfil'), 80, 0, 0, 80)

    def test_traslado_no_filtra_conteos_entre_delegaciones(self):
        self.base_cargo(8)
        self.reclamo()
        Usuario.objects.filter(pk=self.funcionario.pk).update(delegacion=self.otra_delegacion)
        self.funcionario.refresh_from_db()
        # Ya en otra delegación, el registro anterior de Norte no se le atribuye.
        self.assert_individual(self.abrir('agenda:perfil'), 0, 0, 0, 0)
        tablero = self.abrir('agenda:dashboard', self.delegado)
        self.assertNotContains(tablero, self.funcionario.get_full_name())
        self.assertContains(self.abrir('agenda:dashboard', self.delegado_ajeno),
                            'Base de su resultado 0% · ajuste personal 0 puntos · 0 felicitaciones y 0 reclamos del período')

    def test_meta_del_periodo_no_cambia_la_formula_y_el_maximo_cero_compara(self):
        self.base_cargo(8)
        self.reclamo()
        self.assert_individual(self.abrir('agenda:perfil'), 80, 0, 1, 50)
        MetaReconocimientos.objects.create(funcionario=self.funcionario, periodo=self.periodo,
                                          minimo_felicitaciones=2, maximo_reclamos=0)
        respuesta = self.abrir('agenda:perfil')
        self.assert_individual(respuesta, 80, 0, 1, 50)
        self.assertContains(respuesta, 'Ítems de felicitaciones y reclamos del período Trimestre demo: '
                                       '0 de 2 felicitaciones (bajo el mínimo) · '
                                       '1 de 0 reclamos (máximo excedido). '
                                       'Las metas comparan cantidades y no cambian el puntaje.')

    def test_maximo_cero_sin_reclamos_se_cumple_y_el_minimo_es_opcional(self):
        self.base_cargo(8)
        MetaReconocimientos.objects.create(funcionario=self.funcionario, periodo=self.periodo,
                                          maximo_reclamos=0)
        respuesta = self.abrir('agenda:perfil')
        self.assertContains(respuesta, '0 de 0 reclamos (dentro del máximo). '
                                       'Las metas comparan cantidades y no cambian el puntaje.')
        self.assertNotContains(respuesta, 'felicitaciones (')
        self.assert_individual(respuesta, 80, 0, 0, 80)
        MetaReconocimientos.objects.filter(funcionario=self.funcionario,
                                          periodo=self.periodo).update(minimo_felicitaciones=1)
        respuesta = self.abrir('agenda:perfil')
        self.assertContains(respuesta, '0 de 1 felicitaciones (bajo el mínimo) · '
                                       '0 de 0 reclamos (dentro del máximo). '
                                       'Las metas comparan cantidades y no cambian el puntaje.')

    def test_la_meta_de_otro_periodo_no_se_compara(self):
        self.base_cargo(8)
        otro = Periodo.objects.create(nombre='Otro período', fecha_inicio=date(2027, 1, 1),
                                      fecha_fin=date(2027, 3, 31))
        MetaReconocimientos.objects.create(funcionario=self.funcionario, periodo=otro,
                                          minimo_felicitaciones=9, maximo_reclamos=9)
        respuesta = self.abrir('agenda:perfil')
        self.assertNotContains(respuesta, 'de 9 felicitaciones')
        self.assertNotContains(respuesta, 'Ítems de felicitaciones y reclamos')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ListaReclamosAlertaTests(BaseActividades):
    """La lista R7 muestra la alerta de RRHH solo al Delegado de la delegación activa."""

    lista = 'organizacion:felicitacion_reclamo_list'

    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def reclamo(self, fecha, funcionario):
        return FelicitacionReclamo.objects.create(
            tipo='reclamo', fecha=fecha, asunto='Mala atención', descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario,
            delegacion=funcionario.delegacion, creado_por=self.delegado)

    def abrir(self, usuario):
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse(self.lista))
        self.assertEqual(respuesta.status_code, 200)
        return respuesta

    def test_alerta_identifica_funcionario_y_motivo_solo_para_el_delegado(self):
        for _ in range(2):
            self.reclamo(date(2026, 10, 2), self.funcionario)
        alerta = self.abrir(self.delegado)
        self.assertContains(alerta, 'Alerta de reclamos')
        self.assertContains(alerta, 'Prueba Funcionario')
        self.assertContains(alerta, '2 reclamos en Q4 2026')
        self.assertContains(alerta, '2 o más reclamos en el mismo trimestre')
        self.assertContains(alerta, 'Informe a RRHH')
        for actor in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=actor.rol):
                self.assertNotContains(self.abrir(actor), 'Alerta de reclamos')

    def test_sin_reclamos_del_trimestre_actual_no_hay_alerta(self):
        self.reclamo(date(2026, 5, 5), self.funcionario)
        self.reclamo(date(2026, 5, 20), self.funcionario)
        self.assertNotContains(self.abrir(self.delegado), 'Alerta de reclamos')

    def test_otra_delegacion_no_se_mezcla(self):
        ajeno = crear_usuario('ajeno.alerta@example.com', Rol.FUNCIONARIO,
                              self.otra_delegacion, self.cargo)
        for _ in range(2):
            self.reclamo(date(2026, 10, 3), ajeno)
        self.assertNotContains(self.abrir(self.delegado), 'Alerta de reclamos')
        self.assertContains(self.abrir(self.delegado_ajeno), 'Alerta de reclamos')
