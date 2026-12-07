"""Reportes agregados del proceso e intentos de duplicado rechazados (REQ-06,
REQ-12, REQ-15, RN-01, S11).

El reporte es la lectura agregada de una festividad: inscritos, validados,
entregados, pendientes de entrega y anuladas, desagregados por delegación y por
agrupación, más la distribución por rango de edad y por género. Cada cifra se
compara con los registros filtrados por el mismo criterio, así que el reporte no
puede mostrar un conteo aproximado. La salida no lleva datos personales: ni RUT
(completo ni enmascarado), ni folio RSH, ni teléfono, ni el nombre del menor.

Cuando el alta rechaza un RUT ya inscrito en la festividad, el sistema guarda un
``IntentoDuplicado`` con la festividad, la delegación del intento, la fecha, el
actor y el RUT enmascarado, sin crear inscripción ni persona (RN-01, REQ-15).
Esos intentos se informan por delegación para detectar doble postulación.

Alcance por rol: Administrador y Coordinador ven el proceso completo; el
Delegado solo su delegación y no puede pedir el reporte de otra; el Funcionario
no entra (REQ-13).
"""

from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlencode

from django.urls import reverse
from django.utils import timezone

from beneficios.duplicados import registrar_intento
from beneficios.models import Inscripcion, IntentoDuplicado, RangoEdad
from cuentas.validadores import Rol
from organizacion.models import Delegacion, OrganizacionComunitaria, Persona

from .base import BaseBeneficios, crear_usuario

URL_REPORTE = reverse('beneficios:reporte')
URL_ALTA = reverse('beneficios:inscripcion_crear')
URL_LOGIN = reverse('cuentas:login')

Estado = Inscripcion.Estado
Genero = Inscripcion.Genero

RUT = '12345678-5'
RUT_CON_PUNTOS = '12.345.678-5'
RUT_ENMASCARADO = '12.***.***-5'
FOLIO = 'RSH-12345'
TELEFONO = '912345678'


def url_reporte(**parametros):
    consulta = urlencode(parametros)
    return f'{URL_REPORTE}?{consulta}' if consulta else URL_REPORTE


class BaseReporte(BaseBeneficios):
    """Seis inscripciones de Navidad en dos delegaciones y dos agrupaciones.

    Una está anulada y hay una séptima inscripción en otra festividad: ninguna
    de las dos debe aparecer en los conteos de Navidad.
    """

    def setUp(self):
        super().setUp()
        self.rango_02 = RangoEdad.objects.create(nombre='0-2', valor=0)
        self.agrupacion_a2 = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Los Olmos', delegacion=self.delegacion)
        self.inscrita_a = self.inscribir('11111111-1', 'Menor Uno')
        self.validada_a = self.inscribir(
            '22222222-2', 'Menor Dos', rango_edad=self.rango_02,
            genero=Genero.FEMENINO, estado=Estado.VALIDADA)
        self.entregada_a = self.inscribir(
            '33333333-3', 'Menor Tres', agrupacion=self.agrupacion_a2,
            genero=Genero.FEMENINO, estado=Estado.ENTREGADA)
        self.anulada_a = self.inscribir(
            '44444444-4', 'Menor Cuatro', rango_edad=self.rango_02,
            estado=Estado.ANULADA)
        self.inscrita_b = self.inscribir(
            '55555555-5', 'Menor Cinco', delegacion=self.otra_delegacion,
            agrupacion=self.agrupacion_b, genero=Genero.FEMENINO)
        self.entregada_b = self.inscribir(
            '66666666-6', 'Menor Seis', delegacion=self.otra_delegacion,
            agrupacion=self.agrupacion_b, rango_edad=self.rango_02,
            estado=Estado.ENTREGADA)
        self.otra_festividad_a = self.inscribir(
            '77777777-7', 'Menor Siete', festividad=self.otra_festividad)

    def inscribir(self, rut, nombre, *, festividad=None, delegacion=None,
                  agrupacion=None, rango_edad=None, genero=Genero.MASCULINO,
                  estado=Estado.INSCRITA):
        """Inscripción completa de la festividad de Navidad, con su estado."""
        datos = dict(
            persona=self.crear_persona(rut, nombre),
            festividad=festividad or self.festividad,
            delegacion=delegacion or self.delegacion,
            agrupacion=agrupacion or self.agrupacion,
            rango_edad=rango_edad or self.rango,
            genero=genero,
            estado=estado,
        )
        if estado == Estado.ENTREGADA:
            datos.update(entregado_en=timezone.now(), entregado_por=self.delegado)
        return self.crear_inscripcion(**datos)

    def reporte(self, usuario, **parametros):
        """Contexto del reporte de esa festividad, ya autenticado como el usuario."""
        self.client.force_login(usuario)
        parametros.setdefault('festividad', self.festividad.pk)
        respuesta = self.client.get(url_reporte(**parametros))
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.context['reporte']


