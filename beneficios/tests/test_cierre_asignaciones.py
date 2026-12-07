"""Asignación de cierre: la crea el Delegado y el Funcionario carga los menores (S1, S2, S4).

El Delegado crea **una** asignación de cierre por festividad con el cargo como
plantilla, un Funcionario individual y el ítem compatible (S1). El Funcionario
asignado registra a los menores solo bajo su asignación abierta: el alta directa
de Administración, Coordinación y Delegación no cambia y una asignación ajena,
cerrada o un identificador forjado no escriben nada. La ventana, el cupo y el
duplicado por RUT siguen siendo los del alta de siempre, porque el alta del
asignado pasa por el mismo modelo.
"""

import shutil
import tempfile
from datetime import date, timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from beneficios import cierres
from beneficios.models import AsignacionCierre, Festividad, Inscripcion
from cuentas.validadores import Rol
from indicadores.models import Item, Periodo
from organizacion.models import Cargo, Persona

from .base import BaseBeneficios, crear_usuario

URL_CIERRES = reverse('beneficios:cierre_listado')
URL_ALTA = reverse('beneficios:inscripcion_crear')
URL_LISTADO = reverse('beneficios:inscripcion_listado')


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_cerrar(asignacion):
    return reverse('beneficios:cierre_cerrar', args=[asignacion.pk])


