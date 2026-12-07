"""Alta directa por cobertura y los límites del flujo nuevo (S2-S3, S5).

T3 conecta el alta con la cobertura del beneficio: Administración y Coordinación
inscriben en cualquier delegación cubierta, el Delegado solo en la suya y el
Funcionario solo en el beneficio que hoy lo habilita por cargo o por persona,
sin elegir una asignación de cierre. La inscripción queda vinculada a su fila de
cobertura y el modelo vuelve a comprobar cobertura, membresía y cupo con la
festividad ya bloqueada, así que una escritura por URL directa o directa al
servicio no puede saltarse el alcance ni la habilitación.

Después del registro, validar y entregar son tareas del Funcionario fuera del
SGR (S5): esas dos acciones y la asignación de fila del flujo anterior se
rechazan en el servicio y no se ofrecen en la ficha, mientras la lectura, el RUT
enmascarado, la anulación y las inscripciones históricas conservan su
comportamiento. Con ``BENEFICIOS_FLUJO_DELEGACION`` apagado todo sigue por el
camino anterior, que también se comprueba aquí.

Corre contra la base de pruebas SQLite en memoria que ya declara el proyecto.
"""

from datetime import date

from django.core.exceptions import ValidationError
from django.test import override_settings
from django.urls import reverse

from beneficios import entregas
from beneficios.asignaciones import MENSAJE_ASIGNACION_FUERA_DEL_FLUJO, asignar_funcionario
from beneficios.coberturas import funcionarios_habilitados
from beneficios.models import (AUTOR_FUERA_DE_LA_COBERTURA, COBERTURA_NO_CORRESPONDE,
                               ENTREGAR_FUERA_DEL_FLUJO, ESTADO_FUERA_DEL_FLUJO,
                               SIN_HABILITACION, VALIDAR_FUERA_DEL_FLUJO,
                               AsignacionCierre, CoberturaDelegacion, Festividad,
                               HabilitacionCargo, HabilitacionFuncionario,
                               Inscripcion, IntentoDuplicado)
from beneficios.privacidad import enmascarar_rut
from cuentas.validadores import Rol
from indicadores.models import Item
from organizacion.models import Cargo, RegistroAuditoria

from .base import BaseBeneficios, crear_usuario

URL_ALTA = reverse('beneficios:inscripcion_crear')
URL_LISTADO = reverse('beneficios:inscripcion_listado')


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_validar(inscripcion):
    return reverse('beneficios:inscripcion_validar', args=[inscripcion.pk])


def url_entregar(inscripcion):
    return reverse('beneficios:inscripcion_entregar', args=[inscripcion.pk])


def url_anular(inscripcion):
    return reverse('beneficios:inscripcion_anular', args=[inscripcion.pk])


def url_asignar(inscripcion):
    return reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk])


def mensajes(error):
    """Mensajes de un ``ValidationError``, sin importar cómo se construyó."""
    return list(error.exception.messages)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class BaseAltaPorCobertura(BaseBeneficios):
    """El mismo beneficio cubre las dos delegaciones; las habilitaciones se suman."""

    def setUp(self):
        super().setUp()
        self.cobertura = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.delegacion)
        self.cobertura_b = CoberturaDelegacion.objects.create(
            festividad=self.festividad, delegacion=self.otra_delegacion)

    def habilitar_cargo(self, cobertura=None, cargo=None):
        return HabilitacionCargo.objects.create(
            cobertura=cobertura or self.cobertura, cargo=cargo or self.cargo)

    def habilitar_funcionario(self, funcionario, cobertura=None):
        return HabilitacionFuncionario.objects.create(
            cobertura=cobertura or self.cobertura, funcionario=funcionario)

    def inscripcion_por_cobertura(self, **cambios):
        """Alta ya registrada bajo cobertura, sin pasar por la pantalla."""
        datos = dict(cobertura=self.cobertura, creado_por=self.delegado)
        datos.update(cambios)
        return Inscripcion.objects.create(**self.datos_inscripcion(**datos))

    def festividad_cubierta(self, nombre='Beneficio nuevo', cupo=None, delegacion=None):
        festividad = Festividad.objects.create(
            nombre=nombre, anio=2026, fecha_evento=date(2026, 12, 20),
            apertura_inscripcion=date(2026, 11, 1),
            cierre_inscripcion=date(2026, 12, 15), cupo=cupo)
        CoberturaDelegacion.objects.create(
            festividad=festividad, delegacion=delegacion or self.delegacion)
        return festividad


