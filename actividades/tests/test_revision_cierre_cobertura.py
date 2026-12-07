"""La constancia del cierre por cobertura dentro del flujo de Actividades (T5, S4/S6).

El cierre de una cobertura (T4) crea una ``Actividad`` por Funcionario autor con
su ``Evidencia`` pendiente. Esta prueba integra ese cierre real con el contrato
compartido de Actividades: la constancia se reconoce por el vínculo
``CierreCoberturaFuncionario`` —actividad, funcionario, ítem y la misma
delegación—, el adjunto privado opcional aparece para su dueño en Mis
actividades, el Delegado puntúa por la revisión normal con la meta personal
compatible y ninguna actividad común ni el camino histórico de
``AsignacionCierre`` cambia de comportamiento.

Las reglas que se fijan aquí son las mismas para las dos puertas del cierre:
:meth:`Actividad.es_constancia_de_cierre` —que habilita el adjunto— y
:meth:`Actividad.puntuables` —que exige evidencia aprobada, decisión del
Delegado, contacto o la exención del cierre, y la meta personal del período—.
El escenario es ficticio y escribe las constancias en un directorio temporal
fuera del worktree; no abre bases reales ni activa el flujo por defecto.
"""

import shutil
import tempfile
from datetime import date

from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from actividades.models import Actividad, Evidencia, EvidenciaComplementaria
from actividades.tests.base import imagen_png
from beneficios import cierres
from beneficios.cierre_cobertura import cerrar
from beneficios.models import (
    AsignacionCierre, CoberturaDelegacion, HabilitacionCargo, Inscripcion)
from beneficios.tests.base import HOY, BaseBeneficios
from cuentas.models import Usuario
from indicadores.models import AsignacionMetaFuncionario, Item, Periodo
from organizacion.models import Persona

#: Mensajes exactos de las dos puertas del cierre.
SIN_CONSTANCIA = (
    'Solo la constancia de un cierre de beneficios admite evidencia '
    'complementaria.')
EXCLUIDA = 'Esta gestión está excluida del puntaje.'

URL_MIS_ACTIVIDADES = reverse('actividades:mis_actividades')


def url_adjunto(actividad):
    return reverse('actividades:evidencia_complementaria', args=[actividad.pk])


def url_revision(actividad):
    return reverse('actividades:revisar_puntaje', args=[actividad.pk])


