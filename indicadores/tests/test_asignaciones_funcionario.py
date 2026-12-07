"""API de escritura transaccional de asignaciones: conjunto completo por funcionario y
período abierto, con alcance y bloqueos revalidados (S1-S3, S6).

Un traslado de cargo o delegación no obliga a reenviar ni a borrar las filas históricas:
la escritura se acota al alcance vigente y conserva los valores e identificadores
anteriores.
"""
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError

from indicadores.asignaciones import (asignaciones_de, copiar_asignaciones_iniciales,
                                      guardar_asignaciones)
from indicadores.models import AsignacionMetaFuncionario
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones


class EscrituraAcotadaTests(BaseAsignaciones):
    def test_delegado_guarda_el_conjunto_completo_y_conserva_los_identificadores(self):
        guardadas = self.guardar(self.funcionario, {self.item.pk: (60, 10),
                                                    self.segundo_item.pk: (40, 5)})
        identificadores = [a.pk for a in guardadas]
        self.assertEqual([(a.item_id, a.peso, a.objetivo) for a in guardadas],
                         [(self.item.pk, 60, 10), (self.segundo_item.pk, 40, 5)])
        self.assertTrue(all(a.actualizado_por_id == self.delegado.pk for a in guardadas))

        # Redistribuir 60/40 a 70/30 es una sola transacción y no cambia los pk.
        guardadas = self.guardar(self.funcionario, {self.item.pk: (70, 12),
                                                    self.segundo_item.pk: (30, 5)})
        self.assertEqual([a.pk for a in guardadas], identificadores)
        filas = {a.item_id: (a.peso, a.objetivo) for a in asignaciones_de(self.funcionario, self.periodo)}
        self.assertEqual(filas, {self.item.pk: (70, 12), self.segundo_item.pk: (30, 5)})
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 2)

    def test_administrador_guarda_solo_en_la_delegacion_elegida(self):
        self.guardar(self.funcionario_ajeno, {self.item_otra_delegacion.pk: (100, 8)},
                     actor=self.administrador, delegacion=self.otra_delegacion)
        self.assertTrue(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario_ajeno, periodo=self.periodo).exists())

        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario_ajeno, {self.item_otra_delegacion.pk: (100, 8)},
                         actor=self.administrador, delegacion=self.delegacion)
        self.assertEqual(error.exception.messages, ["El funcionario debe estar activo y pertenecer a su delegación."])
        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario, {self.item.pk: (100, 8)}, actor=self.administrador)
        self.assertEqual(error.exception.messages, ["Elija una delegación activa."])

    def test_funcionario_y_coordinador_no_pueden_guardar(self):
        for actor in (self.funcionario, self.coordinador):
            with self.subTest(rol=actor.rol):
                with self.assertRaises(PermissionDenied):
                    self.guardar(self.funcionario, {self.item.pk: (100, 10)}, actor=actor)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_periodo_cerrado_se_rechaza(self):
        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario, {self.item.pk: (100, 10)},
                         periodo=self.periodo_cerrado)
        self.assertEqual(error.exception.messages,
                         ["El período está cerrado: no se pueden cambiar asignaciones."])
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_pesos_de_items_inactivos_quedan_fijos(self):
        AsignacionMetaFuncionario.objects.create(
            funcionario=self.funcionario, item=self.item_inactivo, periodo=self.periodo,
            objetivo=3, peso=10)
        guardadas = self.guardar(self.funcionario, {self.item.pk: (60, 10),
                                                    self.segundo_item.pk: (30, 5)})
        self.assertEqual(len(guardadas), 2)
        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario, {self.item.pk: (70, 10),
                                            self.segundo_item.pk: (30, 5)})
        self.assertEqual(error.exception.messages,
                         ["Los ponderadores deben sumar exactamente 100 % (ahora suman 110 %)."])

    def test_cargo_inactivo_no_recibe_ni_edita_asignaciones(self):
        self.cargo.activo = False
        self.cargo.save(update_fields=["activo"])

        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario, {self.item.pk: (100, 10)})
        self.assertEqual(error.exception.messages,
                         ["El cargo debe estar activo para asignar metas individuales."])
        self.assertEqual(copiar_asignaciones_iniciales(self.delegado), [])
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_rechazos_no_dejan_filas_ni_cambian_valores(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        self.crear_evidencia()
        antes = self.instantanea()
        casos = {
            "ítem de otra delegación": (self.funcionario, {self.item_otra_delegacion.pk: (100, 1)}),
            "ítem de otro cargo": (self.funcionario, {self.item_otro_cargo.pk: (100, 1)}),
            "ítem inactivo": (self.funcionario, {self.item_inactivo.pk: (100, 1)}),
            "clave desconocida": (self.funcionario, {999999: (100, 1)}),
            "clave no entera": (self.funcionario, {"item": (100, 1)}),
            "suma distinta de 100": (self.funcionario, {self.item.pk: (60, 10),
                                                        self.segundo_item.pk: (30, 5)}),
            "ponderación fuera de rango": (self.funcionario, {self.item.pk: (101, 10),
                                                              self.segundo_item.pk: (1, 5)}),
            "cantidad no positiva": (self.funcionario, {self.item.pk: (60, 0),
                                                        self.segundo_item.pk: (40, 5)}),
            "dejar vacío un ítem asignado": (self.funcionario, {self.segundo_item.pk: (100, 5)}),
            "funcionario de otra delegación": (self.funcionario_ajeno, {self.item.pk: (100, 1)}),
            "funcionario inactivo": (self.funcionario_inactivo, {self.item.pk: (100, 1)}),
            "funcionario inexistente": (999999, {self.item.pk: (100, 1)}),
        }
        for nombre, (funcionario, valores) in casos.items():
            with self.subTest(caso=nombre):
                with self.assertRaises(ValidationError):
                    self.guardar(funcionario, valores)
                self.assertEqual(self.instantanea(), antes)

    def test_permiso_revocado_despues_de_la_lectura_se_rechaza(self):
        grupo = Group.objects.get(name="Perfil: Delegado")
        permiso = grupo.permissions.get(codename="perfil_indicadores")
        grupo.permissions.remove(permiso)
        try:
            with self.assertRaises(PermissionDenied):
                self.guardar(self.funcionario, {self.item.pk: (100, 10)})
        finally:
            grupo.permissions.add(permiso)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 0)

    def test_traslado_de_cargo_guarda_el_nuevo_conjunto_sin_claves_anteriores(self):
        historica = self.guardar(self.funcionario, {self.item.pk: (100, 10)})[0]
        self.trasladar(self.funcionario, cargo=self.otro_cargo)

        guardadas = self.guardar(self.funcionario, {self.item_otro_cargo.pk: (100, 7)})
        self.assertEqual([(a.item_id, a.peso, a.objetivo) for a in guardadas],
                         [(self.item_otro_cargo.pk, 100, 7)])
        historica.refresh_from_db()
        self.assertEqual((historica.item_id, historica.objetivo, historica.peso),
                         (self.item.pk, 10, 100))
        self.assertEqual(sorted(asignaciones_de(self.funcionario, self.periodo)
                                .values_list("item_id", "peso")),
                         [(self.item_otro_cargo.pk, 100)])

    def test_traslado_de_delegacion_guarda_con_el_delegado_del_destino(self):
        historica = self.guardar(self.funcionario, {self.item.pk: (100, 10)})[0]
        self.trasladar(self.funcionario, delegacion=self.otra_delegacion)

        with self.assertRaises(ValidationError) as error:
            self.guardar(self.funcionario, {self.item_otra_delegacion.pk: (100, 6)})
        self.assertEqual(error.exception.messages,
                         ["El funcionario debe estar activo y pertenecer a su delegación."])
        guardadas = guardar_asignaciones(self.delegado_ajeno, self.funcionario, self.periodo,
                                         {self.item_otra_delegacion.pk: (100, 6)})
        self.assertEqual([(a.item_id, a.peso, a.objetivo) for a in guardadas],
                         [(self.item_otra_delegacion.pk, 100, 6)])
        historica.refresh_from_db()
        self.assertEqual((historica.item_id, historica.objetivo, historica.peso),
                         (self.item.pk, 10, 100))