class AltaDirectaDeLosRolesTests(BaseAltaPorCobertura):
    """Los cuatro roles conservan el alta, cada uno en su alcance (S3, CA-03)."""

    def test_el_administrador_vincula_la_cobertura_del_beneficio(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.cobertura, self.cobertura)
        self.assertEqual(inscripcion.festividad, self.festividad)
        self.assertEqual(inscripcion.delegacion, self.delegacion)
        self.assertEqual(inscripcion.creado_por, self.administrador)
        self.assertIsNone(inscripcion.asignacion_cierre)

    def test_el_coordinador_inscribe_en_otra_delegacion_cubierta(self):
        self.client.force_login(self.coordinador)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            delegacion=self.otra_delegacion.pk, agrupacion=self.agrupacion_b.pk,
            rut='22222222-2'))
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.cobertura, self.cobertura_b)
        self.assertEqual(inscripcion.delegacion, self.otra_delegacion)

    def test_el_beneficio_debe_cubrir_la_delegacion_elegida(self):
        solo_b = self.festividad_cubierta(
            nombre='Solo delegación B', delegacion=self.otra_delegacion)
        self.client.force_login(self.administrador)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            festividad=solo_b.pk, delegacion=self.delegacion.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, COBERTURA_NO_CORRESPONDE)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_delegado_inscribe_en_su_delegacion_cubierta(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.cobertura, self.cobertura)
        self.assertEqual(inscripcion.delegacion, self.delegacion)
        self.assertEqual(inscripcion.creado_por, self.delegado)

    def test_el_delegado_no_inscribe_en_un_beneficio_que_no_cubre_su_delegacion(self):
        solo_b = self.festividad_cubierta(
            nombre='Solo delegación B', delegacion=self.otra_delegacion)
        self.client.force_login(self.delegado)
        contenido = self.client.get(URL_ALTA).content.decode()
        self.assertNotIn(str(solo_b), contenido)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(festividad=solo_b.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_funcionario_habilitado_por_su_cargo_inscribe_sin_cierre(self):
        self.habilitar_cargo()
        self.client.force_login(self.funcionario)
        contenido = self.client.get(URL_ALTA).content.decode()
        self.assertIn(str(self.festividad), contenido)
        self.assertNotIn('name="cierre"', contenido)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.cobertura, self.cobertura)
        self.assertEqual(inscripcion.creado_por, self.funcionario)
        self.assertIsNone(inscripcion.asignacion_cierre)
        self.assertIsNone(inscripcion.funcionario_asignado)

    def test_el_funcionario_habilitado_por_persona_inscribe_sin_cierre(self):
        # La habilitación por persona autoriza aunque el cargo no esté habilitado.
        self.habilitar_funcionario(self.funcionario)
        self.client.force_login(self.funcionario)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.get().cobertura, self.cobertura)

    def test_el_funcionario_sin_habilitacion_no_entra_ni_por_url_directa(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(URL_ALTA).status_code, 403)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta()).status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_funcionario_solo_inscribe_en_el_beneficio_que_lo_habilita(self):
        self.habilitar_cargo()
        cubierta_sin_habilitar = self.festividad_cubierta(nombre='Sin habilitación')
        self.client.force_login(self.funcionario)
        contenido = self.client.get(URL_ALTA).content.decode()
        self.assertNotIn(str(cubierta_sin_habilitar), contenido)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            festividad=cubierta_sin_habilitar.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_funcionario_de_otra_delegacion_no_alcanza_el_beneficio(self):
        self.habilitar_cargo()
        self.client.force_login(crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion,
            self.cargo))
        self.assertEqual(self.client.get(URL_ALTA).status_code, 403)


