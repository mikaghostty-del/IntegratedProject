"""Listado de inscripciones: alcance, filtros, búsqueda y visibilidad escalonada.

El listado tiene el mismo alcance que el detalle (REQ-13): Administrador y
Coordinador ven todo, el Delegado su delegación y el Funcionario solo las
inscripciones que tiene asignadas. Los filtros son combinables (festividad,
delegación, estado y rango de edad) y la búsqueda acepta el RUT normalizado, con
puntos o el nombre del menor (REQ-10, REQ-11). En el listado el RUT va siempre
enmascarado y el folio RSH no aparece; el RUT completo queda en el detalle y
solo lo ven Administración, el Delegado de esa delegación y quien registró la
inscripción (sección 3, recomendación de datos de menores). Un filtro inválido
no rompe la pantalla y no devuelve datos que no correspondan.
"""

from django.urls import reverse

from beneficios.models import Inscripcion, RangoEdad
from beneficios.privacidad import enmascarar_rut
from cuentas.validadores import Rol

from .base import BaseBeneficios, crear_usuario

URL_LISTADO = reverse('beneficios:inscripcion_listado')
RUT_COMPLETO = '12.345.678-5'
RUT_ENMASCARADO = '12.***.***-5'


def url_listado(**parametros):
    """URL del listado con los filtros indicados."""
    consulta = '&'.join(f'{clave}={valor}' for clave, valor in parametros.items())
    return f'{URL_LISTADO}?{consulta}' if consulta else URL_LISTADO


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


class BaseListado(BaseBeneficios):
    """Seis inscripciones repartidas entre dos delegaciones y dos festividades."""

    def setUp(self):
        super().setUp()
        self.rango_02 = RangoEdad.objects.create(nombre='0-2', valor=0)
        self.otro_funcionario = crear_usuario(
            'funcionario2@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.otro_coordinador = crear_usuario(
            'coordinador2@example.com', Rol.COORDINADOR)
        # Delegación A, Navidad, rango 6-8, inscrita, sin asignar.
        self.navidad_a = self.crear_inscripcion(
            persona=self.crear_persona('12345678-5', 'Menor Demo'))
        # Delegación A, otra festividad, rango 0-2, validada.
        self.aniversario_a = self.crear_inscripcion(
            persona=self.crear_persona('22222222-2', 'Menor Aniversario'),
            festividad=self.otra_festividad, rango_edad=self.rango_02,
            estado=Inscripcion.Estado.VALIDADA)
        # Delegación B: fuera del alcance del Delegado A.
        self.navidad_b = self.crear_inscripcion(
            persona=self.crear_persona('9876543-3', 'Menor Ajeno'),
            delegacion=self.otra_delegacion, agrupacion=self.agrupacion_b)
        # Delegación A, asignada al Funcionario de la delegación.
        self.asignada_funcionario = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Asignado'),
            funcionario_asignado=self.funcionario)
        # Delegación A, asignada a otra cuenta: el Funcionario no la ve.
        self.asignada_otro = self.crear_inscripcion(
            persona=self.crear_persona('33333333-3', 'Menor De Otra Cuenta'),
            funcionario_asignado=self.otro_funcionario)
        # Nombre con tilde: la búsqueda por nombre no debe distinguirlas.
        self.acentuada = self.crear_inscripcion(
            persona=self.crear_persona('44444444-4', 'José Miguel Ávila'))


