"""Alta del beneficio con cobertura y habilitación por el Delegado (S1-S2).

Pruebas del servicio interno :mod:`beneficios.coberturas` (BEN-01 a BEN-03): el
alta crea la festividad y su cobertura en una sola escritura, acotada al alcance
explícito del actor, y el Delegado habilita cargos y Funcionarios de su cobertura
en una sola escritura. Esta rebanada no tiene pantallas ni rutas: su interfaz
pública son esas dos funciones, la consulta de la unión habilitada y las filas
que dejan.

Todo corre contra la base de pruebas SQLite en memoria que ya declara el
proyecto; no se abre ninguna base local ni real.
"""

import json
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404

from beneficios.coberturas import (ALCANCE_NO_EXISTE, COBERTURA_AJENA,
                                    COBERTURA_NO_EXISTE,
                                    DELEGADO_SOLO_SU_DELEGACION,
                                    SIN_ALCANCE, SIN_DELEGACIONES_ACTIVAS,
                                    SIN_HABILITACIONES, SIN_PERMISO_ALTA,
                                    SOLO_DELEGADO_HABILITA, TODAS,
                                    agregar_habilitaciones, crear_festividad,
                                    funcionarios_habilitados)
from beneficios.models import (CoberturaDelegacion, Festividad, HabilitacionCargo,
                               HabilitacionFuncionario)
from beneficios.tests.base import BaseBeneficios, crear_usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion, RegistroAuditoria

#: Mismo mensaje que ``CoberturaDelegacion.clean()``: el servicio no lo reescribe.
DELEGACION_INACTIVA = 'No se puede cubrir una delegación inactiva.'
FUNCIONARIO_AJENO = 'El Funcionario debe pertenecer a la delegación de la cobertura.'
FUNCIONARIO_INACTIVO = 'Debe habilitarse a un Funcionario activo.'
CARGO_INACTIVO = 'El cargo está inactivo.'


