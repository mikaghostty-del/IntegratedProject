"""Contrato compartido de la actividad que crea el cierre de beneficios (T1).

El cierre de una asignación de beneficios no estrena un circuito paralelo: la
actividad que crea el sistema es una actividad del Funcionario asignado, con su
evidencia **pendiente**, que el Delegado de la delegación aprueba con el flujo de
revisión de siempre. Tampoco cambia las reglas de dinero ni de cupo: no entra a la
agenda, no consume el cupo diario de siete registros y no puntúa por sí sola —ni
al crear la evidencia ni al aprobarla—: el aporte a la meta personal es la
decisión explícita del Delegado en la revisión, con la meta propia del asignado.

La actividad del cierre no tiene contacto ni teléfono del menor y no se inventan.
Esa ausencia solo se exime cuando la actividad es la constancia de una asignación
de cierre **ya registrada** y el vínculo coincide en dueño, ítem y delegación. Una
actividad histórica marcada como beneficio, sin esa asignación cerrada, sigue
excluida del puntaje como cualquier gestión sin contacto.

Estas pruebas viven en ``actividades`` porque lo que fijan es el contrato del
dominio compartido; las que describen la pantalla y el servicio del cierre están
en ``beneficios.tests.test_cierre_actividad``.
"""

from datetime import date
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse

from actividades.cupos import admitir
from actividades.models import (
    Actividad, CorreccionActividad, CupoDiario, Evidencia, Validacion)
from agenda.selectores import perfil
from beneficios import cierres
from beneficios.models import (
    AsignacionCierre, Festividad, Inscripcion, RangoEdad, TramoRSH)
from cuentas.validadores import Rol
from indicadores.models import MetaItem
from organizacion.models import OrganizacionComunitaria, Persona

from .base import HOY, BaseActividades, crear_asignacion, crear_usuario


#: RUT válidos y distintos para las inscripciones de una misma prueba.
RUTS = ('12345678-5', '11111111-1', '22222222-2', '33333333-3', '44444444-4',
        '55555555-5')


class BaseCierreCompartido(BaseActividades):
    """El escenario de actividades más la festividad y los catálogos del alta."""

    def setUp(self):
        super().setUp()
        # La fecha del cierre y del alta es la del servidor: se fija para no
        # depender del día en que corra la prueba.
        self.enterContext(
            patch('django.utils.timezone.localdate', return_value=HOY))

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.festividad = Festividad.objects.create(
            nombre='Navidad', anio=2026, fecha_evento=date(2026, 12, 24),
            apertura_inscripcion=date(2026, 10, 1),
            cierre_inscripcion=date(2026, 12, 15))
        cls.rango = RangoEdad.objects.create(nombre='6-8', valor=6)
        cls.tramo = TramoRSH.objects.create(nombre='40%', valor=40)
        cls.agrupacion = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Demo', delegacion=cls.delegacion)
        # La plantilla del cargo se conserva: describe la pauta compartida, pero
        # no habilita el aporte de una persona (contrato de metas individuales).
        cls.meta = MetaItem.objects.create(
            item=cls.item, periodo=cls.periodo, peso=100, objetivo=10)
        cls.companero = crear_usuario(
            'companero.cierre@example.com', Rol.FUNCIONARIO, cls.delegacion,
            cls.cargo)

    def crear_cierre(self, **cambios):
        datos = dict(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        datos.update(cambios)
        return AsignacionCierre.objects.create(**datos)

    def inscribir(self, asignacion, rut='12345678-5', nombre='Menor Demo'):
        return Inscripcion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            persona=Persona.objects.create(rut=rut, nombre=nombre),
            rango_edad=self.rango, genero=Inscripcion.Genero.MASCULINO,
            folio_rsh='RSH-12345', tramo_rsh=self.tramo,
            agrupacion=self.agrupacion, telefono='912345678',
            correo='quien.registra@example.com', creado_por=self.funcionario,
            asignacion_cierre=asignacion)

    def cerrar(self, cantidad=1):
        asignacion = self.crear_cierre()
        for indice in range(cantidad):
            self.inscribir(
                asignacion, rut=RUTS[indice], nombre=f'Menor {indice}')
        return asignacion, cierres.cerrar(asignacion, actor=self.delegado)


