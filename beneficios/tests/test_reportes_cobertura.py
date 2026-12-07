"""Reporte de inscripciones de un beneficio con cobertura (T8, S4-S5).

Con ``BENEFICIOS_FLUJO_DELEGACION`` encendido y un beneficio que declara
cobertura, el reporte informa **inscripciones**: inscritos y anuladas por
delegación, el cierre de cada cobertura y las constancias que generó. Validar y
entregar el beneficio son tareas del Funcionario fuera del SGR (S5), así que la
pantalla no presenta cifras de entrega: ni indicador, ni columna, ni pendientes.
Una inscripción registrada por cobertura no se cuenta como pendiente de entrega.

Apagado el interruptor —y en un beneficio histórico sin cobertura— el reporte
conserva sus cinco contadores y sus etiquetas de siempre: la cobertura no se
infiere y lo ya registrado no se reclasifica. Las pruebas recorren la pantalla
pública del reporte y comparan cada cifra con los registros filtrados por el
mismo criterio; el reporte de un beneficio histórico sin cobertura se comprueba
sobre ``reportes.construir`` porque el filtro acotado del flujo no lo ofrece.

Corre contra la base de pruebas SQLite en memoria. El cierre de la prueba escribe
su constancia en un directorio temporal fuera del worktree.
"""

import shutil
import tempfile
from datetime import date
from urllib.parse import urlencode

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from beneficios import reportes
from beneficios.cierre_cobertura import cerrar
from beneficios.duplicados import registrar_intento
from beneficios.models import (CoberturaDelegacion, HabilitacionCargo, Inscripcion)
from cuentas.validadores import Rol
from indicadores.models import Item, Periodo

from .base import BaseBeneficios, crear_usuario

URL_REPORTE = reverse('beneficios:reporte')
URL_LISTADO = reverse('beneficios:inscripcion_listado')

Estado = Inscripcion.Estado

#: Etiquetas de entrega que el reporte histórico conserva y el nuevo no ofrece.
ETIQUETAS_DE_ENTREGA = ('Entregados', 'Pendientes de entrega', 'Validados',
                        'Avance entrega', 'Tasa de entrega')


def url_reporte(**parametros):
    consulta = urlencode(parametros)
    return f'{URL_REPORTE}?{consulta}' if consulta else URL_REPORTE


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


