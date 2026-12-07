from datetime import date

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from actividades.tests.base import BaseActividades, crear_asignacion, crear_usuario
from agenda.selectores import filas_propias
from agenda.tests.test_portal import confirmar_puntaje
from cuentas.models import Ausencia
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MetasAusenciasTests(BaseActividades):
    def setUp(self):
        self.par = crear_usuario('par@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)

    def abrir(self, usuario, nombre):
        self.client.force_login(usuario)
        respuesta = self.client.get(reverse(nombre))
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.context

    def registrar(self, funcionario, inicio, dias):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse('cuentas:ausencia_crear'), {
            'funcionario': funcionario.pk, 'motivo': Ausencia.Motivo.VACACIONES,
            'fecha_inicio': inicio, 'dias': dias,
        })
        self.assertRedirects(respuesta, reverse('cuentas:ausencias_list'), fetch_redirect_response=False)

    def test_registro_del_delegado_ajusta_solo_la_meta_propia(self):
        asignaciones = []
        for persona in (self.funcionario, self.par):
            asignaciones.append(crear_asignacion(persona, self.item, objetivo=4))
            for _ in range(3):
                evidencia = self.crear_evidencia(self.crear_actividad(funcionario=persona))
                evidencia.aprobar(self.delegado)
                confirmar_puntaje(evidencia.actividad, self.delegado)

        def comprobar(meta_propia, total_propio, total_equipo):
            for persona, meta, total in ((self.funcionario, meta_propia, total_propio), (self.par, 4, 75)):
                contexto = self.abrir(persona, 'agenda:perfil')
                fila, = contexto['filas']
                self.assertEqual((fila.meta, fila.avance, contexto['total']), (meta, 3, total))
            tablero = self.abrir(self.delegado, 'agenda:dashboard')
            self.assertEqual({e['funcionario'].pk: e['total'] for e in tablero['equipo']},
                             {self.funcionario.pk: total_propio, self.par.pk: 75})
            self.assertEqual(tablero['total'], total_equipo)

        comprobar(4, 75, 75)
        self.registrar(self.par, '2026-09-01', 5)  # Sin intersección.
        comprobar(4, 75, 75)
        self.registrar(self.funcionario, '2026-09-30', 32)  # 22 de 66 días hábiles.
        comprobar(3, 100, 87.5)
        for asignacion in asignaciones:
            asignacion.refresh_from_db()
            self.assertEqual(asignacion.objetivo, 4)

    def test_lote_descuenta_dias_unicos_inclusivos_y_conserva_semantica_de_meta_cero(self):
        for persona in (self.funcionario, self.par):
            crear_asignacion(persona, self.item, objetivo=66)
        evidencia = self.crear_evidencia(self.crear_actividad(funcionario=self.par))
        evidencia.aprobar(self.delegado)
        confirmar_puntaje(evidencia.actividad, self.delegado)
        # Simula registros históricos solapados, hoy rechazados por el formulario.
        for persona, inicio, dias in (
            (self.funcionario, date(2026, 9, 30), 3),
            (self.funcionario, date(2026, 10, 2), 3),
            (self.funcionario, date(2026, 12, 31), 3),
            (self.par, self.periodo.fecha_inicio, 92),
        ):
            Ausencia.objects.create(funcionario=persona, fecha_inicio=inicio, dias=dias,
                                   motivo=Ausencia.Motivo.VACACIONES, registrado_por=self.delegado)

        with CaptureQueriesContext(connection) as consultas:
            filas = filas_propias([self.funcionario, self.par], self.periodo)
        self.assertEqual(sum(Ausencia._meta.db_table in c['sql'] for c in consultas), 1)
        self.assertEqual(filas[self.funcionario.pk][0].meta, 63)
        fila, = filas[self.par.pk]
        self.assertEqual((fila.meta, fila.avance, fila.falta, fila.porcentaje, fila.ponderado),
                         (0, 1, 0, 0, 0))