class CoincidenciaDeContadoresTests(BaseReporte):
    """Cada cifra del reporte es el conteo exacto de los registros filtrados."""

    def test_los_totales_coinciden_con_los_registros_de_la_festividad(self):
        reporte = self.reporte(self.administrador)
        totales = reporte['totales']
        navidad = Inscripcion.objects.filter(festividad=self.festividad)

        self.assertEqual(totales['inscritos'],
                         navidad.exclude(estado=Estado.ANULADA).count())
        self.assertEqual(totales['validados'],
                         navidad.filter(estado__in=(Estado.VALIDADA, Estado.ENTREGADA)).count())
        self.assertEqual(totales['entregados'],
                         navidad.filter(estado=Estado.ENTREGADA).count())
        self.assertEqual(totales['pendientes'],
                         navidad.filter(estado__in=(Estado.INSCRITA, Estado.VALIDADA)).count())
        self.assertEqual(totales['anuladas'],
                         navidad.filter(estado=Estado.ANULADA).count())
        # Los pendientes son exactamente los inscritos que aún no tienen entrega.
        self.assertEqual(totales['pendientes'], totales['inscritos'] - totales['entregados'])
        # Valores del conjunto de prueba, para que el conteo no sea vacío.
        self.assertEqual(totales, {'inscritos': 5, 'validados': 3, 'entregados': 2,
                                   'pendientes': 3, 'anuladas': 1})
        # La inscripción de otra festividad no se cuela en el reporte.
        self.assertEqual(reporte['festividad'], self.festividad)

    def test_cada_delegacion_coincide_con_sus_propios_registros(self):
        reporte = self.reporte(self.administrador)
        filas = {fila['delegacion'].pk: fila for fila in reporte['por_delegacion']}

        self.assertEqual(set(filas), {self.delegacion.pk, self.otra_delegacion.pk})
        for delegacion in (self.delegacion, self.otra_delegacion):
            with self.subTest(delegacion=delegacion.nombre):
                registros = Inscripcion.objects.filter(
                    festividad=self.festividad, delegacion=delegacion)
                fila = filas[delegacion.pk]
                self.assertEqual(fila['inscritos'],
                                 registros.exclude(estado=Estado.ANULADA).count())
                self.assertEqual(fila['validados'], registros.filter(
                    estado__in=(Estado.VALIDADA, Estado.ENTREGADA)).count())
                self.assertEqual(fila['entregados'],
                                 registros.filter(estado=Estado.ENTREGADA).count())
                self.assertEqual(fila['pendientes'], registros.filter(
                    estado__in=(Estado.INSCRITA, Estado.VALIDADA)).count())
                self.assertEqual(fila['anuladas'],
                                 registros.filter(estado=Estado.ANULADA).count())
                self.assertEqual(fila['pendientes'],
                                 fila['inscritos'] - fila['entregados'])
        self.assertEqual(
            {pk: fila['inscritos'] for pk, fila in filas.items()},
            {self.delegacion.pk: 3, self.otra_delegacion.pk: 2})
        self.assertEqual(
            {pk: fila['validados'] for pk, fila in filas.items()},
            {self.delegacion.pk: 2, self.otra_delegacion.pk: 1})
        self.assertEqual(
            {pk: fila['entregados'] for pk, fila in filas.items()},
            {self.delegacion.pk: 1, self.otra_delegacion.pk: 1})
        self.assertEqual(
            {pk: fila['anuladas'] for pk, fila in filas.items()},
            {self.delegacion.pk: 1, self.otra_delegacion.pk: 0})

    def test_cada_agrupacion_coincide_con_sus_propios_registros(self):
        reporte = self.reporte(self.administrador)
        filas = {fila['agrupacion'].pk: fila for fila in reporte['por_agrupacion']}

        self.assertEqual(set(filas), {self.agrupacion.pk, self.agrupacion_a2.pk,
                                      self.agrupacion_b.pk})
        for agrupacion in (self.agrupacion, self.agrupacion_a2, self.agrupacion_b):
            with self.subTest(agrupacion=agrupacion.nombre):
                registros = Inscripcion.objects.filter(
                    festividad=self.festividad, agrupacion=agrupacion)
                fila = filas[agrupacion.pk]
                self.assertEqual(fila['inscritos'],
                                 registros.exclude(estado=Estado.ANULADA).count())
                self.assertEqual(fila['validados'], registros.filter(
                    estado__in=(Estado.VALIDADA, Estado.ENTREGADA)).count())
                self.assertEqual(fila['entregados'],
                                 registros.filter(estado=Estado.ENTREGADA).count())
                self.assertEqual(fila['pendientes'], registros.filter(
                    estado__in=(Estado.INSCRITA, Estado.VALIDADA)).count())
        self.assertEqual(
            {pk: fila['inscritos'] for pk, fila in filas.items()},
            {self.agrupacion.pk: 2, self.agrupacion_a2.pk: 1,
             self.agrupacion_b.pk: 2})

    def test_el_desglose_por_rango_de_edad_y_por_genero_suma_los_inscritos(self):
        reporte = self.reporte(self.administrador)
        inscritos = reporte['totales']['inscritos']

        self.assertEqual(sum(fila['total'] for fila in reporte['por_rango_edad']),
                         inscritos)
        self.assertEqual(sum(fila['total'] for fila in reporte['por_genero']),
                         inscritos)
        self.assertEqual(
            {fila['rango_edad'].pk: fila['total'] for fila in reporte['por_rango_edad']},
            {self.rango.pk: 3, self.rango_02.pk: 2})
        self.assertEqual(
            {fila['genero']: fila['total'] for fila in reporte['por_genero']},
            {'Masculino': 2, 'Femenino': 3})

    def test_sin_parametro_el_reporte_muestra_la_festividad_mas_reciente(self):
        reporte = self.reporte(self.administrador, festividad='')
        self.assertEqual(reporte['festividad'], self.festividad)
        self.assertEqual(reporte['totales']['inscritos'], 5)

    def test_una_festividad_inexistente_no_inventa_cifras(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_reporte(festividad='999999'))

        self.assertEqual(respuesta.status_code, 200)
        reporte = respuesta.context['reporte']
        self.assertIsNone(reporte['festividad'])
        self.assertEqual(reporte['totales'],
                         {'inscritos': 0, 'validados': 0, 'entregados': 0,
                          'pendientes': 0, 'anuladas': 0})
        self.assertEqual(reporte['por_delegacion'], [])

    def test_el_administrador_puede_acotar_el_reporte_a_una_delegacion(self):
        reporte = self.reporte(self.administrador,
                               delegacion=self.otra_delegacion.pk)

        self.assertEqual(reporte['totales']['inscritos'], 2)
        self.assertEqual([fila['delegacion'].pk for fila in reporte['por_delegacion']],
                         [self.otra_delegacion.pk])


