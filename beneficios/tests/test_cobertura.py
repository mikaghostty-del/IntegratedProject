"""Cobertura Festividad×Delegación y habilitación por cargo o persona (S1-S2).

Pruebas del esquema aditivo de T1 del flujo objetivo (BEN-01 a BEN-03): todavía
no hay pantallas ni permisos, así que la interfaz pública es el guardado de cada
modelo, que exige unicidad y coherencia de alcance en la base. Nada de esto
reclasifica registros históricos ni activa el flujo nuevo.
"""

from django.core.exceptions import ValidationError

from beneficios.models import (CoberturaDelegacion, HabilitacionCargo,
                               HabilitacionFuncionario)
from beneficios.tests.base import BaseBeneficios, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo


class CoberturaDelegacionTests(BaseBeneficios):
    def test_vincula_la_festividad_con_una_delegacion(self):
        cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.assertEqual(cobertura.festividad, self.festividad)
        self.assertEqual(cobertura.delegacion, self.delegacion)
        self.assertEqual(str(cobertura), 'Navidad 2026 / Delegación A (demo)')

    def test_una_festividad_cubre_varias_delegaciones(self):
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.otra_delegacion)
        self.assertEqual(
            CoberturaDelegacion.objects.filter(festividad=self.festividad).count(), 2)

    def test_rechaza_cobertura_repetida_sin_crear_registro(self):
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        with self.assertRaises(ValidationError):
            CoberturaDelegacion.objects.create(
                festividad=self.festividad, delegacion=self.delegacion)
        self.assertEqual(CoberturaDelegacion.objects.count(), 1)

    def test_permite_la_misma_delegacion_en_otra_festividad(self):
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        CoberturaDelegacion.objects.create(
            festividad=self.otra_festividad, delegacion=self.delegacion)
        self.assertEqual(CoberturaDelegacion.objects.count(), 2)

    def test_rechaza_delegacion_inactiva_al_crear(self):
        with self.assertRaises(ValidationError) as capturado:
            CoberturaDelegacion.objects.create(
                festividad=self.festividad, delegacion=self.delegacion_inactiva)
        self.assertEqual(
            capturado.exception.message_dict['delegacion'],
            ['No se puede cubrir una delegación inactiva.'])
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_conserva_la_cobertura_si_la_delegacion_se_desactiva_despues(self):
        cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.delegacion.desactivar()
        cobertura.save()
        self.assertEqual(CoberturaDelegacion.objects.count(), 1)


class HabilitacionCargoTests(BaseBeneficios):
    def setUp(self):
        super().setUp()
        self.cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)

    def test_habilita_un_cargo_de_la_cobertura(self):
        habilitacion = HabilitacionCargo.objects.create(
            cobertura=self.cobertura, cargo=self.cargo)
        self.assertEqual(habilitacion.cargo, self.cargo)
        self.assertIn(habilitacion, self.cobertura.habilitaciones_cargo.all())

    def test_rechaza_cargo_repetido_en_la_misma_cobertura(self):
        HabilitacionCargo.objects.create(cobertura=self.cobertura, cargo=self.cargo)
        with self.assertRaises(ValidationError):
            HabilitacionCargo.objects.create(
                cobertura=self.cobertura, cargo=self.cargo)
        self.assertEqual(HabilitacionCargo.objects.count(), 1)

    def test_permite_el_mismo_cargo_en_otra_cobertura(self):
        otra = CoberturaDelegacion.objects.create(
            festividad=self.otra_festividad, delegacion=self.delegacion)
        HabilitacionCargo.objects.create(cobertura=self.cobertura, cargo=self.cargo)
        HabilitacionCargo.objects.create(cobertura=otra, cargo=self.cargo)
        self.assertEqual(HabilitacionCargo.objects.count(), 2)

    def test_rechaza_cargo_inactivo_al_crear(self):
        cargo = Cargo.objects.create(nombre='Cargo histórico')
        cargo.desactivar()
        with self.assertRaises(ValidationError) as capturado:
            HabilitacionCargo.objects.create(cobertura=self.cobertura, cargo=cargo)
        self.assertEqual(capturado.exception.message_dict['cargo'],
                         ['El cargo está inactivo.'])
        self.assertEqual(HabilitacionCargo.objects.count(), 0)

    def test_conserva_la_habilitacion_si_el_cargo_se_desactiva_despues(self):
        habilitacion = HabilitacionCargo.objects.create(
            cobertura=self.cobertura, cargo=self.cargo)
        self.cargo.desactivar()
        habilitacion.save()
        self.assertEqual(HabilitacionCargo.objects.count(), 1)


