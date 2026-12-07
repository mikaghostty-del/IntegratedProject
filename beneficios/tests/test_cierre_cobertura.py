"""Cierre de inscripciones por cobertura y sus actividades por autor (S4-S6).

El Delegado cierra manualmente la inscripción de **su** cobertura (BEN-05). El
cierre es una sola escritura: crea el cierre, una ``actividades.Actividad`` con
constancia pendiente por cada Funcionario autor y el vínculo explícito entre
ambos. El ítem de cada actividad lo elige el Delegado al cerrar, uno por cargo
participante (S6): el cierre no comparte una bolsa por cargo ni infiere el ítem
de la meta del funcionario. Las altas directas de Administración, Coordinación y
Delegación quedan en el registro y en el cupo, pero no derivan actividad
(CA-05), y un cierre sin Funcionarios autores también se registra.

El cierre pide primero el bloqueo de la festividad —el mismo del alta por
cobertura (T3)— y después el de la cobertura. Con la festividad bloqueada lee los
autores y las inscripciones, comprueba la selección de ítems y escribe el cierre
y sus actividades en la misma transacción: un rechazo no deja cierre, actividad
ni constancia. Desde ese momento el alta por cobertura rechaza nuevas
inscripciones, también con el mismo bloqueo. Repetir el cierre no duplica
actividades y un cierre por cobertura solo lo registra el Delegado de su
delegación.

Las pruebas corren contra la base de pruebas SQLite en memoria y escriben la
constancia en un directorio temporal fuera del worktree; no abren ninguna base
local ni real.
"""

import json
import shutil
import tempfile
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404
from django.test import override_settings
from django.urls import reverse

from actividades.models import Actividad, Evidencia
from beneficios.cierre_cobertura import (AUTOR_NO_DISPONIBLE,
                                          CIERRE_YA_REGISTRADO,
                                          COBERTURA_AJENA,
                                          ITEM_NO_CORRESPONDE,
                                          SELECCION_NO_NECESARIA,
                                          SIN_ITEM_PARA_CARGO, cargos_participantes,
                                          cerrar, items_compatibles)
from beneficios.models import (COBERTURA_CERRADA, CierreCobertura,
                               CierreCoberturaFuncionario, CoberturaDelegacion,
                               HabilitacionCargo, Inscripcion)
from cuentas.validadores import Rol
from indicadores.models import Item, Periodo
from organizacion.models import Cargo, Persona, RegistroAuditoria

from .base import HOY, BaseBeneficios, crear_usuario

URL_CIERRE = reverse('beneficios:cierre_cobertura')
URL_LISTADO = reverse('beneficios:inscripcion_listado')
URL_CIERRES = reverse('beneficios:cierre_listado')


def url_cierre(cobertura):
    """Pantalla del cierre de una cobertura concreta."""
    return f'{URL_CIERRE}?cobertura={cobertura.pk}'


def rut(cuerpo):
    """RUT con dígito verificador válido, para no fijar una lista a mano."""
    suma = 0
    multiplicador = 2
    for digito in reversed(str(cuerpo)):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1
    resto = 11 - suma % 11
    verificador = '0' if resto == 11 else ('K' if resto == 10 else str(resto))
    return f'{cuerpo}-{verificador}'