class BaseCierrePorCobertura(BaseBeneficios):
    """Cobertura de la delegación A, cerrada por su Delegado, y su constancia."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        # La revisión y el cierre exigen un período abierto que cubra la fecha.
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre del cierre', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)

    def setUp(self):
        super().setUp()
        # Las constancias se escriben en un directorio temporal fuera del worktree.
        self.carpeta_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta_media, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=self.carpeta_media))
        self.cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=self.cargo,
            delegacion=self.delegacion)
        HabilitacionCargo.objects.create(
            cobertura=self.cobertura, cargo=self.cargo)
        self.inscribir()
        self.cierre = cerrar(
            self.cobertura, actor=self.delegado,
            items={self.cargo.pk: self.item.pk})
        self.actividad = Actividad.objects.get(funcionario=self.funcionario)

    def inscribir(self, autor=None, rut_menor='12345678-5'):
        """Inscripción del flujo nuevo, ligada explícitamente a la cobertura."""
        return Inscripcion.objects.create(**self.datos_inscripcion(
            festividad=self.festividad, delegacion=self.delegacion,
            persona=Persona.objects.create(rut=rut_menor, nombre='Menor Demo'),
            cobertura=self.cobertura, creado_por=autor or self.funcionario))

    def meta_personal(self):
        """Meta propia del funcionario: la que habilita el aporte del ítem."""
        return AsignacionMetaFuncionario.objects.create(
            funcionario=self.funcionario, item=self.item, periodo=self.periodo,
            objetivo=1, peso=100)

    def crear_actividad_comun(self):
        """Actividad normal, sin contacto ni teléfono, con su evidencia pendiente."""
        actividad = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item, fecha=HOY,
            descripcion='Atención a un vecino (dato ficticio)')
        Evidencia.objects.create(actividad=actividad, archivo=imagen_png())
        return actividad

    def puntuables(self, actividad=None):
        actividad = actividad or self.actividad
        return Actividad.puntuables(
            Actividad.objects.filter(pk=actividad.pk))


# ------------------------------------------------------- vínculo de la constancia

class VinculoDelCierre(BaseCierrePorCobertura):
    """Solo el cierre auténtico de la cobertura es constancia (S4)."""

    def test_reconoce_la_constancia_del_cierre_por_cobertura(self):
        self.assertTrue(self.actividad.es_constancia_de_cierre())
        anotada = Actividad.con_vinculo_cierre(
            Actividad.objects.filter(pk=self.actividad.pk)).get()
        self.assertTrue(anotada._cierre_vinculado)
        # La constancia no tiene datos del menor y no los inventa.
        self.assertEqual(anotada.contacto, '')
        self.assertEqual(anotada.telefono, '')

    def test_una_actividad_comun_no_es_constancia(self):
        comun = self.crear_actividad_comun()

        self.assertFalse(comun.es_constancia_de_cierre())
        self.assertFalse(Actividad.con_vinculo_cierre(
            Actividad.objects.filter(pk=comun.pk)).get()._cierre_vinculado)

    def test_el_origen_beneficio_sin_vinculo_no_alcanza(self):
        historica = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item, fecha=HOY,
            descripcion='Constancia histórica sin vínculo registrado',
            origen=Actividad.Origen.BENEFICIO)

        self.assertFalse(historica.es_constancia_de_cierre())
        self.assertFalse(Actividad.con_vinculo_cierre(
            Actividad.objects.filter(pk=historica.pk)).get()._cierre_vinculado)
        with self.assertRaises(ValidationError) as error:
            EvidenciaComplementaria.registrar(
                self.funcionario, historica, imagen_png('entrega.png'))
        self.assertIn(SIN_CONSTANCIA, error.exception.messages)
        self.assertFalse(EvidenciaComplementaria.objects.exists())

    def test_el_traslado_de_delegacion_rompe_el_vinculo(self):
        """El vínculo exige la misma delegación que el resto del puntaje."""
        Usuario.objects.filter(pk=self.funcionario.pk).update(
            delegacion=self.otra_delegacion)

        self.assertFalse(self.actividad.es_constancia_de_cierre())
        with self.assertRaises(ValidationError) as error:
            EvidenciaComplementaria.registrar(
                self.funcionario, self.actividad, imagen_png('entrega.png'))
        self.assertIn(SIN_CONSTANCIA, error.exception.messages)
        self.assertFalse(EvidenciaComplementaria.objects.exists())


# -------------------------------------------------------- revisión y puntaje (S4)

@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class RevisionDelCierre(BaseCierrePorCobertura):
    """La revisión normal del Delegado decide el punto; nada se asigna solo."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.delegado)

    def decidir(self, actividad=None, **cambios):
        actividad = actividad or self.actividad
        actividad.refresh_from_db()
        datos = {'revision': actividad.revision_puntaje, 'tipo': 'ejecucion',
                 'beneficiario': 'otro', 'puntuar': 'si'}
        datos.update(cambios)
        return self.client.post(url_revision(actividad), datos)

    def test_la_evidencia_principal_aprobada_no_asigna_puntaje(self):
        self.assertIsNone(self.actividad.puntuar)
        self.assertEqual(
            Evidencia.objects.get(actividad=self.actividad).estado,
            Evidencia.Estado.PENDIENTE)
        self.assertFalse(self.puntuables().exists())

        Evidencia.objects.get(actividad=self.actividad).aprobar(self.delegado)
        self.actividad.refresh_from_db()

        self.assertIsNone(self.actividad.puntuar)
        self.assertFalse(self.puntuables().exists())

    def test_el_delegado_puntua_con_meta_propia_compatible(self):
        self.meta_personal()
        Evidencia.objects.get(actividad=self.actividad).aprobar(self.delegado)

        respuesta = self.decidir()

        self.assertEqual(respuesta.status_code, 302)
        self.actividad.refresh_from_db()
        self.assertTrue(self.actividad.puntuar)
        self.assertEqual(self.actividad.tipo_confirmado, 'ejecucion')
        self.assertEqual(self.actividad.beneficiario_confirmado, 'otro')
        self.assertTrue(self.puntuables().exists())

    def test_sin_meta_personal_la_decision_no_aporta(self):
        Evidencia.objects.get(actividad=self.actividad).aprobar(self.delegado)

        respuesta = self.decidir()

        self.assertEqual(respuesta.status_code, 302)
        self.actividad.refresh_from_db()
        self.assertTrue(self.actividad.puntuar)
        self.assertFalse(self.puntuables().exists())

    def test_la_actividad_comun_sigue_excluida(self):
        comun = self.crear_actividad_comun()
        Evidencia.objects.get(actividad=comun).aprobar(self.delegado)

        respuesta = self.decidir(comun)

        self.assertEqual(respuesta.status_code, 409)
        self.assertContains(respuesta, EXCLUIDA, status_code=409)
        comun.refresh_from_db()
        self.assertIsNone(comun.puntuar)