class IntentoDuplicadoTests(BaseReporte):
    """El alta rechazada por duplicado deja un intento, sin efectos en los datos."""

    def test_el_intento_queda_con_festividad_delegacion_actor_y_rut_enmascarado(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta(rut=RUT)).status_code,
                         302)
        self.client.force_login(self.delegado_b)
        antes = timezone.now()

        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            rut=RUT, nombre='Otro Menor', delegacion=self.otra_delegacion.pk,
            agrupacion=self.agrupacion_b.pk))
        despues = timezone.now()

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'RUT ya ingresado')
        intento = IntentoDuplicado.objects.get()
        self.assertEqual(intento.festividad, self.festividad)
        self.assertEqual(intento.delegacion, self.otra_delegacion)
        self.assertEqual(intento.registrado_por, self.delegado_b)
        self.assertEqual(intento.rut_enmascarado, RUT_ENMASCARADO)
        self.assertGreaterEqual(intento.registrado_en, antes)
        self.assertLessEqual(intento.registrado_en, despues)

    def test_el_intento_no_crea_inscripcion_ni_persona(self):
        self.client.force_login(self.delegado)
        self.client.post(URL_ALTA, self.datos_alta(rut=RUT))
        inscripciones = Inscripcion.objects.count()
        personas = Persona.objects.count()
        self.client.force_login(self.delegado_b)

        self.client.post(URL_ALTA, self.datos_alta(
            rut=RUT, nombre='Otro Menor', delegacion=self.otra_delegacion.pk,
            agrupacion=self.agrupacion_b.pk))

        self.assertEqual(Inscripcion.objects.count(), inscripciones)
        self.assertEqual(Persona.objects.count(), personas)
        self.assertEqual(IntentoDuplicado.objects.count(), 1)
        # El registro guarda solo el RUT enmascarado: no hay RUT completo.
        guardado = repr(IntentoDuplicado.objects.values().get())
        self.assertNotIn(RUT, guardado)
        self.assertNotIn(RUT_CON_PUNTOS, guardado)

    def test_el_intento_desde_la_misma_delegacion_tambien_se_registra(self):
        self.client.force_login(self.delegado)
        self.client.post(URL_ALTA, self.datos_alta(rut=RUT))
        self.client.post(URL_ALTA, self.datos_alta(rut=RUT))

        intento = IntentoDuplicado.objects.get()
        self.assertEqual(intento.delegacion, self.delegacion)
        self.assertEqual(intento.registrado_por, self.delegado)

    def test_un_rechazo_por_ventana_cerrada_no_se_registra_como_duplicado(self):
        self.client.force_login(self.delegado)
        with patch('django.utils.timezone.localdate',
                   return_value=self.festividad.cierre_inscripcion + timedelta(days=1)):
            respuesta = self.client.post(URL_ALTA, self.datos_alta(rut=RUT))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'fuera de la ventana de la festividad')
        self.assertFalse(IntentoDuplicado.objects.exists())

    def test_el_mismo_rut_en_otra_festividad_es_alta_valida_y_no_deja_intento(self):
        self.client.force_login(self.delegado)
        self.client.post(URL_ALTA, self.datos_alta(rut=RUT))

        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            rut=RUT, festividad=self.otra_festividad.pk))

        self.assertEqual(respuesta.status_code, 302)
        self.assertFalse(IntentoDuplicado.objects.exists())