class BaseCierreCobertura(BaseBeneficios):
    """La cobertura de la delegación A, sus ítems y los autores de las pruebas."""

    def setUp(self):
        super().setUp()
        # La constancia se escribe en un directorio temporal propio de cada
        # prueba, fuera del worktree, para poder comprobar qué archivos quedan.
        self.carpeta_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.carpeta_media, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=self.carpeta_media))

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.cobertura = CoberturaDelegacion.objects.create(
            festividad=cls.festividad, delegacion=cls.delegacion)
        cls.cobertura_b = CoberturaDelegacion.objects.create(
            festividad=cls.festividad, delegacion=cls.otra_delegacion)
        cls.otro_cargo = Cargo.objects.create(nombre='Otro cargo demo')
        cls.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.item_otro_cargo = Item.objects.create(
            nombre='Informes del cierre', cargo=cls.otro_cargo,
            delegacion=cls.delegacion)
        cls.item_otra_delegacion = Item.objects.create(
            nombre='Cierre de la delegación B', cargo=cls.cargo,
            delegacion=cls.otra_delegacion)
        cls.item_inactivo = Item.objects.create(
            nombre='Ítem retirado', cargo=cls.cargo,
            delegacion=cls.delegacion, activo=False)
        cls.companero = crear_usuario(
            'companero.cobertura@example.com', Rol.FUNCIONARIO,
            cls.delegacion, cls.cargo)
        cls.companero_otro_cargo = crear_usuario(
            'companero.otro.cargo@example.com', Rol.FUNCIONARIO,
            cls.delegacion, cls.otro_cargo)
        # Los cargos habilitados alcanzan a los Funcionarios activos de la
        # delegación, así que las altas de la prueba pasan la membresía de T3.
        HabilitacionCargo.objects.create(cobertura=cls.cobertura, cargo=cls.cargo)
        HabilitacionCargo.objects.create(
            cobertura=cls.cobertura, cargo=cls.otro_cargo)
        # El cierre genera actividades revisables: el período abierto es el de
        # la fecha del cierre, como en el flujo normal de actividades.
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre demo', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)
        cls._rut_actual = 15000000

    def siguiente_rut(self):
        self._rut_actual += 1
        return rut(self._rut_actual)

    def inscribir(self, autor, cobertura=None, rut_menor=None):
        """Inscripción del flujo nuevo: la cobertura decide festividad y delegación."""
        cobertura = cobertura or self.cobertura
        persona = Persona.objects.create(
            rut=rut_menor or self.siguiente_rut(), nombre='Menor Demo')
        return Inscripcion.objects.create(**self.datos_inscripcion(
            festividad=cobertura.festividad, delegacion=cobertura.delegacion,
            persona=persona, cobertura=cobertura, creado_por=autor))

    def cerrar(self, items=None, actor=None, cobertura=None):
        return cerrar(cobertura or self.cobertura, actor=actor or self.delegado,
                      items=items if items is not None else {})

    def archivos_media(self):
        """Nombres de archivo que quedaron en el MEDIA_ROOT de la prueba."""
        import os

        nombres = []
        for carpeta, _, archivos in os.walk(self.carpeta_media):
            for archivo in archivos:
                nombres.append(os.path.join(carpeta, archivo))
        return nombres


# --------------------------------------------------------------- modelo y vínculos

class ModeloDelCierreTests(BaseCierreCobertura):
    """Una cobertura se cierra una vez y cada autor queda vinculado a su actividad."""

    def test_un_cierre_por_cobertura(self):
        CierreCobertura.objects.create(
            cobertura=self.cobertura, cerrado_por=self.delegado)

        with self.assertRaises(ValidationError):
            CierreCobertura.objects.create(
                cobertura=self.cobertura, cerrado_por=self.delegado)
        self.assertEqual(CierreCobertura.objects.count(), 1)

    def test_las_relaciones_publicadas_permiten_llegar_al_cierre(self):
        """Nombres exactos que el adaptador de puntaje de Actividades consumirá."""
        self.inscribir(self.funcionario)
        self.cerrar({self.cargo.pk: self.item.pk})

        actividad = Actividad.objects.get()
        fila = actividad.cierre_cobertura_funcionario
        self.assertEqual(fila.funcionario, self.funcionario)
        self.assertEqual(fila.item, self.item)
        self.assertEqual(fila.cierre, self.cobertura.cierre_cobertura)
        self.assertEqual(fila.cierre.cobertura, self.cobertura)
        self.assertEqual(
            CierreCoberturaFuncionario.objects.get(funcionario=self.funcionario),
            fila)


# -------------------------------------------------------------- servicio de cierre