class CoberturasHabilitadasTests(BaseAltaPorCobertura):
    """La cobertura habilitada no puede discrepar del servicio de habilitación."""

    def test_las_coberturas_habilitadas_coinciden_con_el_servicio(self):
        otro_cargo = Cargo.objects.create(nombre='Cargo auxiliar (demo)')
        por_persona = crear_usuario(
            'por.persona@example.com', Rol.FUNCIONARIO, self.delegacion, otro_cargo)
        otra = self.festividad_cubierta(nombre='Otro beneficio')
        tercero = self.festividad_cubierta(nombre='Beneficio sin habilitar')
        self.habilitar_cargo()
        self.habilitar_cargo(cobertura=CoberturaDelegacion.objects.get(
            festividad=otra, delegacion=self.delegacion))
        self.habilitar_funcionario(por_persona)
        for usuario in (self.funcionario, por_persona):
            with self.subTest(usuario=usuario.email):
                esperadas = {
                    cobertura.pk
                    for cobertura in CoberturaDelegacion.objects.all()
                    if funcionarios_habilitados(cobertura).filter(
                        pk=usuario.pk).exists()
                }
                self.assertEqual(
                    set(CoberturaDelegacion.habilitadas_para(usuario)
                        .values_list('pk', flat=True)),
                    esperadas)
        self.assertFalse(CoberturaDelegacion.habilitadas_para(
            self.funcionario).filter(festividad=tercero).exists())

    def test_una_cuenta_inactiva_no_queda_habilitada(self):
        self.habilitar_cargo()
        self.funcionario.is_active = False
        self.funcionario.save()
        self.assertFalse(
            CoberturaDelegacion.habilitadas_para(self.funcionario).exists())


class RevalidacionDelAltaTests(BaseAltaPorCobertura):
    """El modelo revalida cobertura, membresía y cupo al guardar (S3, CA-03)."""

    def test_el_alta_rechaza_la_cobertura_sin_habilitacion(self):
        datos = self.datos_inscripcion(
            cobertura=self.cobertura, creado_por=self.funcionario)
        with self.assertRaises(ValidationError) as error:
            Inscripcion.objects.create(**datos)
        self.assertIn(AUTOR_FUERA_DE_LA_COBERTURA, mensajes(error))
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_alta_rechaza_la_cobertura_de_otra_delegacion(self):
        datos = self.datos_inscripcion(
            delegacion=self.otra_delegacion, cobertura=self.cobertura_b,
            agrupacion=self.agrupacion_b, creado_por=self.delegado)
        with self.assertRaises(ValidationError) as error:
            Inscripcion.objects.create(**datos)
        self.assertIn(AUTOR_FUERA_DE_LA_COBERTURA, mensajes(error))
        self.assertFalse(Inscripcion.objects.exists())

    def test_la_cobertura_debe_corresponder_al_beneficio_y_la_delegacion(self):
        datos = self.datos_inscripcion(
            cobertura=self.cobertura_b, creado_por=self.delegado)
        with self.assertRaises(ValidationError) as error:
            Inscripcion.objects.create(**datos)
        self.assertIn(COBERTURA_NO_CORRESPONDE, mensajes(error))
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_modelo_rechaza_los_estados_de_validacion_y_entrega(self):
        datos = self.datos_inscripcion(
            cobertura=self.cobertura, creado_por=self.delegado,
            estado=Inscripcion.Estado.VALIDADA)
        with self.assertRaises(ValidationError) as error:
            Inscripcion.objects.create(**datos)
        self.assertIn(ESTADO_FUERA_DEL_FLUJO, mensajes(error))
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_alta_por_cobertura_conserva_el_creado_por_y_el_codigo(self):
        inscripcion = self.inscripcion_por_cobertura()
        self.assertEqual(inscripcion.creado_por, self.delegado)
        self.assertEqual(inscripcion.codigo, f'INS-2026-{inscripcion.pk:06d}')
        self.assertIsNone(inscripcion.asignacion_cierre)

    def test_el_cupo_sigue_limitando_el_alta_por_cobertura(self):
        festividad = self.festividad_cubierta(nombre='Cupo único', cupo=1)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(
            URL_ALTA, self.datos_alta(festividad=festividad.pk)).status_code, 302)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            festividad=festividad.pk, rut='33333333-3'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'alcanzó su cupo')
        self.assertEqual(Inscripcion.objects.filter(festividad=festividad).count(), 1)

    def test_el_duplicado_sigue_registrando_el_intento(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta()).status_code, 302)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'RUT ya ingresado.')
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertEqual(IntentoDuplicado.objects.count(), 1)
        self.assertEqual(IntentoDuplicado.objects.get().delegacion, self.delegacion)


