"""El punto por inscripción se retiró: queda su historial y no hay crédito nuevo (T1).

El cierre por asignación (S1-S4) reemplaza la confirmación de un punto por cada
menor entregado. Este módulo conserva las dos mitades de la retirada:

* **Historial (positivo).** Lo ya confirmado con el flujo anterior se sigue
  leyendo igual: el vínculo ``Inscripcion.actividad_derivada``, quién confirmó y
  cuándo, la auditoría «Puntaje confirmado» del detalle y su aporte a la meta
  —una sola vez— no se alteran.
* **Sin crédito nuevo (negativo).** El servicio, el formulario y la ruta de la
  confirmación por inscripción ya no existen; ninguna inscripción nueva obtiene
  punto y ningún cierre genera actividades por menor.
"""

import shutil
import tempfile
from datetime import date, datetime, timezone as dt_timezone

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import timezone

from actividades.models import Actividad, Evidencia
from beneficios import cierres, entregas, puntajes
from beneficios.models import AsignacionCierre, Inscripcion
from indicadores.models import AsignacionMetaFuncionario, Item, Periodo
from organizacion.models import Persona, RegistroAuditoria

from .base import HOY, BaseBeneficios

#: Ruta retirada de la confirmación por inscripción, conservada como referencia
#: del enlace que ya no debe existir (el libro anterior la usaba).
RUTA_RETIRADA = '/beneficios/inscripciones/{pk}/confirmar-puntaje/'
MOMENTO_ENTREGA = datetime(2026, 11, 20, 12, 0, tzinfo=dt_timezone.utc)