class AlcanceListadoTests(BaseListado):
    def contenido_por_festividad(self, **parametros):
        """El listado muestra una festividad a la vez: se recorren las dos."""
        return ''.join(
            self.client.get(url_listado(festividad=festividad.pk, **parametros)).content.decode()
            for festividad in (self.festividad, self.otra_festividad))

    def test_el_administrador_ve_las_inscripciones_de_todas_las_delegaciones(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        contenido = self.contenido_por_festividad()
        for inscripcion in (self.navidad_a, self.aniversario_a, self.navidad_b,
                            self.asignada_funcionario):
            self.assertIn(inscripcion.codigo, contenido)
        self.assertIn('Menor Ajeno', contenido)

    def test_el_coordinador_ve_las_inscripciones_de_todas_las_delegaciones(self):
        self.client.force_login(self.coordinador)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        for inscripcion in (self.navidad_a, self.navidad_b):
            self.assertIn(inscripcion.codigo, contenido)

    def test_el_delegado_solo_ve_las_inscripciones_de_su_delegacion(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        contenido = self.contenido_por_festividad()
        for inscripcion in (self.navidad_a, self.aniversario_a,
                            self.asignada_funcionario, self.asignada_otro):
            self.assertIn(inscripcion.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)
        self.assertNotIn('Menor Ajeno', contenido)

    def test_el_funcionario_solo_ve_las_inscripciones_asignadas_a_el(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_LISTADO)

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.asignada_funcionario.codigo, contenido)
        self.assertIn('Menor Asignado', contenido)
        # Ni las sin asignar, ni las de otra cuenta, ni las de otra delegación.
        for inscripcion in (self.navidad_a, self.asignada_otro, self.navidad_b):
            self.assertNotIn(inscripcion.codigo, contenido)
        self.assertNotIn('Menor Demo', contenido)
        self.assertNotIn('Menor De Otra Cuenta', contenido)

    def test_un_usuario_anonimo_no_entra_al_listado(self):
        respuesta = self.client.get(URL_LISTADO)
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn(reverse('cuentas:login'), respuesta['Location'])


class FiltrosListadoTests(BaseListado):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.administrador)

    def test_filtra_por_festividad(self):
        respuesta = self.client.get(url_listado(festividad=self.otra_festividad.pk))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.aniversario_a.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)

    def test_selector_de_festividad_cambia_entre_festividades(self):
        respuesta = self.client.get(url_listado(festividad=self.otra_festividad.pk, estado='validada', page=2))

        self.assertContains(respuesta, 'aria-label="Cambiar de festividad"')
        selector = respuesta.context['selector_festividades']
        # Solo se visualiza una festividad a la vez: no existe la opción «Todas».
        self.assertNotIn('Todas', [opcion['nombre'] for opcion in selector])
        por_nombre = {opcion['nombre']: opcion for opcion in selector}
        otra = por_nombre[str(self.otra_festividad)]
        self.assertTrue(otra['activa'])
        navidad = por_nombre[str(self.festividad)]
        self.assertFalse(navidad['activa'])
        self.assertEqual(navidad['url'], f'?estado=validada&festividad={self.festividad.pk}')
        self.assertContains(respuesta, 'aria-controls="festividades-lista"')
        # El campo muestra la elegida, pero la lista ofrece todas las festividades.
        self.assertContains(respuesta, f'value="{self.otra_festividad}"')
        for festividad in (str(self.festividad), str(self.otra_festividad)):
            self.assertContains(respuesta, f'data-nombre="{festividad}"')
        self.assertContains(respuesta, '<input type="hidden" name="estado" value="validada">')

        # El buscador escribible traduce el nombre (completo o parcial) a la festividad.
        destino = URL_LISTADO + f'?estado=validada&festividad={self.festividad.pk}'
        for texto in (str(self.festividad), str(self.festividad).lower()[:4]):
            with self.subTest(texto=texto):
                respuesta = self.client.get(URL_LISTADO, {'estado': 'validada', 'festividad_buscar': texto})
                self.assertRedirects(respuesta, destino, fetch_redirect_response=False)
        respuesta = self.client.get(URL_LISTADO, {'estado': 'validada', 'festividad_buscar': ''})
        self.assertRedirects(respuesta, URL_LISTADO + '?estado=validada', fetch_redirect_response=False)
        self.assertNotContains(self.client.get(URL_LISTADO), 'data-nombre="Todas"')
        respuesta = self.client.get(URL_LISTADO, {'festividad_buscar': 'zzz inexistente'})
        self.assertRedirects(respuesta, URL_LISTADO, fetch_redirect_response=False)

        respuesta = self.client.get(url_listado(festividad=self.festividad.pk))
        contenido = respuesta.content.decode()
        self.assertIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.aniversario_a.codigo, contenido)

    def test_filtra_por_delegacion(self):
        respuesta = self.client.get(url_listado(delegacion=self.otra_delegacion.pk))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.navidad_b.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.asignada_funcionario.codigo, contenido)

    def test_filtra_por_estado(self):
        respuesta = self.client.get(url_listado(festividad=self.otra_festividad.pk, estado=Inscripcion.Estado.VALIDADA))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.aniversario_a.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)

    def test_filtra_por_rango_de_edad(self):
        respuesta = self.client.get(url_listado(festividad=self.otra_festividad.pk, rango_edad=self.rango_02.pk))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.aniversario_a.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)

    def test_combina_festividad_delegacion_estado_y_rango_de_edad(self):
        respuesta = self.client.get(url_listado(
            festividad=self.otra_festividad.pk, delegacion=self.delegacion.pk,
            estado=Inscripcion.Estado.VALIDADA, rango_edad=self.rango_02.pk))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.aniversario_a.codigo, contenido)
        for inscripcion in (self.navidad_a, self.navidad_b,
                            self.asignada_funcionario):
            self.assertNotIn(inscripcion.codigo, contenido)
        self.assertEqual(respuesta.context['total_resultados'], 1)

    def test_una_combinacion_sin_coincidencias_conserva_los_filtros_aplicados(self):
        respuesta = self.client.get(url_listado(
            festividad=self.festividad.pk, estado=Inscripcion.Estado.VALIDADA))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn('Ningún registro coincide con los filtros aplicados', contenido)
        self.assertIn(f'value="{self.festividad.pk}" selected', contenido)
        self.assertIn('value="validada" selected', contenido)
        self.assertEqual(respuesta.context['total_resultados'], 0)