class BaseCierre(BaseBeneficios):
    """Además del escenario de beneficios: ítems compatibles y un segundo Funcionario."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # El cierre genera la constancia de la evidencia: fuera del worktree.
        carpeta = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=carpeta))

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.otro_cargo = Cargo.objects.create(nombre='Otro cargo demo')
        cls.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.item_otro_cargo = Item.objects.create(
            nombre='Informes del cierre', cargo=cls.otro_cargo,
            delegacion=cls.delegacion)
        cls.item_otra_delegacion = Item.objects.create(
            nombre='Cierre en la delegación B', cargo=cls.cargo,
            delegacion=cls.otra_delegacion)
        cls.item_inactivo = Item.objects.create(
            nombre='Ítem retirado', cargo=cls.cargo, delegacion=cls.delegacion,
            activo=False)
        cls.companero = crear_usuario(
            'companero.cierre@example.com', Rol.FUNCIONARIO, cls.delegacion,
            cls.cargo)
        # El cierre exige un período de evaluación abierto que contenga su fecha
        # (T4-A); las pruebas de cierre lo tienen, como en producción.
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre demo', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)

    def crear_cierre(self, **cambios):
        datos = dict(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        datos.update(cambios)
        return AsignacionCierre.objects.create(**datos)

    def datos_cierre(self, **cambios):
        """POST del Delegado para crear la asignación."""
        datos = dict(
            festividad=self.festividad.pk, cargo=self.cargo.pk,
            funcionario=self.funcionario.pk, item=self.item.pk)
        datos.update(cambios)
        return datos

    def datos_alta_cierre(self, asignacion, **cambios):
        """POST del Funcionario: festividad y delegación salen de su asignación."""
        datos = self.datos_alta()
        datos.pop('festividad')
        datos.pop('delegacion')
        datos['cierre'] = asignacion.pk
        datos.update(cambios)
        return datos


class CreacionDeLaAsignacionTests(BaseCierre):
    """S1: el Delegado crea la asignación con cargo plantilla y persona individual."""

    def test_el_delegado_crea_la_asignacion_con_cargo_y_funcionario(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRES, self.datos_cierre())

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], URL_CIERRES)
        asignacion = AsignacionCierre.objects.get()
        self.assertEqual(asignacion.festividad, self.festividad)
        self.assertEqual(asignacion.delegacion, self.delegacion)
        self.assertEqual(asignacion.cargo, self.cargo)
        self.assertEqual(asignacion.funcionario, self.funcionario)
        self.assertEqual(asignacion.item, self.item)
        self.assertEqual(asignacion.creada_por, self.delegado)
        self.assertTrue(asignacion.esta_abierta())
        self.assertIsNone(asignacion.actividad_id)

    def test_el_cierre_no_admite_un_cargo_sin_persona(self):
        # S1: el cargo es plantilla y filtro; el trabajo y el crédito son de una
        # persona. El esquema no permite una asignación sin Funcionario.
        campo = AsignacionCierre._meta.get_field('funcionario')
        self.assertFalse(campo.null)
        self.assertFalse(campo.blank)

    def test_no_se_crea_para_un_funcionario_de_otra_delegacion(self):
        ajeno = crear_usuario(
            'ajeno.cierre@example.com', Rol.FUNCIONARIO, self.otra_delegacion,
            self.cargo)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRES, self.datos_cierre(
            funcionario=ajeno.pk))

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertFalse(AsignacionCierre.objects.exists())

    def test_el_cargo_de_la_asignacion_debe_ser_el_del_funcionario(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRES, self.datos_cierre(
            cargo=self.otro_cargo.pk))

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertFalse(AsignacionCierre.objects.exists())

    def test_el_item_debe_corresponder_al_cargo_la_delegacion_y_estar_activo(self):
        self.client.force_login(self.delegado)

        for item in (self.item_otro_cargo, self.item_otra_delegacion,
                     self.item_inactivo):
            with self.subTest(item=item.nombre):
                respuesta = self.client.post(URL_CIERRES, self.datos_cierre(
                    item=item.pk))
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context['form'].errors)
                self.assertFalse(AsignacionCierre.objects.exists())

    def test_solo_el_delegado_crea_asignaciones(self):
        for actor in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.post(URL_CIERRES, self.datos_cierre())
                self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(AsignacionCierre.objects.exists())

    def test_el_delegado_de_otra_delegacion_no_ve_ni_cierra_la_asignacion(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.delegado_b)

        contenido = self.client.get(URL_CIERRES).content.decode()
        respuesta = self.client.post(url_cerrar(asignacion))

        self.assertNotIn(self.funcionario.get_full_name(), contenido)
        self.assertEqual(respuesta.status_code, 403)
        self.assertIsNone(
            AsignacionCierre.objects.get(pk=asignacion.pk).actividad_id)

    def test_no_se_duplica_la_asignacion_del_mismo_funcionario_en_la_festividad(self):
        self.crear_cierre()

        with self.assertRaisesMessage(
                ValidationError, 'Ya existe una asignación de cierre'):
            self.crear_cierre()

        self.assertEqual(AsignacionCierre.objects.count(), 1)


class AltaDelFuncionarioTests(BaseCierre):
    """S1 y S2: el asignado registra a los menores bajo su asignación abierta."""

    def test_sin_asignacion_abierta_el_funcionario_no_inscribe(self):
        self.client.force_login(self.funcionario)

        self.assertEqual(self.client.get(URL_ALTA).status_code, 403)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())

        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_el_funcionario_con_asignacion_abierta_registra_al_menor_bajo_su_cierre(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.funcionario)

        respuesta = self.client.post(URL_ALTA, self.datos_alta_cierre(asignacion))

        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.asignacion_cierre, asignacion)
        self.assertEqual(inscripcion.festividad, self.festividad)
        self.assertEqual(inscripcion.delegacion, self.delegacion)
        self.assertEqual(inscripcion.creado_por, self.funcionario)
        self.assertIsNone(inscripcion.funcionario_asignado_id)
        self.assertEqual(list(asignacion.inscripciones.all()), [inscripcion])

    def test_el_formulario_del_funcionario_ofrece_su_asignacion_abierta(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_ALTA)

        contenido = respuesta.content.decode()
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('name="cierre"', contenido)
        self.assertNotIn('name="festividad"', contenido)
        self.assertNotIn('name="delegacion"', contenido)
        self.assertEqual(
            list(respuesta.context['form'].fields['cierre'].queryset),
            [asignacion])

    def test_no_se_acepta_una_asignacion_ajena_por_url_directa(self):
        self.crear_cierre()
        ajena = self.crear_cierre(funcionario=self.companero)
        self.client.force_login(self.funcionario)

        respuesta = self.client.post(URL_ALTA, self.datos_alta_cierre(
            ajena, rut='11111111-1', nombre='Menor Ajeno'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('cierre', respuesta.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())

    def test_no_se_acepta_el_alta_sin_elegir_la_asignacion(self):
        self.crear_cierre()
        self.client.force_login(self.funcionario)
        datos = self.datos_alta()
        datos.pop('festividad')
        datos.pop('delegacion')

        respuesta = self.client.post(URL_ALTA, datos)

        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('cierre', respuesta.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_cierre_registrado_no_admite_inscripciones_nuevas(self):
        asignacion = self.crear_cierre()
        cierres.cerrar(asignacion, actor=self.delegado)

        with self.assertRaisesMessage(
                ValidationError, cierres.CIERRE_NO_DISPONIBLE):
            Inscripcion.objects.create(**self.datos_inscripcion(
                persona=self.crear_persona(), asignacion_cierre=asignacion,
                creado_por=self.funcionario))

        self.assertFalse(Inscripcion.objects.exists())

    def test_la_ventana_sigue_rigiendo_el_alta_del_funcionario(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.funcionario)
        fuera = self.festividad.cierre_inscripcion + timedelta(days=1)

        with patch('django.utils.timezone.localdate', return_value=fuera):
            respuesta = self.client.post(
                URL_ALTA, self.datos_alta_cierre(asignacion))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'fuera de la ventana de la festividad')
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_cupo_de_la_festividad_sigue_rigiendo_el_alta_del_funcionario(self):
        asignacion = self.crear_cierre()
        Festividad.objects.filter(pk=self.festividad.pk).update(cupo=1)
        self.client.force_login(self.funcionario)

        primero = self.client.post(URL_ALTA, self.datos_alta_cierre(asignacion))
        segundo = self.client.post(URL_ALTA, self.datos_alta_cierre(
            asignacion, rut='11111111-1', nombre='Otro Menor'))

        self.assertEqual(primero.status_code, 302)
        self.assertEqual(segundo.status_code, 200)
        self.assertContains(segundo, 'alcanzó su cupo')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_el_rut_duplicado_sigue_rechazado_en_el_alta_del_funcionario(self):
        asignacion = self.crear_cierre()
        self.client.force_login(self.funcionario)

        primero = self.client.post(URL_ALTA, self.datos_alta_cierre(asignacion))
        segundo = self.client.post(URL_ALTA, self.datos_alta_cierre(asignacion))

        self.assertEqual(primero.status_code, 302)
        self.assertEqual(segundo.status_code, 200)
        self.assertContains(segundo, 'RUT ya ingresado')
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)


class AlcanceDelFuncionarioTests(BaseCierre):
    """S2: el asignado ve lo que cargó y las reglas de la fila no cambian."""

    def inscribir(self, asignacion, rut, nombre, creador):
        return Inscripcion.objects.create(**self.datos_inscripcion(
            persona=self.crear_persona(rut, nombre), asignacion_cierre=asignacion,
            creado_por=creador))

    def test_el_funcionario_ve_solo_lo_que_registro_bajo_su_cierre(self):
        propia = self.crear_cierre()
        ajena = self.crear_cierre(funcionario=self.companero)
        suya = self.inscribir(propia, '12345678-5', 'Menor Suyo', self.funcionario)
        de_otro = self.inscribir(ajena, '11111111-1', 'Menor De Otro', self.companero)
        sin_cierre = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Directo'))
        self.client.force_login(self.funcionario)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertIn(suya.codigo, contenido)
        self.assertNotIn(de_otro.codigo, contenido)
        self.assertNotIn(sin_cierre.codigo, contenido)
        self.assertEqual(self.client.get(url_detalle(suya)).status_code, 200)
        self.assertEqual(self.client.get(url_detalle(de_otro)).status_code, 403)

    def test_la_carga_bajo_el_cierre_no_cambia_quien_valida_y_entrega(self):
        # Las reglas de la fila se conservan: validar y entregar siguen siendo del
        # Delegado o del Funcionario **asignado**, no de quien solo la registró.
        asignacion = self.crear_cierre()
        inscripcion = self.inscribir(
            asignacion, '12345678-5', 'Menor Suyo', self.funcionario)
        self.client.force_login(self.funcionario)

        respuesta = self.client.post(
            reverse('beneficios:inscripcion_validar', args=[inscripcion.pk]))

        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado,
            Inscripcion.Estado.INSCRITA)

    def test_el_delegado_sigue_validando_y_entregando_lo_cargado_bajo_el_cierre(self):
        asignacion = self.crear_cierre()
        inscripcion = self.inscribir(
            asignacion, '12345678-5', 'Menor Suyo', self.funcionario)
        self.client.force_login(self.delegado)

        validar = self.client.post(
            reverse('beneficios:inscripcion_validar', args=[inscripcion.pk]))
        entregar = self.client.post(
            reverse('beneficios:inscripcion_entregar', args=[inscripcion.pk]))

        self.assertEqual(validar.status_code, 302)
        self.assertEqual(entregar.status_code, 302)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_por, self.delegado)
        self.assertEqual(guardada.asignacion_cierre_id, asignacion.pk)


class AltaDirectaPreservadaTests(BaseCierre):
    """PRESERVE: Administración, Coordinación y Delegación siguen inscribiendo directo."""

    def test_los_roles_de_alta_directa_crean_sin_asignacion_de_cierre(self):
        casos = (
            (self.delegado, self.delegacion, self.agrupacion, '12345678-5'),
            (self.administrador, self.delegacion, self.agrupacion, '11111111-1'),
            (self.coordinador, self.otra_delegacion, self.agrupacion_b,
             '22222222-2'),
        )
        for actor, delegacion, agrupacion, rut in casos:
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.post(URL_ALTA, self.datos_alta(
                    delegacion=delegacion.pk, agrupacion=agrupacion.pk,
                    rut=rut))

                self.assertEqual(respuesta.status_code, 302)

        self.assertEqual(Inscripcion.objects.count(), 3)
        self.assertFalse(
            Inscripcion.objects.exclude(asignacion_cierre=None).exists())