class FueraDelFlujoDespuesDelAltaTests(BaseAltaPorCobertura):
    """Validar, entregar y asignar dejan de aplicarse a la fila por cobertura (S5)."""

    def setUp(self):
        super().setUp()
        self.inscripcion = self.inscripcion_por_cobertura()

    def test_el_delegado_no_valida_ni_entrega_la_inscripcion(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(url_validar(self.inscripcion), follow=True)
        self.assertContains(respuesta, VALIDAR_FUERA_DEL_FLUJO)
        self.inscripcion.refresh_from_db()
        self.assertEqual(self.inscripcion.estado, Inscripcion.Estado.INSCRITA)
        self.assertFalse(RegistroAuditoria.objects.filter(
            modelo='inscripcion', objeto_id=self.inscripcion.pk).exists())

        Inscripcion.objects.filter(pk=self.inscripcion.pk).update(
            estado=Inscripcion.Estado.VALIDADA)
        respuesta = self.client.post(url_entregar(self.inscripcion), follow=True)
        self.assertContains(respuesta, ENTREGAR_FUERA_DEL_FLUJO)
        self.inscripcion.refresh_from_db()
        self.assertEqual(self.inscripcion.estado, Inscripcion.Estado.VALIDADA)
        self.assertIsNone(self.inscripcion.entregado_en)

    def test_el_servicio_rechaza_validar_y_entregar(self):
        with self.assertRaises(ValidationError) as error:
            entregas.validar(self.inscripcion, actor=self.delegado)
        self.assertIn(VALIDAR_FUERA_DEL_FLUJO, mensajes(error))
        Inscripcion.objects.filter(pk=self.inscripcion.pk).update(
            estado=Inscripcion.Estado.VALIDADA)
        self.inscripcion.refresh_from_db()
        with self.assertRaises(ValidationError) as error:
            entregas.entregar(self.inscripcion, actor=self.delegado)
        self.assertIn(ENTREGAR_FUERA_DEL_FLUJO, mensajes(error))

    def test_los_destinos_disponibles_no_ofrecen_validar_ni_entregar(self):
        self.assertEqual(
            entregas.destinos_disponibles(self.inscripcion, self.delegado),
            frozenset({Inscripcion.Estado.ANULADA}))
        Inscripcion.objects.filter(pk=self.inscripcion.pk).update(
            estado=Inscripcion.Estado.VALIDADA)
        self.inscripcion.refresh_from_db()
        self.assertEqual(
            entregas.destinos_disponibles(self.inscripcion, self.delegado),
            frozenset({Inscripcion.Estado.ANULADA}))

    def test_la_ficha_no_ofrece_validar_entregar_ni_asignar(self):
        self.client.force_login(self.delegado)
        contenido = self.client.get(url_detalle(self.inscripcion)).content.decode()
        self.assertNotIn(url_validar(self.inscripcion), contenido)
        self.assertNotIn(url_entregar(self.inscripcion), contenido)
        self.assertNotIn(url_asignar(self.inscripcion), contenido)
        self.assertIn(url_anular(self.inscripcion), contenido)

    def test_el_delegado_no_asigna_la_inscripcion_por_cobertura(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(
            url_asignar(self.inscripcion), {'funcionario': self.funcionario.pk},
            follow=True)
        self.assertContains(respuesta, MENSAJE_ASIGNACION_FUERA_DEL_FLUJO)
        self.inscripcion.refresh_from_db()
        self.assertIsNone(self.inscripcion.funcionario_asignado)
        self.assertFalse(self.inscripcion.permite_asignar())

    def test_el_servicio_rechaza_la_asignacion_de_fila(self):
        with self.assertRaises(ValidationError) as error:
            asignar_funcionario(
                self.inscripcion, funcionario=self.funcionario, actor=self.delegado)
        self.assertIn(MENSAJE_ASIGNACION_FUERA_DEL_FLUJO, mensajes(error))
        self.inscripcion.refresh_from_db()
        self.assertIsNone(self.inscripcion.funcionario_asignado)


class LecturaYAnulacionTests(BaseAltaPorCobertura):
    """La ficha conserva su lectura, su privacidad y la anulación (REQ-13, S5)."""

    def test_el_detalle_explica_que_validar_y_entregar_ocurren_fuera_del_sgr(self):
        inscripcion = self.inscripcion_por_cobertura()
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_detalle(inscripcion))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'fuera del SGR')

    def test_el_coordinador_ve_el_rut_enmascarado_del_menor(self):
        inscripcion = self.inscripcion_por_cobertura()
        self.client.force_login(self.coordinador)
        respuesta = self.client.get(url_detalle(inscripcion))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, enmascarar_rut('12345678-5'))
        self.assertNotContains(respuesta, '12345678-5')

    def test_el_funcionario_que_registro_por_cobertura_ve_su_inscripcion(self):
        self.habilitar_cargo()
        inscripcion = self.inscripcion_por_cobertura(creado_por=self.funcionario)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(url_detalle(inscripcion)).status_code, 200)
        self.assertContains(self.client.get(URL_LISTADO), inscripcion.codigo)

    def test_el_delegado_puede_anular_la_inscripcion_por_cobertura(self):
        inscripcion = self.inscripcion_por_cobertura()
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(url_anular(inscripcion)).status_code, 302)
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.ANULADA)

    def test_una_inscripcion_historica_conserva_validar_entregar_y_asignar(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 302)
        self.assertEqual(self.client.post(
            url_asignar(inscripcion),
            {'funcionario': self.funcionario.pk}).status_code, 302)
        self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 302)
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(inscripcion.funcionario_asignado, self.funcionario)


