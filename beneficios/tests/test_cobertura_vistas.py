"""Pantallas del alta con cobertura y la habilitación de inscripción (S1-S2).

Estas pruebas conectan el servicio de :mod:`beneficios.coberturas` a sus rutas,
formularios y plantillas: el beneficio se crea con su alcance explícito (una
delegación o todas las activas) y el Delegado habilita, dentro de su propia
cobertura, los cargos y los Funcionarios que pueden inscribir. También fijan el
alcance de las opciones del listado y del reporte: con el flujo activo solo se
ofrecen beneficios con cobertura, así que un beneficio histórico sin cobertura
no se infiere ni se ofrece.

El flujo se enciende con ``BENEFICIOS_FLUJO_DELEGACION``; apagado, todas estas
pantallas conservan su comportamiento anterior, que también se comprueba aquí.
Corre contra la base de pruebas SQLite en memoria que ya declara el proyecto.
"""

from datetime import date

from django.test import override_settings
from django.urls import reverse

from beneficios import consultas, reportes
from beneficios.coberturas import TODAS
from beneficios.models import (CoberturaDelegacion, Festividad, HabilitacionCargo,
                               HabilitacionFuncionario)

from cuentas.validadores import Rol

from .base import BaseBeneficios, crear_usuario


def url_alta():
    return reverse('beneficios:festividad_crear')


def url_habilitaciones():
    return reverse('beneficios:habilitaciones')


def url_listado():
    return reverse('beneficios:inscripcion_listado')


def url_reporte(**parametros):
    consulta = '&'.join(f'{clave}={valor}' for clave, valor in parametros.items())
    return f'{reverse("beneficios:reporte")}?{consulta}' if consulta else reverse(
        'beneficios:reporte')


