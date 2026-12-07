"""API de lectura de asignaciones: alcance por rol y por cargo/delegación vigentes (S1-S3).

La lectura agrupada devuelve solo las filas del funcionario que corresponden a su cargo y
delegación actuales: un traslado conserva el historial, pero no expone ni mezcla el
alcance anterior.
"""
from django.core.exceptions import PermissionDenied

from cuentas.models import Usuario
from indicadores.asignaciones import (asignaciones_de, guardar_asignaciones,
                                      leer_asignaciones, mapa_asignaciones)
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones


class LecturaAcotadaTests(BaseAsignaciones):
    def test_lectura_agrupada_por_funcionario_y_periodo(self):
        guardar_asignaciones(self.delegado, self.funcionario, self.periodo,
                             {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        guardar_asignaciones(self.delegado, self.funcionario_2, self.periodo,
                             {self.item.pk: (100, 4)})

        filas = list(leer_asignaciones(self.delegado, self.funcionario, self.periodo))
        self.assertEqual([(a.item_id, a.objetivo, a.peso) for a in filas],
                         [(self.segundo_item.pk, 5, 40), (self.item.pk, 10, 60)])
        self.assertEqual(mapa_asignaciones(self.funcionario, self.periodo)[self.item.pk].peso, 60)
        self.assertEqual(list(leer_asignaciones(self.administrador, self.funcionario_2,
                                                self.periodo)), list(asignaciones_de(
            self.funcionario_2, self.periodo)))
        self.assertEqual(len(list(leer_asignaciones(self.administrador, self.funcionario_2,
                                                    self.periodo))), 1)

    def test_lectura_fuera_de_alcance_se_rechaza(self):
        for actor in (self.funcionario_2, self.delegado_ajeno, self.coordinador):
            with self.subTest(rol=actor.rol):
                with self.assertRaises(PermissionDenied):
                    leer_asignaciones(actor, self.funcionario, self.periodo)
        # El propio funcionario sí puede leer su informe individual.
        self.assertEqual(list(leer_asignaciones(self.funcionario, self.funcionario,
                                                self.periodo)), [])
        # El Administrador conserva su alcance elegido y no mezcla delegaciones.
        with self.assertRaises(PermissionDenied):
            leer_asignaciones(self.administrador, self.funcionario, self.periodo,
                              delegacion=self.otra_delegacion)

    def test_traslado_de_cargo_no_expone_las_filas_del_alcance_anterior(self):
        guardar_asignaciones(self.delegado, self.funcionario, self.periodo,
                             {self.item.pk: (100, 10)})
        self.trasladar(self.funcionario, cargo=self.otro_cargo)

        for actor in (self.funcionario, self.delegado, self.administrador):
            with self.subTest(rol=actor.rol):
                self.assertEqual(list(leer_asignaciones(
                    actor, self.funcionario, self.periodo)), [])
        self.assertEqual(list(mapa_asignaciones(self.funcionario, self.periodo)), [])

    def test_traslado_de_delegacion_invalida_al_actor_anterior(self):
        guardar_asignaciones(self.delegado, self.funcionario, self.periodo,
                             {self.item.pk: (100, 10)})
        self.trasladar(self.funcionario, delegacion=self.otra_delegacion)

        with self.assertRaises(PermissionDenied):
            leer_asignaciones(self.delegado, self.funcionario, self.periodo)
        # El Delegado del destino sí puede leer, pero no ve el alcance anterior.
        self.assertEqual(list(leer_asignaciones(self.delegado_ajeno, self.funcionario,
                                                self.periodo)), [])

    def test_una_lectura_anterior_del_funcionario_no_amplía_el_alcance(self):
        guardar_asignaciones(self.delegado, self.funcionario, self.periodo,
                             {self.item.pk: (100, 10)})
        anterior = Usuario.objects.get(pk=self.funcionario.pk)
        self.trasladar(self.funcionario, cargo=self.otro_cargo)
        self.assertEqual(anterior.cargo_id, self.cargo.pk)  # lectura previa al traslado

        self.assertEqual(list(asignaciones_de(anterior, self.periodo)), [])
        self.assertEqual(list(leer_asignaciones(anterior, anterior, self.periodo)), [])

    def test_lectura_diferida_no_expone_el_alcance_nuevo_tras_un_traslado(self):
        guardar_asignaciones(self.delegado, self.funcionario, self.periodo,
                             {self.item.pk: (100, 10)})
        consultas = {
            "delegado anterior": leer_asignaciones(self.delegado, self.funcionario,
                                                    self.periodo),
            "administrador de la delegación anterior": leer_asignaciones(
                self.administrador, self.funcionario, self.periodo, delegacion=self.delegacion),
            "funcionario propio": leer_asignaciones(self.funcionario, self.funcionario,
                                                     self.periodo),
            "administrador global": leer_asignaciones(self.administrador, self.funcionario,
                                                      self.periodo),
        }

        self.trasladar(self.funcionario, delegacion=self.otra_delegacion)
        guardar_asignaciones(self.delegado_ajeno, self.funcionario, self.periodo,
                             {self.item_otra_delegacion.pk: (100, 6)})

        # El alcance autorizado queda exigido en la consulta: una lectura diferida no
        # devuelve el ítem ni la ponderación del alcance nuevo a quien no lo gestiona.
        for nombre in ("delegado anterior", "administrador de la delegación anterior"):
            with self.subTest(alcance=nombre):
                self.assertEqual(list(consultas[nombre]), [])
        # Controles válidos: la consulta diferida sigue el alcance vigente del destinatario.
        for nombre in ("funcionario propio", "administrador global"):
            with self.subTest(alcance=nombre):
                self.assertEqual([(a.item_id, a.peso) for a in consultas[nombre]],
                                 [(self.item_otra_delegacion.pk, 100)])