class ActividadDelCierreTests(BaseCierreCompartido):
    """La actividad nace pendiente, sin datos del menor y sin puntaje automático."""

    def test_la_actividad_del_cierre_es_una_actividad_normal_del_asignado(self):
        _, actividad = self.cerrar(cantidad=2)

        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(actividad.item, self.item)
        self.assertEqual(actividad.origen, Actividad.Origen.BENEFICIO)
        self.assertFalse(actividad.ingresa_agenda)
        self.assertEqual(actividad.contacto, '')
        self.assertEqual(actividad.telefono, '')
        self.assertIsNone(actividad.puntuar)
        self.assertEqual(actividad.evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())

    def test_la_evidencia_la_aprueba_el_delegado_de_la_delegacion(self):
        _, actividad = self.cerrar()
        evidencia = actividad.evidencia

        with self.assertRaises(PermissionDenied):
            evidencia.aprobar(self.delegado_ajeno)
        self.assertEqual(
            Evidencia.objects.get(pk=evidencia.pk).estado,
            Evidencia.Estado.PENDIENTE)

        Evidencia.objects.get(pk=evidencia.pk).aprobar(self.delegado)

        self.assertEqual(
            Evidencia.objects.get(pk=evidencia.pk).estado,
            Evidencia.Estado.APROBADA)
        self.assertEqual(Validacion.objects.get().verificador, self.delegado)

    def test_la_evidencia_aprobada_no_asigna_puntaje_por_si_sola(self):
        _, actividad = self.cerrar()
        actividad.evidencia.aprobar(self.delegado)
        actividad.refresh_from_db()

        self.assertIsNone(actividad.puntuar)
        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 0)

    def test_la_actividad_del_cierre_no_consume_el_cupo_diario(self):
        self.cerrar()

        admitidos = 0
        for _ in range(7):
            with admitir(self.funcionario.pk):
                admitidos += 1

        self.assertEqual(admitidos, 7)
        self.assertEqual(
            list(CupoDiario.objects.values_list('usados', flat=True)), [7])

    def test_la_actividad_del_cierre_no_se_edita_ni_se_elimina(self):
        _, actividad = self.cerrar()

        self.assertFalse(actividad.puede_editar(self.funcionario))
        with self.assertRaises(ValidationError):
            actividad.delete()
        with self.assertRaises(ValidationError):
            CorreccionActividad.objects.create(
                actividad=actividad, actor=self.delegado, motivo='Cambio',
                foto_original=actividad.evidencia.archivo.name)

        self.assertTrue(Actividad.objects.filter(pk=actividad.pk).exists())