class BaseCobertura(BaseBeneficios):
    """Datos del alta con alcance; el flujo se enciende en cada clase."""

    def datos(self, **cambios):
        datos = dict(
            nombre='Día del Niño', anio=2026, fecha_evento=date(2026, 8, 16),
            apertura_inscripcion=date(2026, 7, 1),
            cierre_inscripcion=date(2026, 8, 10), cupo=50, activa='on',
            alcance=str(self.delegacion.pk))
        datos.update(cambios)
        return datos

    def coberturas_de(self, festividad):
        return list(festividad.coberturas.values_list('delegacion_id', flat=True))

    def crear_sin_cobertura(self, nombre='Sin cobertura', anio=2027):
        """Beneficio histórico: existe, pero ninguna delegación lo cubre."""
        return Festividad.objects.create(
            nombre=nombre, anio=anio, fecha_evento=date(anio, 1, 10),
            apertura_inscripcion=date(anio - 1, 12, 1),
            cierre_inscripcion=date(anio, 1, 5))


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class AltaConAlcanceTests(BaseCobertura):
    """El alta pide el alcance y escribe la cobertura en la misma escritura (S1)."""

    def test_el_alcance_ofrecido_depende_del_rol(self):
        self.client.force_login(self.administrador)
        contenido = self.client.get(url_alta()).content.decode()
        self.assertIn('name="alcance"', contenido)
        self.assertIn('Todas las delegaciones activas', contenido)
        self.assertIn(self.otra_delegacion.nombre, contenido)
        self.assertNotIn(self.delegacion_inactiva.nombre, contenido)

        self.client.force_login(self.delegado)
        contenido = self.client.get(url_alta()).content.decode()
        self.assertIn(f'value="{self.delegacion.pk}" selected', contenido)
        self.assertIn(self.delegacion.nombre, contenido)
        self.assertNotIn('Todas las delegaciones activas', contenido)
        self.assertNotIn(self.otra_delegacion.nombre, contenido)

    def test_el_administrador_crea_para_una_delegacion(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(
            url_alta(), self.datos(alcance=str(self.otra_delegacion.pk)))
        self.assertEqual(respuesta.status_code, 302)
        festividad = Festividad.objects.get(nombre='Día del Niño')
        self.assertEqual(self.coberturas_de(festividad),
                         [self.otra_delegacion.pk])

    def test_el_coordinador_crea_para_todas_las_activas(self):
        self.client.force_login(self.coordinador)
        respuesta = self.client.post(url_alta(), self.datos(alcance=TODAS))
        self.assertEqual(respuesta.status_code, 302)
        festividad = Festividad.objects.get(nombre='Día del Niño')
        self.assertEqual(sorted(self.coberturas_de(festividad)),
                         sorted([self.delegacion.pk, self.otra_delegacion.pk]))

    def test_el_delegado_crea_en_su_delegacion_y_pasa_a_habilitar(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_alta(), self.datos())
        self.assertEqual(respuesta.status_code, 302)
        festividad = Festividad.objects.get(nombre='Día del Niño')
        cobertura = festividad.coberturas.get()
        self.assertEqual(cobertura.delegacion, self.delegacion)
        self.assertEqual(respuesta['Location'],
                         f'{url_habilitaciones()}?cobertura={cobertura.pk}')

    def test_el_delegado_no_crea_para_otra_delegacion(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(
            url_alta(), self.datos(alcance=str(self.otra_delegacion.pk)))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta,
                            'Seleccione una delegación activa a su alcance.')
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_delegado_no_crea_para_todas(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_alta(), self.datos(alcance=TODAS))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_delegacion_inactiva_no_es_una_opcion(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(
            url_alta(), self.datos(alcance=str(self.delegacion_inactiva.pk)))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_alcance_es_obligatorio(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(url_alta(), self.datos(alcance=''))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            'Debe indicar el alcance del beneficio: una delegación o todas.')
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_una_festividad_invalida_no_deja_cobertura(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(
            url_alta(), self.datos(cierre_inscripcion=date(2026, 6, 30)))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Festividad.objects.filter(nombre='Día del Niño').exists())
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class HabilitacionDeInscripcionTests(BaseCobertura):
    """El Delegado habilita cargo y/o Funcionario en su cobertura (S2)."""

    def setUp(self):
        super().setUp()
        self.cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.cobertura_ajena = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.otra_delegacion)

    def datos(self, **cambios):
        datos = dict(cobertura=str(self.cobertura.pk), cargos=[], funcionarios=[])
        datos.update(cambios)
        return datos

    def habilitaciones(self):
        return (HabilitacionCargo.objects.count()
                + HabilitacionFuncionario.objects.count())

    def test_el_delegado_ve_solo_las_coberturas_de_su_delegacion(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_habilitaciones())
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(f'value="{self.cobertura.pk}"', contenido)
        self.assertNotIn(f'value="{self.cobertura_ajena.pk}"', contenido)

    def test_la_pantalla_conserva_el_encabezado_y_resume_las_instrucciones(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(
            f'{url_habilitaciones()}?cobertura={self.cobertura.pk}')
        self.assertContains(respuesta, 'class="beneficios-hero"')
        self.assertContains(respuesta, 'class="beneficios-contexto-modulo"')
        self.assertContains(respuesta, '<h2 id="beneficios-titulo">Habilitar inscripción</h2>', html=True)
        self.assertContains(respuesta, 'Elige al menos un cargo o funcionario.')
        self.assertContains(respuesta, 'Define quién puede inscribir en tu delegación.')
        self.assertContains(respuesta, 'Sin habilitaciones registradas.')
        self.assertNotContains(respuesta, 'La autorización es la unión')

    def test_las_habilitaciones_se_eligen_con_casillas_agrupadas(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_habilitaciones())
        contenido = respuesta.content.decode()
        for campo in ('cargos', 'funcionarios'):
            with self.subTest(campo=campo):
                self.assertRegex(contenido, rf'<input type="checkbox" name="{campo}"')
                self.assertNotIn(f'<select name="{campo}"', contenido)
        self.assertContains(respuesta, '<legend>Cargos habilitados</legend>', html=True)
        self.assertContains(respuesta, '<legend>Funcionarios habilitados</legend>', html=True)
        self.assertContains(respuesta, '<select name="cobertura"')
        self.assertContains(respuesta, 'class="habilitaciones-paneles"')
        self.assertContains(respuesta, 'type="search" id="filtrar-funcionarios"')
        self.assertContains(respuesta, 'type="reset">Restablecer selección</button>')

    def test_los_demas_roles_no_habilitan(self):
        for usuario in (self.administrador, self.coordinador, self.funcionario):
            with self.subTest(usuario=usuario.rol):
                self.client.force_login(usuario)
                self.assertEqual(
                    self.client.get(url_habilitaciones()).status_code, 403)
                self.assertEqual(
                    self.client.post(url_habilitaciones(),
                                     self.datos(cargos=[self.cargo.pk])).status_code,
                    403)
        self.assertEqual(self.habilitaciones(), 0)

    def test_el_delegado_habilita_un_cargo_y_una_persona(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_habilitaciones(), self.datos(
            cargos=[self.cargo.pk], funcionarios=[self.funcionario.pk]))
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(HabilitacionCargo.objects.filter(
            cobertura=self.cobertura, cargo=self.cargo).exists())
        self.assertTrue(HabilitacionFuncionario.objects.filter(
            cobertura=self.cobertura, funcionario=self.funcionario).exists())

    def test_la_cobertura_pedida_queda_seleccionada(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(
            f'{url_habilitaciones()}?cobertura={self.cobertura.pk}')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Habilitaciones registradas')
        self.assertIn(f'value="{self.cobertura.pk}" selected',
                      respuesta.content.decode())

    def test_sin_cargos_ni_funcionarios_no_habilita(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_habilitaciones(), self.datos())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            'Debe indicar al menos un cargo o un Funcionario para habilitar.')
        self.assertEqual(self.habilitaciones(), 0)

    def test_la_cobertura_de_otra_delegacion_responde_403(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_habilitaciones(), self.datos(
            cobertura=str(self.cobertura_ajena.pk), cargos=[self.cargo.pk]))
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.habilitaciones(), 0)

    def test_una_cobertura_inexistente_responde_404(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_habilitaciones(), self.datos(
            cobertura='999999', cargos=[self.cargo.pk]))
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.habilitaciones(), 0)

    def test_un_cargo_inactivo_no_deja_habilitacion(self):
        inactivo = self.cargo.__class__.objects.create(
            nombre='Cargo retirado (demo)', activo=False)
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_habilitaciones(), self.datos(
            cargos=[inactivo.pk], funcionarios=[self.funcionario.pk]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Seleccione cargos activos.')
        self.assertRegex(respuesta.content.decode(),
                         r'<input type="checkbox" name="funcionarios"[^>]*\bchecked\b')
        self.assertEqual(self.habilitaciones(), 0)

    def test_un_funcionario_de_otra_delegacion_no_es_una_opcion(self):
        ajeno = crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion,
            self.cargo)
        self.client.force_login(self.delegado)
        contenido = self.client.get(url_habilitaciones()).content.decode()
        self.assertNotIn(f'value="{ajeno.pk}"', contenido)
        respuesta = self.client.post(url_habilitaciones(), self.datos(
            cargos=[self.cargo.pk], funcionarios=[ajeno.pk]))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.habilitaciones(), 0)

    def test_el_listado_ofrece_habilitar_al_delegado(self):
        self.client.force_login(self.delegado)
        contenido = self.client.get(url_listado()).content.decode()
        self.assertIn(url_habilitaciones(), contenido)

        self.client.force_login(self.administrador)
        contenido = self.client.get(url_listado()).content.decode()
        self.assertNotIn(url_habilitaciones(), contenido)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class OpcionesAcotadasTests(BaseCobertura):
    """Listado y reporte solo ofrecen beneficios con cobertura (S1)."""

    def setUp(self):
        super().setUp()
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.historica = self.crear_sin_cobertura()

    def test_las_opciones_del_listado_se_acotan_a_la_cobertura(self):
        opciones = consultas.opciones(self.delegado)
        self.assertEqual([festividad.pk for festividad in opciones['festividades']],
                         [self.festividad.pk])
        self.assertEqual([delegacion.pk for delegacion in opciones['delegaciones']],
                         [self.delegacion.pk])

    def test_el_listado_del_administrador_no_ofrece_lo_no_cubierto(self):
        opciones = consultas.opciones(self.administrador)
        self.assertEqual([festividad.pk for festividad in opciones['festividades']],
                         [self.festividad.pk])
        self.assertEqual([delegacion.pk for delegacion in opciones['delegaciones']],
                         [self.delegacion.pk])

    def test_el_listado_no_dibuja_las_opciones_fuera_de_cobertura(self):
        self.client.force_login(self.delegado)
        contenido = self.client.get(url_listado()).content.decode()
        self.assertIn(f'value="{self.festividad.pk}"', contenido)
        self.assertNotIn(f'value="{self.otra_festividad.pk}"', contenido)
        self.assertNotIn(f'value="{self.historica.pk}"', contenido)

    def test_el_reporte_elige_una_festividad_cubierta(self):
        self.assertEqual(
            reportes.festividad_seleccionada(None, actor=self.delegado),
            self.festividad)
        self.assertEqual(reportes.festividad_seleccionada(None, actor=None),
                         self.historica)

    def test_el_reporte_del_delegado_no_muestra_otra_festividad(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_reporte())
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn('Navidad 2026', contenido)
        self.assertNotIn(self.historica.nombre, contenido)

    def test_el_reporte_de_una_festividad_fuera_de_alcance_responde_403(self):
        self.client.force_login(self.delegado)
        self.assertEqual(
            self.client.get(url_reporte(festividad=self.historica.pk)).status_code,
            403)

    def test_el_reporte_acota_las_delegaciones_del_filtro(self):
        self.client.force_login(self.administrador)
        contenido = self.client.get(url_reporte()).content.decode()
        self.assertIn(f'value="{self.delegacion.pk}"', contenido)
        self.assertNotIn(f'value="{self.otra_delegacion.pk}"', contenido)


