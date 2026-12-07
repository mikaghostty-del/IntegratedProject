"""Limpieza por plazo de retención (S11, RN-16, REQ-17, CP-23).

A los doce meses del cierre de inscripción de la festividad —plazo configurable
en ``BENEFICIOS_RETENCION_MESES``— se eliminan el folio RSH, el teléfono y el
correo de **todos** los registros vencidos, sin excepción por reclamo, y cada
inscripción pasa a apuntar a una persona anonimizada, marcada como preservada y
sin RUT. El maestro de personas no se toca: la persona original conserva su RUT
y la inscripción deja de referenciarla.

Los agregados del reporte se siguen calculando igual porque la festividad, la
delegación, el estado, el rango de edad, el tramo RSH, la agrupación y la
actividad derivada se conservan. La ejecución es idempotente: lo ya limpiado no
se vuelve a limpiar ni se cuenta otra vez, y ``--dry-run`` informa el mismo
número que después limpia la ejecución real, sin modificar nada.
"""

from datetime import date
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command, get_commands
from django.core.management.base import CommandError
from django.test import override_settings
from django.utils import timezone

from beneficios import reportes
from beneficios.models import Festividad, Inscripcion
from organizacion.models import Persona

from .base import HOY, BaseBeneficios

Estado = Inscripcion.Estado

#: Fecha del servidor dentro de la ventana de las festividades de 2025.
EN_VENTANA = date(2025, 11, 10)

RUT_VENCIDA = '12345678-5'
RUT_ENTREGADA = '11111111-1'
RUT_ANULADA = '22222222-2'
RUT_VIGENTE = '33333333-3'

#: Campos que la limpieza vacía; el resto del registro sobrevive (T6b, L50).
CAMPOS_LIMPIADOS = {'persona_id', 'folio_rsh', 'telefono', 'correo'}


def festividad_cerrada(nombre, cierre):
    """Festividad de 2025 con su ventana completa y su cierre ya elegido."""
    return Festividad.objects.create(
        nombre=nombre, anio=2025, fecha_evento=date(2025, 12, 24),
        apertura_inscripcion=date(2025, 11, 1), cierre_inscripcion=cierre)


class BaseRetencion(BaseBeneficios):
    """Cuatro inscripciones: tres vencidas por poco y una que aún no vence.

    La festividad vencida cierra el 17 de noviembre de 2025, así que su plazo de
    doce meses se cumple exactamente el día de ``HOY`` (17 de noviembre de 2026).
    La otra cierra un día después y su plazo vence al día siguiente de ``HOY``.
    """

    def setUp(self):
        super().setUp()
        self.vencida = festividad_cerrada('Navidad', date(2025, 11, 17))
        self.no_vencida = festividad_cerrada('Aniversario', date(2025, 11, 18))
        self.inscrita = self.inscribir(self.vencida, RUT_VENCIDA, 'Menor Inscrito')
        self.entregada = self.inscribir(
            self.vencida, RUT_ENTREGADA, 'Menor Entregado',
            delegacion=self.otra_delegacion, agrupacion=self.agrupacion_b,
            estado=Estado.ENTREGADA, entregado_en=timezone.now(),
            entregado_por=self.delegado_b)
        self.anulada = self.inscribir(
            self.vencida, RUT_ANULADA, 'Menor Anulado', estado=Estado.ANULADA)
        self.vigente = self.inscribir(self.no_vencida, RUT_VIGENTE, 'Menor Vigente')
        self.filas = (self.inscrita, self.entregada, self.anulada, self.vigente)
        self.instantaneas = {fila.pk: self.instantanea(fila.pk) for fila in self.filas}

    def inscribir(self, festividad, rut, nombre, **cambios):
        """Inscripción creada dentro de la ventana de su festividad."""
        datos = dict(festividad=festividad, persona=self.crear_persona(rut, nombre))
        datos.update(cambios)
        with patch('django.utils.timezone.localdate', return_value=EN_VENTANA):
            return self.crear_inscripcion(**datos)

    def instantanea(self, pk):
        """Todos los valores guardados del registro, para comparar sin ambigüedad."""
        return Inscripcion.objects.filter(pk=pk).values().get()

    def ejecutar(self, *argumentos, fecha=HOY):
        """Ejecuta el comando con la fecha del servidor fijada."""
        salida = StringIO()
        with patch('django.utils.timezone.localdate', return_value=fecha):
            call_command('purgar_beneficios', *argumentos, stdout=salida)
        return salida.getvalue()

    def actuales(self):
        return {fila.pk: self.instantanea(fila.pk) for fila in self.filas}

    def persona_de(self, fila):
        return Persona.objects.get(pk=self.instantanea(fila.pk)['persona_id'])