# ------------------------------------------------ adjunto privado y enlace (T5)

@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class AdjuntoDelCierre(BaseCierrePorCobertura):
    """El adjunto es opcional, del dueño, y no reemplaza la evidencia principal."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.funcionario)

    def adjuntar(self, actividad=None, descripcion='Comprobante de la entrega'):
        return self.client.post(
            url_adjunto(actividad or self.actividad),
            {'archivo': imagen_png('entrega.png'), 'descripcion': descripcion})

    def test_el_dueno_adjunta_la_evidencia_opcional(self):
        respuesta = self.adjuntar()

        self.assertEqual(respuesta.status_code, 302)
        extra = EvidenciaComplementaria.objects.get()
        self.assertEqual(extra.actividad, self.actividad)
        self.assertEqual(extra.subida_por, self.funcionario)
        self.assertEqual(extra.descripcion, 'Comprobante de la entrega')
        self.assertEqual(
            Evidencia.objects.get(actividad=self.actividad).estado,
            Evidencia.Estado.PENDIENTE)
        self.actividad.refresh_from_db()
        self.assertIsNone(self.actividad.puntuar)
        self.assertFalse(self.puntuables().exists())

    def test_el_enlace_del_dueno_aparece_en_mis_actividades(self):
        respuesta = self.client.get(URL_MIS_ACTIVIDADES)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, url_adjunto(self.actividad))

    def test_el_enlace_no_aparece_en_una_actividad_comun(self):
        comun = self.crear_actividad_comun()

        respuesta = self.client.get(URL_MIS_ACTIVIDADES)

        self.assertContains(respuesta, url_adjunto(self.actividad))
        self.assertNotContains(respuesta, url_adjunto(comun))

    def test_una_actividad_comun_no_tiene_la_pantalla(self):
        comun = self.crear_actividad_comun()

        self.assertEqual(self.client.get(url_adjunto(comun)).status_code, 404)
        self.assertEqual(self.adjuntar(comun).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())


@override_settings(BENEFICIOS_FLUJO_DELEGACION=False)
class SinInterruptor(BaseCierrePorCobertura):
    """Sin ``BENEFICIOS_FLUJO_DELEGACION`` ni el enlace ni la pantalla existen."""

    def test_el_enlace_y_la_pantalla_no_existen(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_MIS_ACTIVIDADES)

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, url_adjunto(self.actividad))
        self.assertEqual(
            self.client.get(url_adjunto(self.actividad)).status_code, 404)

    def test_la_busqueda_por_codigo_sigue_igual(self):
        """El listado conserva su filtro, sin el enlace del flujo apagado."""
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(
            URL_MIS_ACTIVIDADES, {'codigo': self.actividad.codigo.lower()})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.actividad.codigo)
        self.assertNotContains(respuesta, url_adjunto(self.actividad))


# ------------------------------------------------- camino anterior preservado

@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class CaminoAnterior(BaseCierrePorCobertura):
    """La constancia histórica por ``AsignacionCierre`` sigue reconocida."""

    def crear_cierre_historico(self):
        asignacion = AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        Inscripcion.objects.create(**self.datos_inscripcion(
            festividad=self.festividad, delegacion=self.delegacion,
            persona=Persona.objects.create(
                rut='11111111-1', nombre='Menor Histórico'),
            asignacion_cierre=asignacion, creado_por=self.funcionario,
            telefono='912345678'))
        return cierres.cerrar(asignacion, actor=self.delegado)

    def test_el_cierre_historico_sigue_siendo_constancia(self):
        historica = self.crear_cierre_historico()

        self.assertTrue(historica.es_constancia_de_cierre())
        self.assertTrue(Actividad.con_vinculo_cierre(
            Actividad.objects.filter(pk=historica.pk)).get()._cierre_vinculado)
        self.assertTrue(self.actividad.es_constancia_de_cierre())

    def test_la_revision_del_cierre_historico_sigue_puntuando(self):
        historica = self.crear_cierre_historico()
        self.meta_personal()
        Evidencia.objects.get(actividad=historica).aprobar(self.delegado)
        self.client.force_login(self.delegado)
        historica.refresh_from_db()

        respuesta = self.client.post(url_revision(historica), {
            'revision': historica.revision_puntaje, 'tipo': 'ejecucion',
            'beneficiario': 'otro', 'puntuar': 'si'})

        self.assertEqual(respuesta.status_code, 302)
        historica.refresh_from_db()
        self.assertTrue(historica.puntuar)
        self.assertTrue(self.puntuables(historica).exists())