class AvancePersonalDelCierreTests(BaseCierreCompartido):
    """El cierre aporta una unidad al asignado solo con su meta y su decisión (T1).

    El avance se lee con los selectores ya existentes (``Actividad.aprobadas_de`` y
    el perfil personal): no se agrega una fórmula de puntaje paralela.
    """

    def setUp(self):
        super().setUp()
        # La meta propia del asignado es la que habilita el aporte personal.
        self.asignacion_meta = crear_asignacion(self.funcionario, self.item)

    def aprobada(self):
        _, actividad = self.cerrar()
        Evidencia.objects.get(pk=actividad.evidencia.pk).aprobar(self.delegado)
        actividad.refresh_from_db()
        return actividad

    def cuenta(self, funcionario=None):
        return Actividad.aprobadas_de(
            funcionario or self.funcionario, self.item, self.periodo).count()

    def avance(self, funcionario=None):
        filas = perfil(funcionario or self.funcionario, self.periodo)['filas']
        return next((fila.avance for fila in filas if fila.item == self.item), 0)

    def decidir(self, actividad, puntuar=True):
        self.client.force_login(self.delegado)
        return self.client.post(
            reverse('actividades:revisar_puntaje', args=[actividad.pk]),
            {'revision': actividad.revision_puntaje, 'tipo': 'ejecucion',
             'beneficiario': 'otro', 'puntuar': 'si' if puntuar else 'no'})

    def test_antes_de_la_decision_explicita_el_avance_sigue_en_cero(self):
        actividad = self.aprobada()

        self.assertIsNone(actividad.puntuar)
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(self.avance(), 0)

    def test_la_decision_explicita_acredita_una_unidad_al_asignado(self):
        actividad = self.aprobada()

        respuesta = self.decidir(actividad)

        self.assertEqual(respuesta.status_code, 302)
        actividad.refresh_from_db()
        self.assertTrue(actividad.puntuar)
        self.assertEqual(self.cuenta(), 1)
        self.assertEqual(self.avance(), 1)
        self.assertTrue(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())

    def test_la_decision_de_no_puntuar_no_acredita_ninguna_unidad(self):
        actividad = self.aprobada()

        self.assertEqual(self.decidir(actividad, puntuar=False).status_code, 302)

        actividad.refresh_from_db()
        self.assertFalse(actividad.puntuar)
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(self.avance(), 0)

    def test_sin_meta_personal_la_actividad_del_cierre_no_aporta(self):
        self.asignacion_meta.delete()

        actividad = self.aprobada()
        self.assertEqual(self.decidir(actividad).status_code, 302)

        actividad.refresh_from_db()
        self.assertTrue(actividad.puntuar)
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(self.avance(), 0)

    def test_otro_funcionario_del_cargo_no_recibe_el_avance(self):
        crear_asignacion(self.companero, self.item)
        actividad = self.aprobada()

        self.assertEqual(self.decidir(actividad).status_code, 302)

        self.assertEqual(self.cuenta(), 1)
        self.assertEqual(self.avance(), 1)
        self.assertEqual(self.cuenta(self.companero), 0)
        self.assertEqual(self.avance(self.companero), 0)

    def test_un_solo_cierre_no_duplica_el_avance(self):
        actividad = self.aprobada()
        self.assertEqual(self.decidir(actividad).status_code, 302)

        with self.assertRaisesMessage(
                ValidationError, cierres.CIERRE_YA_REGISTRADO):
            cierres.cerrar(AsignacionCierre.objects.get(), actor=self.delegado)

        self.assertEqual(self.cuenta(), 1)
        self.assertEqual(Actividad.objects.count(), 1)

    def test_un_vinculo_incoherente_no_hereda_la_exencion_de_contacto(self):
        actividad = self.aprobada()
        asignacion = AsignacionCierre.objects.get(actividad=actividad)
        originales = {'funcionario': self.funcionario, 'item': self.item,
                      'delegacion': self.delegacion,
                      'cerrada_en': asignacion.cerrada_en,
                      'cerrada_por': self.delegado, 'actividad': actividad}
        # Cada cambio produce un vínculo que no puede respaldar la exención: el
        # dueño, el ítem o la delegación no coinciden, o el cierre ya no existe.
        cambios = (
            ('funcionario', {'funcionario': self.companero}),
            ('item', {'item': self.item_otro_cargo}),
            ('delegacion', {'delegacion': self.otra_delegacion}),
            ('cierre vacío', {'cerrada_en': None, 'cerrada_por': None,
                              'actividad': None}),
        )

        for nombre, cambio in cambios:
            with self.subTest(vinculo=nombre):
                AsignacionCierre.objects.filter(pk=asignacion.pk).update(**cambio)

                with self.assertRaisesMessage(
                        ValidationError,
                        'Esta gestión está excluida del puntaje.'):
                    actividad.revisar_puntaje(
                        self.delegado, revision=actividad.revision_puntaje,
                        tipo='ejecucion', beneficiario='otro', puntuar=True)

                self.assertFalse(Actividad.puntuables(
                    Actividad.objects.filter(pk=actividad.pk)).exists())
                AsignacionCierre.objects.filter(pk=asignacion.pk).update(
                    **originales)

    def test_una_constancia_de_beneficio_sin_asignacion_cerrada_sigue_excluida(self):
        actividad = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item, fecha=HOY,
            descripcion='Constancia histórica sin asignación',
            origen=Actividad.Origen.BENEFICIO)
        self.crear_evidencia(actividad).aprobar(self.delegado)
        actividad.revisar_puntaje(
            self.delegado, revision=actividad.revision_puntaje,
            tipo='preparacion', beneficiario='otro', puntuar=False)
        # Ni siquiera una fila que ya declarara puntuar=True obtiene la exención:
        # no hay una excepción general para las actividades de beneficio.
        Actividad.objects.filter(pk=actividad.pk).update(
            tipo_confirmado='ejecucion', beneficiario_confirmado='otro',
            puntuar=True)

        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        with self.assertRaisesMessage(
                ValidationError, 'Esta gestión está excluida del puntaje.'):
            Actividad.objects.get(pk=actividad.pk).revisar_puntaje(
                self.delegado, revision=actividad.revision_puntaje,
                tipo='ejecucion', beneficiario='otro', puntuar=True)

    def test_la_revision_del_cierre_de_otra_delegacion_no_existe(self):
        actividad = self.aprobada()
        self.client.force_login(self.delegado_ajeno)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])

        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {
            'revision': actividad.revision_puntaje, 'tipo': 'ejecucion',
            'beneficiario': 'otro', 'puntuar': 'si'}).status_code, 404)

        actividad.refresh_from_db()
        self.assertIsNone(actividad.puntuar)