class IntentosEnElReporteTests(BaseReporte):
    """Los intentos rechazados se informan por delegación, no uno por uno."""

    def setUp(self):
        super().setUp()
        self.delegacion_d = Delegacion.objects.create(nombre='Delegación D (demo)')
        registrar_intento(festividad=self.festividad,
                          delegacion=self.otra_delegacion, rut=RUT,
                          actor=self.delegado_b)
        registrar_intento(festividad=self.festividad,
                          delegacion=self.delegacion_d, rut='9876543-3',
                          actor=self.administrador)

    def test_el_reporte_muestra_los_intentos_por_delegacion(self):
        reporte = self.reporte(self.administrador)
        intentos = {fila['delegacion'].pk: fila['intentos']
                    for fila in reporte['por_delegacion']}

        self.assertEqual(intentos, {self.delegacion.pk: 0,
                                    self.otra_delegacion.pk: 1,
                                    self.delegacion_d.pk: 1})
        self.assertEqual(reporte['intentos_totales'], IntentoDuplicado.objects.count())

    def test_la_delegacion_con_solo_intentos_aparece_con_sus_ceros(self):
        reporte = self.reporte(self.administrador)
        fila = next(fila for fila in reporte['por_delegacion']
                    if fila['delegacion'].pk == self.delegacion_d.pk)

        self.assertEqual(fila['inscritos'], 0)
        self.assertEqual(fila['entregados'], 0)
        self.assertEqual(fila['intentos'], 1)

    def test_el_delegado_solo_ve_los_intentos_de_su_delegacion(self):
        reporte = self.reporte(self.delegado, delegacion='')

        self.assertEqual([fila['delegacion'].pk for fila in reporte['por_delegacion']],
                         [self.delegacion.pk])
        self.assertEqual(reporte['por_delegacion'][0]['intentos'], 0)
        self.assertEqual(reporte['intentos_totales'], 0)