class BaseReporteCobertura(BaseBeneficios):
    """Un beneficio cubierto por las dos delegaciones y sus inscripciones nuevas.

    Cada inscripción se vincula explícitamente con la cobertura, como en el alta
    del flujo: una en la delegación B y tres en la A, una de ellas anulada.
    """

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.cobertura = CoberturaDelegacion.objects.create(
            festividad=cls.festividad, delegacion=cls.delegacion)
        cls.cobertura_b = CoberturaDelegacion.objects.create(
            festividad=cls.festividad, delegacion=cls.otra_delegacion)
        # Habilitar el cargo alcanza a sus Funcionarios activos de la delegación,
        # así que las altas nuevas de la prueba pasan la membresía de T3.
        HabilitacionCargo.objects.create(cobertura=cls.cobertura, cargo=cls.cargo)
        HabilitacionCargo.objects.create(
            cobertura=cls.cobertura_b, cargo=cls.cargo)
        cls.funcionario_b = crear_usuario(
            'funcionario.reporte.b@example.com', Rol.FUNCIONARIO,
            cls.otra_delegacion, cls.cargo)
        cls.item = Item.objects.create(
            nombre='Cierre de inscripciones del reporte', cargo=cls.cargo,
            delegacion=cls.delegacion)
        cls.periodo = Periodo.objects.create(
            nombre='Trimestre del reporte', fecha_inicio=date(2026, 9, 1),
            fecha_fin=date(2026, 12, 31), abierto=True)
        cls._rut_actual = 16000000

    def setUp(self):
        super().setUp()
        self.cubierta_a = self.inscribir(self.funcionario)
        self.cubierta_a_directa = self.inscribir(self.delegado)
        self.anulada_a = self.inscribir(self.funcionario, estado=Estado.ANULADA)
        self.cubierta_b = self.inscribir(
            self.funcionario_b, cobertura=self.cobertura_b)

    def siguiente_rut(self):
        self._rut_actual += 1
        return rut(self._rut_actual)

    def inscribir(self, autor, *, cobertura=None, estado=Estado.INSCRITA,
                  nombre='Menor Cubierto'):
        """Inscripción nueva del flujo: la cobertura decide festividad y delegación."""
        cobertura = cobertura or self.cobertura
        datos = self.datos_inscripcion(
            festividad=cobertura.festividad, delegacion=cobertura.delegacion,
            agrupacion=(self.agrupacion
                        if cobertura.delegacion_id == self.delegacion.pk
                        else self.agrupacion_b),
            persona=self.crear_persona(rut=self.siguiente_rut(), nombre=nombre),
            cobertura=cobertura, creado_por=autor, estado=estado)
        return Inscripcion.objects.create(**datos)

    def reporte(self, usuario, **parametros):
        """Contexto del reporte, ya autenticado como el usuario indicado."""
        self.client.force_login(usuario)
        parametros.setdefault('festividad', self.festividad.pk)
        respuesta = self.client.get(url_reporte(**parametros))
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.context['reporte']

    def pagina(self, usuario, **parametros):
        """Respuesta completa del reporte, para revisar lo que se muestra."""
        self.client.force_login(usuario)
        parametros.setdefault('festividad', self.festividad.pk)
        respuesta = self.client.get(url_reporte(**parametros))
        self.assertEqual(respuesta.status_code, 200)
        return respuesta


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class CifrasDeInscripcionTests(BaseReporteCobertura):
    """El reporte del beneficio cubierto informa inscripciones, no entregas."""

    def test_el_reporte_cubierto_cuenta_solo_inscripciones_y_anuladas(self):
        reporte = self.reporte(self.administrador)
        del_beneficio = Inscripcion.objects.filter(festividad=self.festividad)

        self.assertTrue(reporte['flujo_cobertura'])
        self.assertEqual(reporte['totales'],
                         {'inscritos': 3, 'anuladas': 1})
        # Coincide con los registros filtrados por el mismo criterio.
        self.assertEqual(reporte['totales']['inscritos'],
                         del_beneficio.exclude(estado=Estado.ANULADA).count())
        self.assertEqual(reporte['totales']['anuladas'],
                         del_beneficio.filter(estado=Estado.ANULADA).count())

    def test_no_informa_pendientes_de_entrega_ni_validados(self):
        reporte = self.reporte(self.administrador)

        self.assertNotIn('pendientes', reporte['totales'])
        self.assertNotIn('entregados', reporte['totales'])
        self.assertNotIn('validados', reporte['totales'])
        for fila in reporte['por_cobertura']:
            with self.subTest(delegacion=fila['delegacion'].nombre):
                self.assertNotIn('pendientes', fila)
                self.assertNotIn('entregados', fila)
                self.assertNotIn('validados', fila)

    def test_la_pantalla_no_presenta_cifras_de_entrega(self):
        """Una inscripción cubierta no se muestra como pendiente de entrega (S5)."""
        contenido = self.pagina(self.administrador).content.decode()

        for etiqueta in ETIQUETAS_DE_ENTREGA:
            with self.subTest(etiqueta=etiqueta):
                self.assertNotIn(etiqueta, contenido)
        for etiqueta in ('Inscritos', 'Anuladas', 'Intentos de duplicado rechazados',
                         'Por delegación territorial', 'Por agrupación comunitaria',
                         'Por rango de edad', 'Por género'):
            with self.subTest(etiqueta=etiqueta):
                self.assertIn(etiqueta, contenido)

    def test_cada_delegacion_informa_sus_inscripciones(self):
        reporte = self.reporte(self.administrador)
        filas = {fila['delegacion'].pk: fila for fila in reporte['por_cobertura']}

        self.assertEqual(set(filas), {self.delegacion.pk, self.otra_delegacion.pk})
        for delegacion in (self.delegacion, self.otra_delegacion):
            with self.subTest(delegacion=delegacion.nombre):
                registros = Inscripcion.objects.filter(
                    festividad=self.festividad, delegacion=delegacion)
                self.assertEqual(
                    filas[delegacion.pk]['inscritos'],
                    registros.exclude(estado=Estado.ANULADA).count())
                self.assertEqual(
                    filas[delegacion.pk]['anuladas'],
                    registros.filter(estado=Estado.ANULADA).count())
        self.assertEqual(
            {pk: fila['inscritos'] for pk, fila in filas.items()},
            {self.delegacion.pk: 2, self.otra_delegacion.pk: 1})
        self.assertEqual(
            {pk: fila['anuladas'] for pk, fila in filas.items()},
            {self.delegacion.pk: 1, self.otra_delegacion.pk: 0})
        # Las filas suman el total informado: no hay conteos aproximados.
        self.assertEqual(sum(fila['inscritos'] for fila in filas.values()),
                         reporte['totales']['inscritos'])
        self.assertEqual(sum(fila['anuladas'] for fila in filas.values()),
                         reporte['totales']['anuladas'])

    def test_las_distribuciones_suman_las_inscripciones_vigentes(self):
        reporte = self.reporte(self.administrador)

        self.assertEqual(sum(fila['total'] for fila in reporte['por_rango_edad']),
                         reporte['totales']['inscritos'])
        self.assertEqual(sum(fila['total'] for fila in reporte['por_genero']),
                         reporte['totales']['inscritos'])
        self.assertEqual(
            sum(fila['inscritos'] for fila in reporte['por_agrupacion']),
            reporte['totales']['inscritos'])
        self.assertEqual(
            sum(fila['anuladas'] for fila in reporte['por_agrupacion']),
            reporte['totales']['anuladas'])

    def test_la_delegacion_informa_su_cierre_y_sus_constancias(self):
        carpeta_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, carpeta_media, ignore_errors=True)
        self.enterContext(override_settings(MEDIA_ROOT=carpeta_media))
        cerrar(self.cobertura, actor=self.delegado,
               items={self.cargo.pk: self.item.pk})

        reporte = self.reporte(self.administrador)
        filas = {fila['delegacion'].pk: fila for fila in reporte['por_cobertura']}

        cerrada = filas[self.delegacion.pk]
        self.assertIsNotNone(cerrada['cierre'])
        self.assertEqual(cerrada['cierre'].cerrado_por, self.delegado)
        self.assertEqual(cerrada['constancias'], 1)
        abierta = filas[self.otra_delegacion.pk]
        self.assertIsNone(abierta['cierre'])
        self.assertEqual(abierta['constancias'], 0)
        contenido = self.pagina(self.administrador).content.decode()
        self.assertIn('Cerrada el', contenido)
        self.assertIn('Abierta', contenido)

    def test_los_intentos_rechazados_siguen_informandose_por_delegacion(self):
        registrar_intento(festividad=self.festividad,
                          delegacion=self.otra_delegacion, rut='9876543-3',
                          actor=self.delegado_b)

        reporte = self.reporte(self.administrador)
        filas = {fila['delegacion'].pk: fila for fila in reporte['por_cobertura']}

        self.assertEqual(reporte['intentos_totales'], 1)
        self.assertEqual(filas[self.otra_delegacion.pk]['intentos'], 1)
        self.assertEqual(filas[self.delegacion.pk]['intentos'], 0)

    def test_el_delegado_ve_solo_su_delegacion(self):
        reporte = self.reporte(self.delegado)

        self.assertEqual(reporte['totales'], {'inscritos': 2, 'anuladas': 1})
        self.assertEqual([fila['delegacion'].pk for fila in reporte['por_cobertura']],
                         [self.delegacion.pk])

    def test_el_administrador_acota_el_reporte_a_una_cobertura(self):
        reporte = self.reporte(self.administrador,
                               delegacion=self.otra_delegacion.pk)

        self.assertEqual(reporte['totales'], {'inscritos': 1, 'anuladas': 0})
        self.assertEqual([fila['delegacion'].pk for fila in reporte['por_cobertura']],
                         [self.otra_delegacion.pk])

    def test_el_reporte_cubierto_no_expone_datos_personales(self):
        contenido = self.pagina(self.administrador).content.decode()

        for dato in (self.cubierta_a.persona.rut, self.cubierta_a.folio_rsh,
                     self.cubierta_a.telefono, 'Menor Cubierto'):
            with self.subTest(dato=dato):
                self.assertNotIn(dato, contenido)

    def test_el_listado_sigue_ofreciendo_el_reporte(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, URL_REPORTE)