class HabilitacionFuncionarioTests(BaseBeneficios):
    def setUp(self):
        super().setUp()
        self.cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)

    def test_habilita_un_funcionario_de_la_delegacion(self):
        habilitacion = HabilitacionFuncionario.objects.create(
            cobertura=self.cobertura, funcionario=self.funcionario)
        self.assertEqual(habilitacion.funcionario, self.funcionario)
        self.assertIn(habilitacion, self.cobertura.habilitaciones_funcionario.all())

    def test_rechaza_funcionario_de_otra_delegacion(self):
        ajeno = crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion,
            self.cargo)
        with self.assertRaises(ValidationError) as capturado:
            HabilitacionFuncionario.objects.create(
                cobertura=self.cobertura, funcionario=ajeno)
        self.assertEqual(
            capturado.exception.message_dict['funcionario'],
            ['El Funcionario debe pertenecer a la delegación de la cobertura.'])
        self.assertEqual(HabilitacionFuncionario.objects.count(), 0)

    def test_rechaza_una_cuenta_que_no_es_funcionario(self):
        with self.assertRaises(ValidationError) as capturado:
            HabilitacionFuncionario.objects.create(
                cobertura=self.cobertura, funcionario=self.delegado)
        self.assertEqual(capturado.exception.message_dict['funcionario'],
                         ['Debe habilitarse a un Funcionario activo.'])
        self.assertEqual(HabilitacionFuncionario.objects.count(), 0)

    def test_rechaza_un_funcionario_inactivo(self):
        inactivo = crear_usuario(
            'funcionario.inactivo@example.com', Rol.FUNCIONARIO, self.delegacion,
            self.cargo)
        inactivo.is_active = False
        inactivo.save(update_fields=['is_active'])
        with self.assertRaises(ValidationError) as capturado:
            HabilitacionFuncionario.objects.create(
                cobertura=self.cobertura, funcionario=inactivo)
        self.assertEqual(capturado.exception.message_dict['funcionario'],
                         ['Debe habilitarse a un Funcionario activo.'])
        self.assertEqual(HabilitacionFuncionario.objects.count(), 0)

    def test_rechaza_funcionario_repetido_en_la_misma_cobertura(self):
        HabilitacionFuncionario.objects.create(
            cobertura=self.cobertura, funcionario=self.funcionario)
        with self.assertRaises(ValidationError):
            HabilitacionFuncionario.objects.create(
                cobertura=self.cobertura, funcionario=self.funcionario)
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)

    def test_cargo_y_persona_son_habilitaciones_independientes(self):
        HabilitacionCargo.objects.create(cobertura=self.cobertura, cargo=self.cargo)
        HabilitacionFuncionario.objects.create(
            cobertura=self.cobertura, funcionario=self.funcionario)
        self.assertEqual(HabilitacionCargo.objects.count(), 1)
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)

    def test_conserva_la_habilitacion_si_la_cuenta_se_desactiva_despues(self):
        habilitacion = HabilitacionFuncionario.objects.create(
            cobertura=self.cobertura, funcionario=self.funcionario)
        self.funcionario.is_active = False
        self.funcionario.save(update_fields=['is_active'])
        habilitacion.save()
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)