class ReporteSinDatosPersonalesTests(BaseReporte):
    def test_la_salida_del_reporte_no_lleva_datos_personales(self):
        self.client.force_login(self.delegado)
        self.client.post(URL_ALTA, self.datos_alta(rut=RUT))
        self.client.force_login(self.delegado_b)
        self.client.post(URL_ALTA, self.datos_alta(
            rut=RUT, nombre='Otro Menor', delegacion=self.otra_delegacion.pk,
            agrupacion=self.agrupacion_b.pk))
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_reporte(festividad=self.festividad.pk))
        contenido = respuesta.content.decode()

        self.assertEqual(respuesta.status_code, 200)
        for dato in (RUT, RUT_CON_PUNTOS, RUT_ENMASCARADO, FOLIO, TELEFONO,
                     'Menor Uno', 'Menor Dos', 'Menor Seis'):
            with self.subTest(dato=dato):
                self.assertNotIn(dato, contenido)
        # Aun así el reporte informa los agregados y los intentos por delegación.
        self.assertIn('Intentos de duplicado rechazados', contenido)
        self.assertIn('Pendientes de entrega', contenido)


class EnlaceAlReporteTests(BaseReporte):
    """El listado es la entrada al reporte para quien puede verlo."""

    def test_el_listado_ofrece_el_reporte_a_quien_puede_verlo(self):
        for usuario in (self.administrador, self.coordinador, self.delegado):
            with self.subTest(usuario=usuario.rol):
                self.client.force_login(usuario)
                respuesta = self.client.get(reverse('beneficios:inscripcion_listado'))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, reverse('beneficios:reporte'))

    def test_el_funcionario_no_recibe_el_enlace_al_reporte(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(reverse('beneficios:inscripcion_listado'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, reverse('beneficios:reporte'))


class AlcanceReporteTests(BaseReporte):
    def test_el_funcionario_no_accede_al_reporte(self):
        self.client.force_login(self.funcionario)

        self.assertEqual(self.client.get(URL_REPORTE).status_code, 403)
        self.assertEqual(
            self.client.get(url_reporte(festividad=self.festividad.pk)).status_code,
            403)

    def test_el_delegado_no_accede_al_reporte_de_otra_delegacion(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(
            url_reporte(festividad=self.festividad.pk,
                        delegacion=self.otra_delegacion.pk))

        self.assertEqual(respuesta.status_code, 403)

    def test_el_delegado_ve_solo_su_delegacion(self):
        reporte = self.reporte(self.delegado)

        self.assertEqual(reporte['totales']['inscritos'], 3)
        self.assertEqual([fila['delegacion'].pk for fila in reporte['por_delegacion']],
                         [self.delegacion.pk])
        self.assertEqual(
            {fila['agrupacion'].pk for fila in reporte['por_agrupacion']},
            {self.agrupacion.pk, self.agrupacion_a2.pk})

    def test_el_coordinador_ve_el_proceso_completo(self):
        reporte = self.reporte(self.coordinador)

        self.assertEqual(reporte['totales']['inscritos'], 5)
        self.assertEqual(
            {fila['delegacion'].pk for fila in reporte['por_delegacion']},
            {self.delegacion.pk, self.otra_delegacion.pk})

    def test_un_usuario_anonimo_va_al_login(self):
        respuesta = self.client.get(URL_REPORTE)

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(URL_LOGIN, respuesta['Location'])

    def test_el_delegado_con_delegacion_inactiva_no_accede(self):
        self.otra_delegacion.activa = False
        self.otra_delegacion.save()
        self.client.force_login(self.delegado_b)

        self.assertEqual(self.client.get(URL_REPORTE).status_code, 403)


class DelegadoSinRegistrosTests(BaseReporte):
    """El Delegado de una delegación sin registros ve ceros y no las demás filas."""

    def test_un_delegado_sin_inscripciones_ve_ceros_y_no_las_demas_filas(self):
        delegacion = Delegacion.objects.create(nombre='Delegación E (demo)')
        delegado = crear_usuario('delegado.e@example.com', Rol.DELEGADO, delegacion)
        reporte = self.reporte(delegado)

        self.assertEqual(reporte['totales']['inscritos'], 0)
        self.assertEqual(reporte['por_delegacion'], [])
        self.assertEqual(reporte['por_agrupacion'], [])
