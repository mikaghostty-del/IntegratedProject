"""S2, S3: la campana del Delegado informa reclamos por funcionario, sin correo.

El aviso identifica al funcionario y el motivo, se calcula para el trimestre calendario
actual (con el anterior para la recurrencia) y no reemplaza los avisos de plazo.
"""
from datetime import date, timedelta
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from actividades.models import Actividad, Evidencia, Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import FelicitacionReclamo


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class AlertasReclamosCampanaTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.par = crear_usuario('par.alertas@example.com', Rol.FUNCIONARIO,
                                 self.delegacion, self.cargo)

    def reclamo(self, fecha, funcionario=None):
        funcionario = funcionario or self.funcionario
        return FelicitacionReclamo.objects.create(
            tipo='reclamo', fecha=fecha, asunto='Mala atención', descripcion='Detalle',
            procedencia='Vecino', funcionario=funcionario,
            delegacion=funcionario.delegacion, creado_por=self.delegado)

    def campana(self, usuario):
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse('agenda:tubo'))
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.content.decode()
        self.assertIn('<!-- campana inicio -->', html)
        return html.split('<!-- campana inicio -->', 1)[1].split('<!-- campana fin -->', 1)[0]

    def test_concentracion_en_el_trimestre_actual(self):
        for _ in range(2):
            self.reclamo(date(2026, 10, 2))
        html = self.campana(self.delegado)
        self.assertIn('1 alertas activas', html)
        self.assertIn('Reclamos de Prueba Funcionario', html)
        self.assertIn('2 reclamos en Q4 2026', html)
        self.assertIn('2 o más reclamos en el mismo trimestre', html)
        self.assertIn('Informe a RRHH', html)
        self.assertIn(reverse('organizacion:felicitacion_reclamo_list'), html)

    def test_un_reclamo_no_alerta(self):
        self.reclamo(date(2026, 10, 2))
        html = self.campana(self.delegado)
        self.assertIn('0 alertas activas', html)
        self.assertNotIn('Reclamos de', html)

    def test_recurrencia_solo_en_el_segundo_trimestre_consecutivo(self):
        self.reclamo(date(2026, 8, 10))
        self.reclamo(date(2026, 10, 3))
        html = self.campana(self.delegado)
        self.assertIn('1 reclamo en Q4 2026 y 1 en Q3 2026', html)
        self.assertIn('reclamos en dos trimestres consecutivos', html)

    def test_trimestre_actual_vacio_y_trimestres_no_consecutivos_no_alertan(self):
        self.reclamo(date(2026, 5, 5))
        self.reclamo(date(2026, 5, 20))
        self.assertNotIn('Reclamos de', self.campana(self.delegado))
        self.reclamo(date(2026, 10, 2))
        self.reclamo(date(2026, 5, 30))
        self.assertNotIn('Reclamos de', self.campana(self.delegado))

    def test_recurrencia_cruza_el_anio_entre_q4_y_q1(self):
        self.reclamo(date(2026, 11, 5))
        self.reclamo(date(2027, 1, 12))
        with patch('django.utils.timezone.localdate', return_value=date(2027, 2, 10)):
            html = self.campana(self.delegado)
        self.assertIn('1 reclamo en Q1 2027 y 1 en Q4 2026', html)
        self.assertIn('reclamos en dos trimestres consecutivos', html)

    def test_solo_la_delegacion_activa_del_delegado(self):
        ajeno = crear_usuario('ajeno.alertas@example.com', Rol.FUNCIONARIO,
                              self.otra_delegacion, self.cargo)
        for _ in range(2):
            self.reclamo(date(2026, 10, 3), ajeno)
        self.assertNotIn('Reclamos de', self.campana(self.delegado))
        self.assertIn('Reclamos de Prueba Funcionario', self.campana(self.delegado_ajeno))

    def test_funcionario_y_roles_globales_no_reciben_la_alerta_de_reclamos(self):
        for _ in range(2):
            self.reclamo(date(2026, 10, 3))
        for actor in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=actor.rol):
                html = self.campana(actor)
                self.assertNotIn('Reclamos de', html)
                self.assertNotIn('2 o más reclamos en el mismo trimestre', html)

    def test_la_alerta_no_reemplaza_los_avisos_de_plazo(self):
        Solicitud.objects.create(
            funcionario=self.funcionario, creador=self.funcionario, item=self.item,
            descripcion='Solicitud del equipo', contacto='Contacto reservado',
            fecha_limite=HOY - timedelta(days=1))
        for _ in range(2):
            self.reclamo(date(2026, 10, 3))
        html = self.campana(self.delegado)
        self.assertIn('Está vencida hace 1 día', html)
        self.assertIn('2 reclamos en Q4 2026', html)
        # Un aviso de plazo y un aviso de reclamos: no se reemplaza ninguno.
        self.assertIn('2 alertas activas', html)

    def test_el_nombre_del_funcionario_se_escapa_en_la_alerta(self):
        self.funcionario.first_name = '<script>alert(1)</script>'
        self.funcionario.save(update_fields=['first_name'])
        for _ in range(2):
            self.reclamo(date(2026, 10, 3))
        html = self.campana(self.delegado)
        self.assertNotIn('<script>alert(1)</script>', html)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)

    def test_la_lectura_no_escribe_ni_envia_correo(self):
        from django.core import mail
        for _ in range(2):
            self.reclamo(date(2026, 10, 3))
        antes = [list(modelo.objects.order_by('pk').values()) for modelo in
                 (FelicitacionReclamo, Actividad, Evidencia)]
        self.campana(self.delegado)
        self.assertEqual(antes, [list(modelo.objects.order_by('pk').values()) for modelo in
                                 (FelicitacionReclamo, Actividad, Evidencia)])
        self.assertEqual(len(mail.outbox), 0)