class RegistroDelComandoTests(BaseRetencion):
    """El comando de gestión existe y se ejecuta sin argumentos."""

    def test_el_comando_esta_disponible(self):
        self.assertIn('purgar_beneficios', get_commands())


class PlazoDeRetencionTests(BaseRetencion):
    """Nada se limpia antes del plazo, se limpia al vencer y se informa el conteo."""

    def test_no_limpia_ni_un_dia_antes_de_que_venza_el_plazo(self):
        salida = self.ejecutar(fecha=date(2026, 11, 16))

        self.assertEqual(salida, 'Registros vencidos limpiados: 0.\n')
        self.assertEqual(self.actuales(), self.instantaneas)

    def test_limpia_al_vencer_el_plazo_y_lo_informa(self):
        salida = self.ejecutar()

        self.assertEqual(salida, 'Registros vencidos limpiados: 3.\n')
        # Sin excepción por estado: se limpian la inscrita, la entregada y la anulada.
        for fila in (self.inscrita, self.entregada, self.anulada):
            with self.subTest(fila=fila.pk):
                self.assertNotEqual(self.instantanea(fila.pk),
                                    self.instantaneas[fila.pk])

    def test_no_limpia_las_festividades_cuyo_plazo_no_ha_vencido(self):
        self.ejecutar()

        self.assertEqual(self.instantanea(self.vigente.pk),
                         self.instantaneas[self.vigente.pk])

    @override_settings(BENEFICIOS_RETENCION_MESES=1)
    def test_el_plazo_sale_de_configuracion(self):
        salida = self.ejecutar()

        # Un mes de plazo alcanza también a la festividad que cerró el 18 de noviembre.
        self.assertEqual(salida, 'Registros vencidos limpiados: 4.\n')
        self.assertNotEqual(self.instantanea(self.vigente.pk),
                            self.instantaneas[self.vigente.pk])

    def test_un_plazo_invalido_se_rechaza_sin_tocar_registros(self):
        for valor in (0, 'doce'):
            with self.subTest(valor=valor), \
                    override_settings(BENEFICIOS_RETENCION_MESES=valor):
                with self.assertRaisesMessage(CommandError, 'BENEFICIOS_RETENCION_MESES'):
                    self.ejecutar()
                self.assertEqual(self.actuales(), self.instantaneas)


class DatosIdentificatoriosTests(BaseRetencion):
    """La limpieza borra los datos del menor y conserva lo que alimenta el reporte."""

    def test_los_datos_identificatorios_desaparecen(self):
        self.ejecutar()

        vencidas = ((self.inscrita, RUT_VENCIDA, 'Menor Inscrito'),
                    (self.entregada, RUT_ENTREGADA, 'Menor Entregado'),
                    (self.anulada, RUT_ANULADA, 'Menor Anulado'))
        for fila, rut, nombre in vencidas:
            with self.subTest(fila=fila.pk):
                guardada = Inscripcion.objects.get(pk=fila.pk)
                self.assertEqual(guardada.folio_rsh, '')
                self.assertEqual(guardada.telefono, '')
                self.assertEqual(guardada.correo, '')
                # El registro ya no apunta al menor: no queda su RUT ni su nombre.
                self.assertNotEqual(guardada.persona_id,
                                    self.instantaneas[fila.pk]['persona_id'])
                self.assertNotIn(rut, str(guardada))
                self.assertNotIn(nombre, str(guardada))
                self.assertNotIn(nombre, str(guardada.persona))

    def test_queda_vinculado_a_una_persona_anonimizada_preservada_y_sin_rut(self):
        self.ejecutar()

        anonimas = [self.persona_de(fila)
                    for fila in (self.inscrita, self.entregada, self.anulada)]
        for anonima in anonimas:
            with self.subTest(anonima=anonima.pk):
                self.assertTrue(anonima.preservada)
                self.assertIsNone(anonima.rut)
                self.assertEqual(anonima.telefono, '')
                self.assertEqual(anonima.email, '')
        # Una por registro: la unicidad (festividad, persona) impide compartir una sola.
        self.assertEqual(len({anonima.pk for anonima in anonimas}), 3)

    def test_solo_cambian_los_campos_identificatorios_y_el_vinculo(self):
        self.ejecutar()

        for fila in (self.inscrita, self.entregada, self.anulada):
            with self.subTest(fila=fila.pk):
                antes, despues = self.instantaneas[fila.pk], self.instantanea(fila.pk)
                self.assertEqual(set(antes), set(despues))
                self.assertEqual(
                    {campo for campo in antes if antes[campo] != despues[campo]},
                    CAMPOS_LIMPIADOS)

    def test_conserva_festividad_delegacion_estado_catalogos_y_actividad(self):
        antes = self.instantaneas[self.entregada.pk]
        self.ejecutar()
        despues = self.instantanea(self.entregada.pk)

        for campo in ('festividad_id', 'delegacion_id', 'estado', 'rango_edad_id',
                      'tramo_rsh_id', 'genero', 'agrupacion_id', 'codigo',
                      'creado_por_id', 'creado_en', 'funcionario_asignado_id',
                      'asignado_por_id', 'asignado_en', 'entregado_en',
                      'entregado_por_id', 'actividad_derivada_id',
                      'punto_confirmado_por_id', 'punto_confirmado_en'):
            with self.subTest(campo=campo):
                self.assertEqual(despues[campo], antes[campo])

    def test_el_reporte_sigue_contando_igual_despues_de_la_limpieza(self):
        antes = {festividad.pk: reportes.construir(festividad)
                 for festividad in (self.vencida, self.no_vencida)}
        self.ejecutar()
        despues = {festividad.pk: reportes.construir(festividad)
                   for festividad in (self.vencida, self.no_vencida)}

        self.assertEqual(despues, antes)
        # El reporte del conjunto de prueba no está vacío.
        self.assertEqual(antes[self.vencida.pk]['totales'],
                         {'inscritos': 2, 'validados': 1, 'entregados': 1,
                          'pendientes': 1, 'anuladas': 1})
        self.assertEqual(antes[self.no_vencida.pk]['totales'],
                         {'inscritos': 1, 'validados': 0, 'entregados': 0,
                          'pendientes': 1, 'anuladas': 0})