class BusquedaListadoTests(BaseListado):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.administrador)

    def test_busca_por_rut_normalizado(self):
        respuesta = self.client.get(url_listado(q='9876543-3'))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.navidad_b.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)

    def test_busca_por_rut_con_puntos(self):
        respuesta = self.client.get(url_listado(q=RUT_COMPLETO))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)

    def test_busca_por_nombre_del_menor_sin_distinguir_mayusculas(self):
        respuesta = self.client.get(url_listado(q='menor demo'))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.navidad_b.codigo, contenido)

    def test_busca_por_nombre_sin_distinguir_tildes(self):
        respuesta = self.client.get(url_listado(q='jose'))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(self.acentuada.codigo, contenido)
        self.assertNotIn(self.navidad_a.codigo, contenido)

    def test_la_busqueda_por_rut_respeta_el_alcance_del_delegado(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_listado(q='9876543-3'))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertNotIn(self.navidad_b.codigo, contenido)
        self.assertNotIn('Menor Ajeno', contenido)
        self.assertIn('Ningún registro coincide con los filtros aplicados', contenido)

    def test_un_rut_incompleto_no_rompe_la_busqueda(self):
        respuesta = self.client.get(url_listado(q='12.345.678'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.context['total_resultados'], 0)
        self.assertIn('Ningún registro coincide con los filtros aplicados',
                      respuesta.content.decode())


class EnmascaradoListadoTests(BaseListado):
    def test_el_listado_muestra_el_rut_enmascarado_incluso_al_administrador(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        contenido = respuesta.content.decode()
        self.assertIn(RUT_ENMASCARADO, contenido)
        self.assertNotIn(RUT_COMPLETO, contenido)
        self.assertNotIn('12345678-5', contenido)

    def test_el_listado_no_expone_el_folio_rsh(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        contenido = respuesta.content.decode()
        self.assertNotIn(self.navidad_a.folio_rsh, contenido)
        self.assertNotIn('RSH-12345', contenido)

    def test_enmascarar_rut_conserva_el_inicio_y_el_digito_verificador(self):
        self.assertEqual(enmascarar_rut('12345678-5'), RUT_ENMASCARADO)
        self.assertEqual(enmascarar_rut('9876543-3'), '98.***.**-3')
        self.assertEqual(enmascarar_rut(None), '')
        self.assertEqual(enmascarar_rut(''), '')


class VisibilidadDetalleTests(BaseListado):
    def test_el_administrador_ve_el_rut_completo_en_el_detalle(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_detalle(self.navidad_a))

        self.assertIn(RUT_COMPLETO, respuesta.content.decode())

    def test_el_delegado_de_la_delegacion_ve_el_rut_completo_en_el_detalle(self):
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(self.navidad_a))

        self.assertIn(RUT_COMPLETO, respuesta.content.decode())

    def test_quien_registro_la_inscripcion_ve_el_rut_completo_en_el_detalle(self):
        inscripcion = self.crear_inscripcion(
            persona=self.crear_persona('55555555-5', 'Menor Registrado Por Coordinación'),
            creado_por=self.coordinador)
        self.client.force_login(self.coordinador)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertIn('55.555.555-5', respuesta.content.decode())

    def test_otro_coordinador_ve_el_rut_enmascarado_en_el_detalle(self):
        inscripcion = self.crear_inscripcion(
            persona=self.crear_persona('55555555-5', 'Menor Registrado Por Coordinación'),
            creado_por=self.coordinador)
        self.client.force_login(self.otro_coordinador)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertIn('55.***.***-5', contenido)
        self.assertNotIn('55.555.555-5', contenido)

    def test_el_funcionario_asignado_ve_el_rut_enmascarado_en_el_detalle(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(url_detalle(self.asignada_funcionario))

        contenido = respuesta.content.decode()
        self.assertIn('11.***.***-1', contenido)
        self.assertNotIn('11.111.111-1', contenido)

    def test_el_detalle_conserva_el_folio_rsh_de_la_inscripcion(self):
        # Comportamiento anterior que se mantiene: la ocultación del folio RSH
        # es solo del listado, porque el detalle es la pantalla de trabajo.
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(self.navidad_a))

        self.assertIn(self.navidad_a.folio_rsh, respuesta.content.decode())


class NavegacionListadoTests(BaseListado):
    def test_cada_fila_enlaza_al_detalle(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(URL_LISTADO)

        contenido = respuesta.content.decode()
        for inscripcion in (self.navidad_a, self.navidad_b,
                            self.asignada_funcionario):
            self.assertIn(url_detalle(inscripcion), contenido)

    def test_los_roles_que_crean_ven_el_acceso_al_alta(self):
        for actor in (self.administrador, self.coordinador, self.delegado):
            with self.subTest(actor=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.get(URL_LISTADO)
                self.assertIn(reverse('beneficios:inscripcion_crear'),
                              respuesta.content.decode())

    def test_el_funcionario_no_ve_el_acceso_al_alta(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(URL_LISTADO)

        self.assertNotIn(reverse('beneficios:inscripcion_crear'),
                         respuesta.content.decode())

    def test_el_detalle_vuelve_al_listado(self):
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_detalle(self.navidad_a))

        self.assertIn(URL_LISTADO, respuesta.content.decode())


class NavegacionPrincipalTests(BaseListado):
    """El listado se alcanza desde el menú de los cuatro roles (punto 1 del alcance)."""

    def etiqueta_del_enlace(self, contenido, href):
        """Etiqueta ``<a>`` completa que apunta al listado, para revisar su estado."""
        posicion = contenido.index(href)
        apertura = contenido.rindex('<a ', 0, posicion)
        cierre = contenido.index('>', posicion)
        return contenido[apertura:cierre + 1]

    def test_cada_rol_ve_el_acceso_a_beneficios_en_su_navegacion(self):
        for actor in (self.administrador, self.coordinador, self.delegado,
                      self.funcionario):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)

                respuesta = self.client.get(URL_LISTADO)

                self.assertEqual(respuesta.status_code, 200)
                contenido = respuesta.content.decode()
                self.assertIn('>Beneficios<', contenido)
                enlace = self.etiqueta_del_enlace(contenido, URL_LISTADO)
                # El estilo activo del menú de cada rol, como el resto de sus enlaces.
                self.assertIn('aria-current="page"', enlace)

    def test_el_menu_publico_no_ofrece_beneficios(self):
        respuesta = self.client.get(reverse('landing'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn(URL_LISTADO, respuesta.content.decode())

    def test_un_usuario_inactivo_no_ve_el_acceso_ni_entra_al_listado(self):
        self.delegado.is_active = False
        self.delegado.save()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(URL_LISTADO)

        self.assertNotEqual(respuesta.status_code, 200)
        self.assertNotIn(URL_LISTADO, respuesta.content.decode())


class FiltrosInvalidosTests(BaseListado):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.administrador)

    def test_un_filtro_invalido_responde_200_y_no_rompe_la_pantalla(self):
        respuesta = self.client.get(url_listado(
            festividad='abc', delegacion='xyz', estado='basura', rango_edad='-1'))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        # Los valores no reconocidos no restringen: se ve la festividad por
        # omisión completa (la que concentra más inscripciones).
        for inscripcion in (self.navidad_a, self.navidad_b):
            self.assertIn(inscripcion.codigo, contenido)
        self.assertNotIn(self.aniversario_a.codigo, contenido)
        self.assertEqual(respuesta.context['total_resultados'],
                         Inscripcion.objects.filter(festividad=self.festividad).count())
        # El filtro inválido no se informa como aplicado ni ofrece limpiarlo.
        self.assertNotIn('de los filtros aplicados', contenido)
        self.assertNotIn('Limpiar', contenido)

    def test_un_identificador_inexistente_no_devuelve_datos_de_otra_festividad(self):
        respuesta = self.client.get(url_listado(festividad=999999))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        # Un identificador que no es de una festividad visible abre la de por
        # omisión: nunca mezcla datos de otra festividad.
        self.assertEqual(respuesta.context['filtros']['festividad'], str(self.festividad.pk))
        self.assertIn(self.navidad_a.codigo, contenido)
        self.assertNotIn(self.aniversario_a.codigo, contenido)