class AltaConCoberturaTests(BaseBeneficios):
    """Una sola escritura para la festividad y las delegaciones que cubre (S1)."""

    def datos_alta(self, **cambios):
        datos = dict(
            nombre='Día del Niño', anio=2026,
            fecha_evento=date(2026, 8, 16),
            apertura_inscripcion=date(2026, 7, 1),
            cierre_inscripcion=date(2026, 8, 10),
            cupo=50, activa=True)
        datos.update(cambios)
        return datos

    def crear(self, actor, alcance, **cambios):
        return crear_festividad(actor=actor, alcance=alcance,
                                **self.datos_alta(**cambios))

    def coberturas_de(self, festividad):
        return list(festividad.coberturas.values_list('delegacion_id', flat=True))

    def test_administrador_crea_para_una_delegacion_y_audita(self):
        festividad = self.crear(self.administrador, self.delegacion)
        self.assertEqual(festividad.nombre, 'Día del Niño')
        self.assertEqual(self.coberturas_de(festividad), [self.delegacion.pk])
        auditorias = RegistroAuditoria.objects.filter(modelo='coberturadelegacion')
        self.assertEqual(auditorias.count(), 1)
        registro = auditorias.get()
        self.assertEqual(registro.actor, self.administrador)
        self.assertEqual(registro.accion, RegistroAuditoria.Accion.CREACION)
        self.assertEqual(registro.detalle['festividad'], festividad.pk)
        self.assertEqual(registro.detalle['delegacion'], self.delegacion.pk)
        self.assertTrue(RegistroAuditoria.objects.filter(
            modelo='festividad', objeto_id=festividad.pk).exists())

    def test_las_auditorias_no_guardan_datos_privados(self):
        self.crear(self.coordinador, TODAS)
        detalle = json.dumps(list(RegistroAuditoria.objects.values_list(
            'detalle', flat=True)))
        self.assertNotIn('@', detalle)
        self.assertNotIn(self.funcionario.first_name, detalle)

    def test_coordinador_crea_para_todas_las_delegaciones_activas(self):
        festividad = self.crear(self.coordinador, TODAS)
        self.assertEqual(sorted(self.coberturas_de(festividad)),
                         sorted([self.delegacion.pk, self.otra_delegacion.pk]))

    def test_todas_no_cubre_delegaciones_futuras(self):
        festividad = self.crear(self.administrador, TODAS)
        nueva = Delegacion.objects.create(nombre='Delegación D (demo)')
        self.assertNotIn(nueva.pk, self.coberturas_de(festividad))
        self.assertEqual(festividad.coberturas.count(), 2)

    def test_delegado_crea_solo_para_su_delegacion(self):
        festividad = self.crear(self.delegado, self.delegacion)
        self.assertEqual(self.coberturas_de(festividad), [self.delegacion.pk])

    def test_delegado_no_crea_para_otra_delegacion(self):
        with self.assertRaises(PermissionDenied) as capturado:
            self.crear(self.delegado, self.otra_delegacion)
        self.assertEqual(capturado.exception.args[0],
                         DELEGADO_SOLO_SU_DELEGACION)
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_delegado_no_crea_para_todas(self):
        with self.assertRaises(PermissionDenied) as capturado:
            self.crear(self.delegado, TODAS)
        self.assertEqual(capturado.exception.args[0],
                         DELEGADO_SOLO_SU_DELEGACION)
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_funcionario_no_crea(self):
        with self.assertRaises(PermissionDenied) as capturado:
            self.crear(self.funcionario, self.delegacion)
        self.assertEqual(capturado.exception.args[0], SIN_PERMISO_ALTA)
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_cuenta_inactiva_no_crea(self):
        self.delegado.is_active = False
        self.delegado.save(update_fields=['is_active'])
        with self.assertRaises(PermissionDenied):
            self.crear(self.delegado, self.delegacion)
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_alcance_es_explicito(self):
        with self.assertRaises(ValidationError) as capturado:
            self.crear(self.administrador, None)
        self.assertEqual(capturado.exception.messages, [SIN_ALCANCE])
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_delegacion_inexistente_no_escribe(self):
        with self.assertRaises(ValidationError) as capturado:
            self.crear(self.administrador, 999999)
        self.assertEqual(capturado.exception.messages, [ALCANCE_NO_EXISTE])
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_festividad_invalida_no_deja_cobertura(self):
        with self.assertRaises(ValidationError):
            self.crear(self.administrador, self.delegacion,
                       cierre_inscripcion=date(2026, 6, 30))
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_cobertura_invalida_no_deja_festividad(self):
        with self.assertRaises(ValidationError) as capturado:
            self.crear(self.administrador, self.delegacion_inactiva)
        self.assertEqual(capturado.exception.message_dict['delegacion'],
                         [DELEGACION_INACTIVA])
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_todas_sin_delegaciones_activas_no_crea(self):
        self.delegacion.desactivar()
        self.otra_delegacion.desactivar()
        with self.assertRaises(ValidationError) as capturado:
            self.crear(self.administrador, TODAS)
        self.assertEqual(capturado.exception.messages,
                         [SIN_DELEGACIONES_ACTIVAS])
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_delegado_con_delegacion_inactiva_no_crea(self):
        self.delegacion.desactivar()
        with self.assertRaises(ValidationError) as capturado:
            self.crear(self.delegado, self.delegacion)
        self.assertEqual(capturado.exception.message_dict['delegacion'],
                         [DELEGACION_INACTIVA])
        self.assertFalse(Festividad.objects.filter(
            nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_un_nombre_repetido_no_deja_cobertura(self):
        with self.assertRaises(ValidationError):
            self.crear(self.administrador, self.delegacion,
                       nombre='Navidad', anio=2026)
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)
        self.assertEqual(Festividad.objects.count(), 2)

    def test_el_alta_sin_cobertura_sigue_siendo_posible(self):
        """El flujo histórico no queda obligado a pasar por el servicio."""
        festividad = Festividad.objects.create(**self.datos_alta())
        self.assertEqual(festividad.coberturas.count(), 0)


class HabilitacionPorCargoYPersonaTests(BaseBeneficios):
    """El Delegado habilita su cobertura; la autorización es la unión (S2)."""

    def setUp(self):
        super().setUp()
        festividad = crear_festividad(
            actor=self.administrador, alcance=self.delegacion,
            nombre='Día del Niño', anio=2026, fecha_evento=date(2026, 8, 16),
            apertura_inscripcion=date(2026, 7, 1),
            cierre_inscripcion=date(2026, 8, 10))
        self.cobertura = festividad.coberturas.get(delegacion=self.delegacion)

    def habilitar(self, actor=None, **cambios):
        datos = dict(cargos=(), funcionarios=())
        datos.update(cambios)
        return agregar_habilitaciones(self.cobertura,
                                      actor=actor or self.delegado, **datos)

    def sin_habilitaciones(self):
        return (HabilitacionCargo.objects.count()
                + HabilitacionFuncionario.objects.count())

    def test_el_delegado_habilita_un_cargo_y_audita(self):
        creadas = self.habilitar(cargos=[self.cargo])
        self.assertEqual(len(creadas), 1)
        self.assertEqual(HabilitacionCargo.objects.count(), 1)
        registro = RegistroAuditoria.objects.get(modelo='habilitacioncargo')
        self.assertEqual(registro.actor, self.delegado)
        self.assertEqual(registro.detalle['cobertura'], self.cobertura.pk)
        self.assertEqual(registro.detalle['cargo'], self.cargo.pk)

    def test_el_delegado_habilita_una_persona(self):
        self.habilitar(funcionarios=[self.funcionario])
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)
        self.assertTrue(RegistroAuditoria.objects.filter(
            modelo='habilitacionfuncionario').exists())

    def test_cargo_y_persona_en_la_misma_escritura(self):
        creadas = self.habilitar(cargos=[self.cargo],
                                 funcionarios=[self.funcionario])
        self.assertEqual(len(creadas), 2)
        self.assertEqual(HabilitacionCargo.objects.count(), 1)
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)

    def test_la_union_por_cargo_y_por_persona_no_duplica(self):
        self.habilitar(cargos=[self.cargo], funcionarios=[self.funcionario])
        self.assertEqual(HabilitacionCargo.objects.count(), 1)
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)
        self.assertEqual(
            list(funcionarios_habilitados(self.cobertura).values_list(
                'pk', flat=True)),
            [self.funcionario.pk])

    def test_la_union_suma_cargo_y_persona_de_la_delegacion(self):
        cargo_individual = Cargo.objects.create(nombre='Cargo individual (demo)')
        por_cargo = crear_usuario(
            'funcionario.cargo@example.com', Rol.FUNCIONARIO, self.delegacion,
            self.cargo)
        por_persona = crear_usuario(
            'funcionario.persona@example.com', Rol.FUNCIONARIO, self.delegacion,
            cargo_individual)
        ajeno = crear_usuario(
            'funcionario.ajeno@example.com', Rol.FUNCIONARIO,
            self.otra_delegacion, self.cargo)
        inactivo = crear_usuario(
            'funcionario.inactivo@example.com', Rol.FUNCIONARIO,
            self.delegacion, self.cargo)
        inactivo.is_active = False
        inactivo.save(update_fields=['is_active'])
        self.habilitar(cargos=[self.cargo], funcionarios=[por_persona])
        self.assertEqual(
            set(funcionarios_habilitados(self.cobertura).values_list(
                'pk', flat=True)),
            {self.funcionario.pk, por_cargo.pk, por_persona.pk})
        self.assertNotIn(ajeno.pk, funcionarios_habilitados(
            self.cobertura).values_list('pk', flat=True))
        self.assertNotIn(inactivo.pk, funcionarios_habilitados(
            self.cobertura).values_list('pk', flat=True))

    def test_una_delegacion_inactiva_no_admite_habilitaciones_nuevas(self):
        self.delegacion.desactivar()
        with self.assertRaises(PermissionDenied):
            self.habilitar(cargos=[self.cargo])
        self.assertFalse(HabilitacionCargo.objects.filter(cobertura=self.cobertura).exists())

    def test_una_delegacion_inactiva_conserva_las_habilitaciones_sin_aplicarlas(self):
        self.habilitar(cargos=[self.cargo], funcionarios=[self.funcionario])
        self.delegacion.desactivar()
        self.assertFalse(funcionarios_habilitados(self.cobertura).exists())
        self.assertTrue(HabilitacionCargo.objects.filter(cobertura=self.cobertura).exists())
        self.assertTrue(HabilitacionFuncionario.objects.filter(cobertura=self.cobertura).exists())

    def test_el_delegado_de_otra_delegacion_no_habilita(self):
        with self.assertRaises(PermissionDenied) as capturado:
            self.habilitar(actor=self.delegado_b, cargos=[self.cargo])
        self.assertEqual(capturado.exception.args[0], COBERTURA_AJENA)
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_administracion_y_coordinacion_no_habilita(self):
        for actor in (self.administrador, self.coordinador):
            with self.subTest(actor=actor.rol):
                with self.assertRaises(PermissionDenied) as capturado:
                    self.habilitar(actor=actor, cargos=[self.cargo])
                self.assertEqual(capturado.exception.args[0],
                                 SOLO_DELEGADO_HABILITA)
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_el_funcionario_no_habilita(self):
        with self.assertRaises(PermissionDenied) as capturado:
            self.habilitar(actor=self.funcionario, cargos=[self.cargo])
        self.assertEqual(capturado.exception.args[0], SOLO_DELEGADO_HABILITA)
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_un_delegado_inactivo_no_habilita(self):
        self.delegado.is_active = False
        self.delegado.save(update_fields=['is_active'])
        with self.assertRaises(PermissionDenied):
            self.habilitar(cargos=[self.cargo])
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_un_funcionario_de_otra_delegacion_no_deja_escritura_parcial(self):
        ajeno = crear_usuario(
            'funcionario.ajeno@example.com', Rol.FUNCIONARIO,
            self.otra_delegacion, self.cargo)
        with self.assertRaises(ValidationError) as capturado:
            self.habilitar(cargos=[self.cargo], funcionarios=[ajeno])
        self.assertEqual(capturado.exception.message_dict['funcionario'],
                         [FUNCIONARIO_AJENO])
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_un_cargo_inactivo_no_deja_escritura_parcial(self):
        inactivo = Cargo.objects.create(nombre='Cargo retirado (demo)')
        inactivo.desactivar()
        with self.assertRaises(ValidationError) as capturado:
            self.habilitar(cargos=[inactivo], funcionarios=[self.funcionario])
        self.assertEqual(capturado.exception.message_dict['cargo'],
                         [CARGO_INACTIVO])
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_un_funcionario_inactivo_no_deja_escritura_parcial(self):
        inactivo = crear_usuario(
            'funcionario.inactivo@example.com', Rol.FUNCIONARIO,
            self.delegacion, self.cargo)
        inactivo.is_active = False
        inactivo.save(update_fields=['is_active'])
        with self.assertRaises(ValidationError) as capturado:
            self.habilitar(cargos=[self.cargo], funcionarios=[inactivo])
        self.assertEqual(capturado.exception.message_dict['funcionario'],
                         [FUNCIONARIO_INACTIVO])
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_un_cargo_repetido_no_duplica(self):
        self.habilitar(cargos=[self.cargo])
        with self.assertRaises(ValidationError):
            self.habilitar(cargos=[self.cargo])
        self.assertEqual(HabilitacionCargo.objects.count(), 1)

    def test_una_persona_repetida_no_duplica(self):
        self.habilitar(funcionarios=[self.funcionario])
        with self.assertRaises(ValidationError):
            self.habilitar(funcionarios=[self.funcionario])
        self.assertEqual(HabilitacionFuncionario.objects.count(), 1)

    def test_sin_habilitaciones_no_escribe(self):
        with self.assertRaises(ValidationError) as capturado:
            self.habilitar()
        self.assertEqual(capturado.exception.messages, [SIN_HABILITACIONES])
        self.assertEqual(self.sin_habilitaciones(), 0)

    def test_una_cobertura_inexistente_no_escribe(self):
        inexistente = CoberturaDelegacion(pk=999999)
        with self.assertRaises(Http404) as capturado:
            agregar_habilitaciones(inexistente, actor=self.delegado,
                                   cargos=[self.cargo])
        self.assertEqual(capturado.exception.args[0], COBERTURA_NO_EXISTE)
        self.assertEqual(self.sin_habilitaciones(), 0)