class ActividadNormalPreservadaTests(BaseCierreCompartido):
    """PRESERVE: la actividad normal conserva su período, su puntaje y su edición."""

    def test_una_actividad_normal_sigue_exigiendo_un_periodo_abierto(self):
        with self.assertRaisesMessage(
                ValidationError, 'La fecha debe caer dentro de un período abierto.'):
            Actividad.objects.create(
                funcionario=self.funcionario, item=self.item,
                fecha=date(2027, 1, 15), descripcion='Gestión fuera de período',
                contacto='Vecino Demo', telefono='+56912345678')

        self.assertFalse(Actividad.objects.exists())

    def test_una_actividad_normal_revisada_puntua_como_antes(self):
        crear_asignacion(self.funcionario, self.item)
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad).aprobar(self.delegado)
        actividad.refresh_from_db()

        actividad.revisar_puntaje(
            self.delegado, revision=actividad.revision_puntaje,
            tipo='ejecucion', beneficiario='otro', puntuar=True)

        self.assertTrue(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 1)

    def test_una_actividad_normal_sin_contacto_sigue_excluida(self):
        crear_asignacion(self.funcionario, self.item)
        actividad = self.crear_actividad(contacto='   ')
        self.crear_evidencia(actividad).aprobar(self.delegado)
        actividad.refresh_from_db()

        with self.assertRaisesMessage(
                ValidationError, 'Esta gestión está excluida del puntaje.'):
            actividad.revisar_puntaje(
                self.delegado, revision=actividad.revision_puntaje,
                tipo='ejecucion', beneficiario='otro', puntuar=True)

        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())
        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 0)

    def test_una_actividad_normal_conserva_su_edicion(self):
        actividad = self.crear_actividad()

        self.assertTrue(actividad.puede_editar(self.funcionario))
        self.assertFalse(actividad.puede_editar(self.companero))
        self.assertEqual(actividad.origen, Actividad.Origen.ACTIVIDAD)