class BaseRetiro(BaseBeneficios):
    """La meta histórica del ítem y el escenario para sembrar el punto anterior."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        carpeta = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=carpeta))

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.item = Item.objects.create(
            nombre='Entrega de beneficios', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre demo', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)
        # La meta propia del funcionario es la que habilita el aporte personal.
        cls.meta = AsignacionMetaFuncionario.objects.create(
            funcionario=cls.funcionario, item=cls.item, periodo=cls.periodo,
            objetivo=10, peso=100)

    def crear_entregada(self, rut='12345678-5', nombre='Menor Demo'):
        return self.crear_inscripcion(
            persona=self.crear_persona(rut, nombre),
            estado=Inscripcion.Estado.ENTREGADA,
            entregado_en=MOMENTO_ENTREGA, entregado_por=self.delegado,
            funcionario_asignado=self.funcionario)

    def crear_historico(self):
        """Constancia del flujo anterior: actividad derivada y confirmación."""
        inscripcion = self.crear_entregada()
        actividad = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item,
            fecha=date(2026, 11, 20),
            descripcion=f'Beneficio entregado: inscripción {inscripcion.codigo}',
            contacto=f'Inscripción {inscripcion.codigo}', telefono='000000000',
            origen=Actividad.Origen.BENEFICIO, tipo_confirmado='ejecucion',
            beneficiario_confirmado='otro', puntuar=True)
        Evidencia.objects.create(
            actividad=actividad,
            archivo=ContentFile(cierres.constancia_png(), name='historica.png'),
            estado=Evidencia.Estado.APROBADA, validador=self.delegado,
            validada_en=timezone.now())
        RegistroAuditoria.objects.create(
            modelo='inscripcion', objeto_id=inscripcion.pk,
            accion=RegistroAuditoria.Accion.MODIFICACION, actor=self.delegado,
            detalle={
                'origen': puntajes.ORIGEN_AUDITORIA,
                'campos': ['punto_confirmado_por', 'actividad_derivada'],
                'estado_anterior': Inscripcion.Estado.ENTREGADA,
                'actividad': actividad.codigo, 'item': self.item.pk,
                'fecha_actividad': '2026-11-20',
            })
        Inscripcion.objects.filter(pk=inscripcion.pk).update(
            actividad_derivada=actividad, punto_confirmado_por=self.delegado,
            punto_confirmado_en=timezone.now())
        return Inscripcion.objects.get(pk=inscripcion.pk), actividad


class ServicioRetiradoTests(BaseRetiro):
    """Negativo: ya no hay servicio, formulario ni ruta de confirmación."""

    def test_el_servicio_de_confirmacion_por_inscripcion_ya_no_existe(self):
        for nombre in ('confirmar_puntaje', 'items_confirmables',
                       'motivo_sin_items'):
            with self.subTest(nombre=nombre):
                self.assertFalse(hasattr(puntajes, nombre))
        self.assertTrue(puntajes.ORIGEN_AUDITORIA)

    def test_la_ruta_de_confirmacion_por_inscripcion_ya_no_existe(self):
        inscripcion = self.crear_entregada()

        with self.assertRaises(NoReverseMatch):
            reverse('beneficios:inscripcion_confirmar_puntaje',
                    args=[inscripcion.pk])

        self.client.force_login(self.delegado)
        respuesta = self.client.post(RUTA_RETIRADA.format(pk=inscripcion.pk))
        self.assertEqual(respuesta.status_code, 404)

    def test_una_inscripcion_entregada_ya_no_deriva_actividad(self):
        inscripcion = self.crear_entregada()
        self.client.force_login(self.delegado)

        self.client.post(RUTA_RETIRADA.format(pk=inscripcion.pk))

        self.assertFalse(Actividad.objects.exists())
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertIsNone(guardada.actividad_derivada_id)
        self.assertIsNone(guardada.punto_confirmado_por_id)
        self.assertFalse(guardada.tiene_punto_confirmado())

    def test_el_cierre_nuevo_no_crea_puntaje_por_inscripcion(self):
        asignacion = AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        inscripcion = Inscripcion.objects.create(**self.datos_inscripcion(
            persona=self.crear_persona(), asignacion_cierre=asignacion,
            creado_por=self.funcionario))

        cierres.cerrar(asignacion, actor=self.delegado)

        self.assertEqual(Actividad.objects.count(), 1)
        self.assertEqual(Actividad.objects.get().funcionario, self.funcionario)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertIsNone(guardada.actividad_derivada_id)
        self.assertFalse(guardada.tiene_punto_confirmado())


class HistorialPreservadoTests(BaseRetiro):
    """Positivo: el punto ya confirmado se lee y aporta igual que antes."""

    def test_el_historial_conserva_el_vinculo_y_la_auditoria(self):
        inscripcion, actividad = self.crear_historico()

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertTrue(guardada.tiene_punto_confirmado())
        self.assertEqual(guardada.actividad_derivada_id, actividad.pk)
        self.assertEqual(guardada.punto_confirmado_por_id, self.delegado.pk)
        renderizadas = list(entregas.auditorias_de(guardada))
        self.assertIn('Puntaje confirmado',
                      [registro.estado_nuevo for registro in renderizadas])

    def test_el_punto_historico_sigue_contando_una_sola_vez(self):
        self.crear_historico()

        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 1)

        asignacion = AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        cierres.cerrar(asignacion, actor=self.delegado)

        self.assertEqual(Actividad.aprobadas_de(
            self.funcionario, self.item, self.periodo).count(), 1)

    def test_la_actividad_historica_conserva_sus_protecciones(self):
        _, actividad = self.crear_historico()

        self.assertEqual(actividad.origen, Actividad.Origen.BENEFICIO)
        self.assertFalse(actividad.puede_editar(self.funcionario))
        with self.assertRaises(ValidationError):
            actividad.delete()
        self.assertTrue(Actividad.objects.filter(pk=actividad.pk).exists())
        self.assertTrue(Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk)).exists())

    def test_el_historial_se_conserva_aunque_las_inscripciones_crezcan(self):
        _, historica = self.crear_historico()
        asignacion = AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        for rut, nombre in (('11111111-1', 'Menor Dos'),):
            Inscripcion.objects.create(**self.datos_inscripcion(
                persona=self.crear_persona(rut, nombre),
                asignacion_cierre=asignacion, creado_por=self.funcionario))

        cierres.cerrar(asignacion, actor=self.delegado)

        self.assertEqual(Persona.objects.count(), 2)
        self.assertEqual(
            Actividad.objects.filter(origen=Actividad.Origen.BENEFICIO).count(), 2)
        self.assertTrue(Actividad.objects.filter(pk=historica.pk).exists())
        self.assertEqual(
            Inscripcion.objects.filter(actividad_derivada__isnull=False).count(), 1)
        self.assertEqual(HOY, timezone.localdate())