class BeneficioSinCoberturaTests(BaseReporteCobertura):
    """Sin cobertura registrada el reporte histórico no se reclasifica."""

    @override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
    def test_un_beneficio_historico_conserva_sus_cinco_contadores(self):
        historica = self.otra_festividad
        Inscripcion.objects.create(**self.datos_inscripcion(
            festividad=historica, persona=self.crear_persona(
                rut=self.siguiente_rut(), nombre='Menor Histórico')))

        reporte = reportes.construir(historica)

        self.assertFalse(reporte['flujo_cobertura'])
        self.assertEqual(reporte['por_cobertura'], [])
        self.assertEqual(reporte['totales'],
                         {'inscritos': 1, 'validados': 0, 'entregados': 0,
                          'pendientes': 1, 'anuladas': 0})
        self.assertEqual(set(reporte['totales']), set(reportes.CAMPOS))


@override_settings(BENEFICIOS_FLUJO_DELEGACION=False)
class InterruptorApagadoTests(BaseReporteCobertura):
    """Apagado el flujo, las cifras y las etiquetas de siempre quedan igual."""

    def test_el_reporte_conserva_sus_cifras_de_entrega(self):
        # Una inscripción histórica, sin cobertura, entregada como siempre.
        Inscripcion.objects.create(**self.datos_inscripcion(
            festividad=self.festividad, delegacion=self.delegacion,
            persona=self.crear_persona(rut=self.siguiente_rut(),
                                       nombre='Menor Histórico'),
            estado=Estado.ENTREGADA, entregado_en=timezone.now(),
            entregado_por=self.delegado))

        respuesta = self.pagina(self.administrador)
        reporte = respuesta.context['reporte']

        self.assertFalse(reporte['flujo_cobertura'])
        self.assertEqual(reporte['por_cobertura'], [])
        # Las inscripciones cubiertas se cuentan como inscritas y pendientes,
        # igual que cualquier otra: el interruptor apagado no reclasifica lo
        # registrado y la histórica entregada conserva su cifra de entrega.
        self.assertEqual(reporte['totales'],
                         {'inscritos': 4, 'validados': 1, 'entregados': 1,
                          'pendientes': 3, 'anuladas': 1})
        contenido = respuesta.content.decode()
        for etiqueta in ETIQUETAS_DE_ENTREGA:
            with self.subTest(etiqueta=etiqueta):
                self.assertIn(etiqueta, contenido)
        self.assertIn('Cifras del proceso por festividad', contenido)
        self.assertEqual(
            [fila['delegacion'].pk for fila in reporte['por_delegacion']],
            [self.delegacion.pk, self.otra_delegacion.pk])

    def test_el_desglose_por_delegacion_conserva_sus_contadores(self):
        reporte = self.reporte(self.administrador)
        filas = {fila['delegacion'].pk: fila for fila in reporte['por_delegacion']}

        self.assertEqual(
            {pk: fila['inscritos'] for pk, fila in filas.items()},
            {self.delegacion.pk: 2, self.otra_delegacion.pk: 1})
        self.assertEqual(
            {pk: fila['pendientes'] for pk, fila in filas.items()},
            {self.delegacion.pk: 2, self.otra_delegacion.pk: 1})
        self.assertEqual(
            {pk: fila['anuladas'] for pk, fila in filas.items()},
            {self.delegacion.pk: 1, self.otra_delegacion.pk: 0})

    def test_la_festividad_mas_reciente_sigue_siendo_la_del_reporte(self):
        reporte = self.reporte(self.administrador, festividad='')

        self.assertEqual(reporte['festividad'], self.festividad)
        self.assertEqual(reporte['totales']['inscritos'], 3)