class CierreDelServicioTests(BaseCierreCobertura):
    """S4 y CA-05: una actividad por Funcionario autor y ninguna por alta directa."""

    def test_un_actividad_por_funcionario_aunque_registre_varios_menores(self):
        self.inscribir(self.funcionario)
        self.inscribir(self.funcionario)
        self.inscribir(self.companero)

        cierre = self.cerrar({
            self.cargo.pk: self.item.pk,
        })

        self.assertEqual(CierreCobertura.objects.get(), cierre)
        self.assertEqual(cierre.cerrado_por, self.delegado)
        self.assertIsNotNone(cierre.cerrado_en)
        actividades = list(Actividad.objects.order_by('funcionario_id'))
        self.assertEqual(len(actividades), 2)
        self.assertEqual(
            {actividad.funcionario_id for actividad in actividades},
            {self.funcionario.pk, self.companero.pk})
        for actividad in actividades:
            self.assertEqual(actividad.item, self.item)
            self.assertEqual(actividad.fecha, HOY)
            self.assertEqual(actividad.origen, Actividad.Origen.BENEFICIO)
            self.assertIn('Inscripciones registradas: 3', actividad.descripcion)
            self.assertNotIn('Menor Demo', actividad.descripcion)
            evidencia = Evidencia.objects.get(actividad=actividad)
            self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
            self.assertIsNone(evidencia.validador_id)
            self.assertIn('Inscripciones registradas: 3', evidencia.observacion)
            self.assertFalse(evidencia.archivo.name.endswith('/'))
            self.assertTrue(evidencia.archivo.storage.exists(evidencia.archivo.name))
        self.assertEqual(cierre.funcionarios.count(), 2)

    def test_las_altas_directas_no_derivan_actividad(self):
        self.inscribir(self.delegado)
        self.inscribir(self.coordinador)

        cierre = self.cerrar()

        self.assertEqual(CierreCobertura.objects.get(), cierre)
        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(Evidencia.objects.exists())
        self.assertFalse(cierre.funcionarios.exists())
        self.assertEqual(cierre.funcionarios.count(), 0)

    def test_un_cierre_sin_inscripciones_se_registra_sin_actividades(self):
        self.periodo.delete()

        cierre = self.cerrar()

        self.assertEqual(CierreCobertura.objects.get(), cierre)
        self.assertFalse(Actividad.objects.exists())
        self.assertEqual(self.archivos_media(), [])

    def test_el_delegado_elige_un_item_por_cargo_participante(self):
        self.inscribir(self.funcionario)
        self.inscribir(self.companero_otro_cargo)

        with self.assertRaisesMessage(ValidationError, SIN_ITEM_PARA_CARGO):
            self.cerrar({self.cargo.pk: self.item.pk})
        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())

        cierre = self.cerrar({
            self.cargo.pk: self.item.pk,
            self.otro_cargo.pk: self.item_otro_cargo.pk,
        })

        items_por_autor = {
            fila.funcionario_id: fila.item_id
            for fila in cierre.funcionarios.all()
        }
        self.assertEqual(items_por_autor, {
            self.funcionario.pk: self.item.pk,
            self.companero_otro_cargo.pk: self.item_otro_cargo.pk,
        })
        self.assertEqual(
            sorted(Actividad.objects.values_list('item_id', flat=True)),
            sorted([self.item.pk, self.item_otro_cargo.pk]))

    def test_el_item_elegido_debe_ser_del_cargo_y_la_delegacion_de_la_cobertura(self):
        self.inscribir(self.funcionario)

        for item in (self.item_otro_cargo, self.item_otra_delegacion,
                     self.item_inactivo):
            with self.subTest(item=item.nombre):
                with self.assertRaisesMessage(ValidationError, ITEM_NO_CORRESPONDE):
                    self.cerrar({self.cargo.pk: item.pk})
                self.assertFalse(CierreCobertura.objects.exists())
                self.assertFalse(Actividad.objects.exists())
                self.assertEqual(self.archivos_media(), [])

    def test_no_se_acepta_un_item_para_un_cargo_sin_participantes(self):
        self.inscribir(self.funcionario)

        with self.assertRaisesMessage(ValidationError, SELECCION_NO_NECESARIA):
            self.cerrar({
                self.cargo.pk: self.item.pk,
                self.otro_cargo.pk: self.item_otro_cargo.pk,
            })
        self.assertFalse(CierreCobertura.objects.exists())

    def test_no_se_cierra_si_un_autor_no_puede_tener_su_actividad(self):
        self.inscribir(self.companero)
        self.companero.is_active = False
        self.companero.save(update_fields=['is_active'])

        with self.assertRaisesMessage(ValidationError, AUTOR_NO_DISPONIBLE):
            self.cerrar({self.cargo.pk: self.item.pk})

        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(Evidencia.objects.exists())
        self.assertEqual(self.archivos_media(), [])

    def test_no_se_cierra_si_un_autor_fue_trasladado_de_delegacion(self):
        self.inscribir(self.companero)
        self.companero.delegacion = self.otra_delegacion
        self.companero.save(update_fields=['delegacion'])

        with self.assertRaisesMessage(ValidationError, AUTOR_NO_DISPONIBLE):
            self.cerrar({self.cargo.pk: self.item.pk})

        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())

    def test_un_autor_que_dejo_de_ser_funcionario_rechaza_el_cierre(self):
        # La constancia del alta dice Funcionario: su trabajo ya no se puede
        # convertir en actividad y el cierre no debe inventarla ni omitirla.
        self.inscribir(self.companero)
        self.companero.rol = Rol.DELEGADO
        self.companero.save(update_fields=['rol'])

        with self.assertRaisesMessage(ValidationError, AUTOR_NO_DISPONIBLE):
            self.cerrar()

        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())

    def test_un_alta_administrativa_que_ahora_es_funcionario_no_recibe_actividad(self):
        # La constancia dice Delegado aunque hoy tenga rol Funcionario: la alta
        # fue directa y no puede convertirse en crédito de Funcionario.
        self.inscribir(self.delegado)
        self.delegado.rol = Rol.FUNCIONARIO
        self.delegado.cargo = self.cargo
        self.delegado.save(update_fields=['rol', 'cargo'])
        otro_delegado = crear_usuario(
            'otro.delegado.a@example.com', Rol.DELEGADO, self.delegacion)

        cierre = self.cerrar(actor=otro_delegado)

        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(cierre.funcionarios.exists())

    def test_la_inscripcion_guarda_el_rol_con_el_que_se_registro(self):
        del_funcionario = self.inscribir(self.funcionario)
        del_delegado = self.inscribir(self.delegado)

        self.assertEqual(del_funcionario.autor_rol, Rol.FUNCIONARIO)
        self.assertEqual(del_delegado.autor_rol, Rol.DELEGADO)

    def test_una_fila_historica_sin_rol_guardado_usa_el_rol_actual(self):
        # Preservación: lo registrado antes de T4 no tiene constancia de rol y el
        # cierre no puede inferirla; se usa el rol vigente, como hasta ahora.
        inscripcion = self.inscribir(self.funcionario)
        Inscripcion.objects.filter(pk=inscripcion.pk).update(autor_rol='')

        self.cerrar({self.cargo.pk: self.item.pk})

        self.assertEqual(Actividad.objects.get().funcionario, self.funcionario)

    def test_no_se_cierra_dos_veces(self):
        self.inscribir(self.funcionario)
        cierre = self.cerrar({self.cargo.pk: self.item.pk})

        with self.assertRaisesMessage(ValidationError, CIERRE_YA_REGISTRADO):
            self.cerrar({self.cargo.pk: self.item.pk})

        self.assertEqual(CierreCobertura.objects.get(), cierre)
        self.assertEqual(Actividad.objects.count(), 1)
        self.assertEqual(Evidencia.objects.count(), 1)

    def test_solo_el_delegado_activo_de_la_delegacion_cierra(self):
        inactivo = crear_usuario(
            'delegado.inactivo@example.com', Rol.DELEGADO, self.delegacion)
        inactivo.is_active = False
        inactivo.save(update_fields=['is_active'])

        for actor in (self.funcionario, self.coordinador, self.administrador,
                      self.delegado_b, inactivo):
            with self.subTest(actor=actor.email):
                with self.assertRaises(PermissionDenied):
                    self.cerrar(actor=actor)
        self.assertFalse(CierreCobertura.objects.exists())

    def test_la_cobertura_inexistente_es_404(self):
        with self.assertRaises(Http404):
            cerrar(CoberturaDelegacion(pk=999999), actor=self.delegado, items={})

    def test_no_se_cierra_una_cobertura_de_otra_delegacion(self):
        with self.assertRaisesMessage(PermissionDenied, COBERTURA_AJENA):
            self.cerrar(actor=self.delegado, cobertura=self.cobertura_b)
        self.assertFalse(CierreCobertura.objects.exists())

    def test_el_cierre_bloquea_las_altas_posteriores_de_la_cobertura(self):
        self.cerrar()

        with self.assertRaisesMessage(ValidationError, COBERTURA_CERRADA):
            with transaction.atomic():
                self.inscribir(self.companero)

        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_el_cierre_no_bloquea_las_altas_historicas_sin_cobertura(self):
        self.cerrar()

        inscripcion = Inscripcion.objects.create(**self.datos_inscripcion(
            creado_por=self.delegado))

        self.assertIsNone(inscripcion.cobertura_id)
        self.assertTrue(Inscripcion.objects.filter(pk=inscripcion.pk).exists())

    def test_el_cierre_se_audita_sin_datos_del_menor(self):
        inscripcion = self.inscribir(self.funcionario)

        self.cerrar({self.cargo.pk: self.item.pk})

        auditoria = RegistroAuditoria.objects.get(modelo='cierrecobertura')
        self.assertEqual(auditoria.actor, self.delegado)
        self.assertEqual(auditoria.accion, RegistroAuditoria.Accion.CREACION)
        self.assertEqual(auditoria.detalle['cobertura'], self.cobertura.pk)
        self.assertEqual(auditoria.detalle['funcionarios'],
                         [self.funcionario.pk])
        self.assertEqual(auditoria.detalle['inscripciones'], 1)
        detalle = json.dumps(auditoria.detalle)
        self.assertNotIn('Menor Demo', detalle)
        self.assertNotIn('@', detalle)
        self.assertNotIn(inscripcion.persona.rut, detalle)

    def test_las_consultas_de_la_pantalla_solo_ofrecen_lo_compatible(self):
        self.inscribir(self.companero_otro_cargo)

        self.assertEqual(cargos_participantes(self.cobertura), [self.otro_cargo])
        self.assertEqual(
            list(items_compatibles(self.cobertura, self.otro_cargo)),
            [self.item_otro_cargo])
        self.assertEqual(
            list(items_compatibles(self.cobertura, self.cargo)), [self.item])