class MaestroDePersonasTests(BaseRetencion):
    """La limpieza no borra ni modifica el maestro compartido con organizaciones."""

    def test_la_persona_original_y_su_rut_quedan_intactos(self):
        original = Persona.objects.get(
            pk=self.instantaneas[self.inscrita.pk]['persona_id'])
        self.ejecutar()
        guardada = Persona.objects.get(pk=original.pk)

        self.assertEqual(guardada.rut, RUT_VENCIDA)
        self.assertEqual(guardada.nombre, original.nombre)
        self.assertEqual(guardada.telefono, original.telefono)
        self.assertEqual(guardada.email, original.email)
        self.assertFalse(guardada.preservada)
        self.assertEqual(Persona.objects.filter(rut=RUT_VENCIDA).count(), 1)

    def test_no_toca_las_personas_de_los_registros_que_siguen_vigentes(self):
        self.ejecutar()

        self.assertEqual(self.instantanea(self.vigente.pk),
                         self.instantaneas[self.vigente.pk])
        self.assertIsNotNone(self.persona_de(self.vigente).rut)


class IdempotenciaTests(BaseRetencion):
    """La segunda ejecución no repite la limpieza y el conteo lo refleja."""

    def test_la_segunda_ejecucion_no_limpia_ni_cuenta_de_nuevo(self):
        self.assertEqual(self.ejecutar(), 'Registros vencidos limpiados: 3.\n')
        limpiados = self.actuales()
        personas = Persona.objects.count()

        self.assertEqual(self.ejecutar(), 'Registros vencidos limpiados: 0.\n')
        self.assertEqual(self.actuales(), limpiados)
        self.assertEqual(Persona.objects.count(), personas)

    def test_dry_run_no_modifica_nada_y_coincide_con_la_ejecucion_real(self):
        salida = self.ejecutar('--dry-run')

        self.assertEqual(
            salida, 'Registros que se limpiarían: 3. No se modificó ningún registro.\n')
        self.assertEqual(self.actuales(), self.instantaneas)
        self.assertFalse(Persona.objects.filter(preservada=True).exists())
        # Sin registros vencidos el ensayo informa cero y tampoco escribe.
        self.assertEqual(
            self.ejecutar('--dry-run', fecha=date(2026, 11, 16)),
            'Registros que se limpiarían: 0. No se modificó ningún registro.\n')
        self.assertEqual(self.actuales(), self.instantaneas)

        self.assertEqual(self.ejecutar(), 'Registros vencidos limpiados: 3.\n')
        self.assertNotEqual(self.actuales(), self.instantaneas)