class FlujoApagadoTests(BaseCobertura):
    """Con ``BENEFICIOS_FLUJO_DELEGACION`` apagado todo sigue como antes."""

    def test_el_alta_no_pide_alcance_ni_escribe_cobertura(self):
        self.client.force_login(self.administrador)
        contenido = self.client.get(url_alta()).content.decode()
        self.assertNotIn('name="alcance"', contenido)

        datos = self.datos()
        datos.pop('alcance')
        respuesta = self.client.post(url_alta(), datos)
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'],
                         reverse('beneficios:inscripcion_crear'))
        festividad = Festividad.objects.get(nombre='Día del Niño')
        self.assertEqual(festividad.coberturas.count(), 0)
        self.assertEqual(CoberturaDelegacion.objects.count(), 0)

    def test_el_listado_ofrece_todas_las_festividades_y_delegaciones(self):
        opciones = consultas.opciones(self.delegado)
        self.assertEqual(
            sorted(festividad.pk for festividad in opciones['festividades']),
            sorted([self.festividad.pk, self.otra_festividad.pk]))
        self.assertEqual(
            sorted(delegacion.pk for delegacion in opciones['delegaciones']),
            [self.delegacion.pk])

        opciones = consultas.opciones(self.administrador)
        self.assertIn(self.otra_festividad.pk,
                      [festividad.pk for festividad in opciones['festividades']])
        self.assertEqual(
            sorted(delegacion.pk for delegacion in opciones['delegaciones']),
            sorted([self.delegacion.pk, self.otra_delegacion.pk,
                    self.delegacion_inactiva.pk]))

    def test_el_reporte_sigue_sin_acotar_por_cobertura(self):
        historica = self.crear_sin_cobertura()
        self.assertEqual(reportes.festividad_seleccionada(None), historica)
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_reporte(festividad=historica.pk))
        self.assertEqual(respuesta.status_code, 200)

    def test_la_pantalla_de_habilitacion_no_esta_disponible(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.get(url_habilitaciones()).status_code, 404)

    def test_el_listado_no_ofrece_habilitar(self):
        CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.client.force_login(self.delegado)
        contenido = self.client.get(url_listado()).content.decode()
        self.assertNotIn(url_habilitaciones(), contenido)