# ------------------------------------------------------------------------ pantalla
@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class PantallaDelCierreTests(BaseCierreCobertura):

    def test_solo_el_delegado_entra(self):
        for actor in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                self.assertEqual(self.client.get(url_cierre(self.cobertura)).status_code,
                                 403)
                self.assertEqual(self.client.post(
                    URL_CIERRE, {'cobertura': self.cobertura.pk}).status_code, 403)
        self.assertFalse(CierreCobertura.objects.exists())

    def test_el_delegado_ve_un_item_por_cargo_participante(self):
        self.inscribir(self.funcionario)
        self.inscribir(self.companero_otro_cargo)
        self.client.force_login(self.delegado)

        contenido = self.client.get(url_cierre(self.cobertura)).content.decode()

        for cargo in (self.cargo, self.otro_cargo):
            self.assertIn(f'name="item_{cargo.pk}"', contenido)
            self.assertIn(cargo.nombre, contenido)
        self.assertIn(f'name="cobertura" value="{self.cobertura.pk}"', contenido)
        self.assertIn(self.item.nombre, contenido)
        self.assertIn(self.item_otro_cargo.nombre, contenido)
        # El ítem ajeno nunca es una opción de la pantalla.
        self.assertNotIn(self.item_otro_cargo.nombre,
                         contenido.split(f'name="item_{self.cargo.pk}"')[1]
                         .split('</select>')[0])
        self.assertIn(self.funcionario.get_full_name(), contenido)
        self.assertIn(self.companero_otro_cargo.get_full_name(), contenido)

    def test_el_delegado_cierra_desde_la_pantalla(self):
        self.inscribir(self.funcionario)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRE, {
            'cobertura': self.cobertura.pk,
            f'item_{self.cargo.pk}': self.item.pk,
        })

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_cierre(self.cobertura))
        self.assertEqual(CierreCobertura.objects.count(), 1)
        self.assertEqual(Actividad.objects.count(), 1)

    def test_no_se_cierra_una_cobertura_ajena_por_post(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRE, {
            'cobertura': self.cobertura_b.pk})

        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(CierreCobertura.objects.exists())

    def test_la_pantalla_rechaza_un_item_incompatible_sin_cerrar(self):
        self.inscribir(self.funcionario)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRE, {
            'cobertura': self.cobertura.pk,
            f'item_{self.cargo.pk}': self.item_otro_cargo.pk,
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())

    def test_la_pantalla_exige_un_item_por_cada_cargo_participante(self):
        self.inscribir(self.funcionario)
        self.inscribir(self.companero_otro_cargo)
        self.client.force_login(self.delegado)

        respuesta = self.client.post(URL_CIERRE, {
            'cobertura': self.cobertura.pk,
            f'item_{self.cargo.pk}': self.item.pk,
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertFalse(CierreCobertura.objects.exists())

    def test_la_pantalla_sin_cobertura_ofrece_las_de_su_delegacion(self):
        self.client.force_login(self.delegado)

        contenido = self.client.get(URL_CIERRE).content.decode()

        self.assertIn(str(self.festividad), contenido)
        self.assertNotIn(self.cobertura_b.delegacion.nombre, contenido)

    def test_el_cierre_usa_la_cabecera_de_beneficios(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_cierre(self.cobertura))

        self.assertContains(respuesta, 'class="beneficios-hero"')
        self.assertContains(respuesta, 'class="beneficios-hero-acciones"')
        self.assertContains(respuesta, 'beneficios/beneficios.css')
        self.assertContains(respuesta, 'Cierre de inscripciones')
        self.assertContains(respuesta, f'href="{URL_LISTADO}"')
        self.assertContains(respuesta, f'href="{reverse("beneficios:habilitaciones")}"')

    def test_la_pantalla_cerrada_muestra_el_resumen_y_no_ofrece_cerrar(self):
        self.inscribir(self.funcionario)
        cierre = self.cerrar({self.cargo.pk: self.item.pk})
        self.client.force_login(self.delegado)

        contenido = self.client.get(url_cierre(self.cobertura)).content.decode()

        self.assertNotIn('name="item_', contenido)
        actividad = cierre.funcionarios.get().actividad
        self.assertIn(actividad.codigo, contenido)
        self.assertIn('Cierre registrado', contenido)

    def test_el_listado_ofrece_el_cierre_por_cobertura_solo_al_delegado(self):
        self.client.force_login(self.delegado)
        contenido = self.client.get(URL_LISTADO).content.decode()
        self.assertEqual(contenido.count(f'href="{URL_CIERRE}"'), 1)
        self.assertNotIn(f'href="{URL_CIERRES}"', contenido)

        self.client.force_login(self.funcionario)
        contenido = self.client.get(URL_LISTADO).content.decode()
        self.assertNotIn(URL_CIERRE, contenido)

    # --- comportamiento anterior que el cambio no debe alterar (PRESERVE) ---

    def test_el_listado_conserva_el_enlace_historico_de_cierre(self):
        self.client.force_login(self.funcionario)

        contenido = self.client.get(URL_LISTADO).content.decode()

        self.assertIn(reverse('beneficios:cierre_listado'), contenido)

    def test_la_pantalla_de_asignaciones_historicas_sigue_disponible(self):
        self.client.force_login(self.delegado)

        self.assertEqual(self.client.get(URL_CIERRES).status_code, 200)

    def test_el_alta_por_cobertura_sigue_igual_mientras_esta_abierta(self):
        inscripcion = self.inscribir(self.funcionario)

        self.assertEqual(inscripcion.cobertura, self.cobertura)
        self.assertFalse(CierreCobertura.objects.exists())
        self.assertFalse(Actividad.objects.exists())


@override_settings(BENEFICIOS_FLUJO_DELEGACION=False)
class CierreSinFlujoTests(BaseCierreCobertura):
    """Apagado el interruptor, el cierre por cobertura no existe y todo sigue igual."""

    def test_la_pantalla_no_existe(self):
        self.client.force_login(self.delegado)

        self.assertEqual(self.client.get(URL_CIERRE).status_code, 404)
        self.assertEqual(self.client.post(
            URL_CIERRE, {'cobertura': self.cobertura.pk}).status_code, 404)

    def test_las_pantallas_historicas_siguen_disponibles(self):
        self.client.force_login(self.delegado)

        self.assertEqual(self.client.get(URL_CIERRES).status_code, 200)
        contenido = self.client.get(URL_LISTADO).content.decode()
        self.assertNotIn(URL_CIERRE, contenido)
        self.assertEqual(contenido.count(f'href="{URL_CIERRES}"'), 1)
