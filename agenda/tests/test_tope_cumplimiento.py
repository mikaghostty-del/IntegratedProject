"""Tope por ítem y su contrato HTTP compartido, sin modificar evidencias."""
from datetime import date
from decimal import Decimal

from django.template.loader import render_to_string
from django.test import SimpleTestCase, override_settings
from django.urls import reverse

from actividades.models import Actividad, Evidencia, Validacion
from actividades.tests.base import BaseActividades, crear_asignacion, imagen_png
from indicadores.models import MetaItem
from agenda.cumplimiento import cumplimiento_item
from agenda.tests.test_portal import confirmar_puntaje


class LimiteTests(SimpleTestCase):
    def test_limites_antes_de_ponderar(self):
        for avance, porcentaje, aporte in ((10, 100, 25), (12, 120, 30), (13, 120, 30)):
            with self.subTest(avance=avance):
                self.assertEqual(cumplimiento_item(25, 10, avance), (porcentaje, aporte))
        self.assertEqual(cumplimiento_item(25, 0, 13), (0, 0))

    def test_visuales_escala_120_con_etiqueta_real(self):
        for pct, ancho, arco in ((0, '0.00', '0.00'), (100, '83.33', '219.92'),
                                  (120, '100.00', '263.90')):
            with self.subTest(pct=pct):
                barra = render_to_string('agenda/partials/barra.html', {'fila': {
                    'porcentaje': Decimal(pct), 'avance': 12, 'meta': 10}})
                self.assertIn(f'width:{ancho}%', barra)
                self.assertIn(f'<b>{pct}%</b>', barra)
                self.assertIn('aria-valuemax="120"', barra)
                self.assertIn(f'aria-valuenow="{pct}"', barra)
                medidor = render_to_string('agenda/partials/medidor.html', {'pct': pct})
                self.assertIn(f'stroke-dasharray="{arco} 263.9"', medidor)
                self.assertIn(f'<b>{pct}%</b>', medidor)
                self.assertIn('aria-valuemax="120"', medidor)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TopePublicoTests(BaseActividades):
    def abrir(self, usuario, ruta, datos=None):
        self.client.force_login(usuario)
        return self.client.get(ruta, datos or {})

    def test_aprobaciones_comparten_tope_y_preservan_registros_y_privacidad(self):
        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=10)
        crear_asignacion(self.funcionario, self.item, objetivo=10)
        for _ in range(10):
            evidencia = self.crear_evidencia()
            evidencia.aprobar(self.delegado)
            confirmar_puntaje(evidencia.actividad, self.delegado)
        for cantidad, esperado in ((10, 100), (12, 120), (13, 120)):
            if cantidad > 10:
                for _ in range(cantidad - Actividad.objects.count()):
                    evidencia = self.crear_evidencia()
                    evidencia.aprobar(self.delegado)
                    confirmar_puntaje(evidencia.actividad, self.delegado)
            antes = [list(m.objects.order_by('pk').values()) for m in (Actividad, Evidencia, Validacion)]
            perfil = self.abrir(self.funcionario, '/agenda/perfil/')
            self.assertContains(perfil, f'<b>{esperado}%</b>')
            metas = self.abrir(self.delegado, reverse('indicadores:metas'),
                                {'cargo': self.cargo.pk, 'funcionario': self.funcionario.pk})
            self.assertContains(metas, f'{cantidad} / 10 · <strong>{esperado}%</strong>')
            self.assertRegex(metas.content.decode(),
                             rf'width:(?:83\.33|100)%')
            resumen = self.abrir(self.coordinador, f'/agenda/delegaciones/{self.delegacion.pk}/')
            self.assertContains(resumen, f'{esperado}%')
            for pagina in (perfil, resumen):
                self.assertNotContains(pagina, '/archivo/')
            self.assertEqual(antes, [list(m.objects.order_by('pk').values()) for m in (Actividad, Evidencia, Validacion)])
        self.assertEqual(self.abrir(self.funcionario, reverse('indicadores:metas')).status_code, 403)
        self.assertEqual(self.abrir(self.funcionario, '/agenda/delegaciones/').status_code, 403)

    def test_sin_meta_no_aporta_a_perfil_ni_metas(self):
        self.crear_evidencia().aprobar(self.delegado)
        self.assertContains(self.abrir(self.funcionario, '/agenda/perfil/'), '<b>0%</b>')
        respuesta = self.abrir(self.delegado, reverse('indicadores:metas'),
                               {'cargo': self.cargo.pk, 'funcionario': self.funcionario.pk})
        self.assertContains(respuesta, 'no tiene ítems para comparar')
        self.assertEqual(respuesta.context['total_pct'], 0)

    def test_resultado_individual_convive_con_el_tope_del_cargo(self):
        """S6 y S8: el cargo conserva su resultado y el ajuste propio se acota a 0–120."""
        from organizacion.felicitaciones_reclamos import crear

        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=10)
        crear_asignacion(self.funcionario, self.item, objetivo=10)
        for _ in range(10):
            evidencia = self.crear_evidencia()
            evidencia.aprobar(self.delegado)
            confirmar_puntaje(evidencia.actividad, self.delegado)
        perfil = self.abrir(self.funcionario, '/agenda/perfil/')
        self.assertContains(perfil, '<b>100%</b>')
        self.assertContains(perfil, '<dt>Base propia del funcionario</dt><dd>100%</dd>', html=True)
        self.assertContains(
            perfil, '<dt>Resultado individual (límite 0–120)</dt><dd><b>100%</b></dd>', html=True)
        crear(self.delegado, {
            'tipo': 'felicitacion', 'fecha': date(2026, 10, 20), 'asunto': 'Felicitación',
            'descripcion': 'Detalle', 'procedencia': 'Vecino',
            'funcionario': str(self.funcionario.pk),
        }, imagen_png('respaldo.png'))
        perfil = self.abrir(self.funcionario, '/agenda/perfil/')
        # El resultado del cargo sigue en 100 %; solo cambia el ajuste individual.
        self.assertContains(perfil, '<b>100%</b>')
        self.assertContains(
            perfil, '<dt>Resultado individual (límite 0–120)</dt><dd><b>110%</b></dd>', html=True)
        metas = self.abrir(self.delegado, reverse('indicadores:metas'),
                            {'cargo': self.cargo.pk, 'funcionario': self.funcionario.pk})
        self.assertContains(metas, '10 / 10 · <strong>100%</strong>')