class FlujoAnteriorApagadoTests(BaseBeneficios):
    """Con el flujo apagado el Funcionario sigue inscribiendo por su cierre (S2)."""

    def setUp(self):
        super().setUp()
        self.item = Item.objects.create(
            nombre='Cierre de inscripciones', cargo=self.cargo,
            delegacion=self.delegacion)

    def crear_asignacion(self):
        return AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)

    def test_el_funcionario_sin_asignacion_de_cierre_no_entra(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(URL_ALTA).status_code, 403)
        self.assertContains(
            self.client.get(URL_LISTADO), 'Inscripciones', status_code=200)

    def test_el_funcionario_con_asignacion_registra_sin_cobertura(self):
        asignacion = self.crear_asignacion()
        self.client.force_login(self.funcionario)
        contenido = self.client.get(URL_ALTA).content.decode()
        self.assertIn('name="cierre"', contenido)
        self.assertNotIn('name="festividad"', contenido)
        datos = self.datos_alta()
        datos.pop('festividad')
        datos.pop('delegacion')
        datos['cierre'] = asignacion.pk
        respuesta = self.client.post(URL_ALTA, datos)
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertIsNone(inscripcion.cobertura)
        self.assertEqual(inscripcion.asignacion_cierre, asignacion)

    def test_el_alta_directa_no_pide_cobertura_ni_la_escribe(self):
        self.client.force_login(self.delegado)
        contenido = self.client.get(URL_ALTA).content.decode()
        self.assertNotIn('cobertura', contenido)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta()).status_code, 302)
        self.assertIsNone(Inscripcion.objects.get().cobertura)
