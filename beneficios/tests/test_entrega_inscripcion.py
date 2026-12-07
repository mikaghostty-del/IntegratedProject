"""Entrega, estados y auditoría de la inscripción (S7, S9, RN-08, RN-12, RN-23).

Estados: ``inscrita`` → ``validada`` → ``entregada``, con ``anulada`` desde
``inscrita`` o ``validada``; desde ``entregada`` no se sale y no hay retrocesos.
Validar y entregar los puede hacer el Delegado de la delegación y el Funcionario
asignado; anular queda en el Delegado. La entrega se registra solo con marca,
fecha y responsable (sin archivos), no se duplica y cada cambio de estado deja
auditoría con actor, fecha y hora. La ventana de inscripción condiciona solo la
creación, así que asignar, validar y entregar funcionan después del cierre.
"""

from datetime import date
from unittest.mock import patch

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from beneficios.entregas import anular, entregar, transicionar, validar
from beneficios.models import Inscripcion
from cuentas.validadores import Rol
from organizacion.models import RegistroAuditoria

from .base import BaseBeneficios, crear_usuario

# El cierre de la ventana de la festividad de las pruebas es el 15 de diciembre.
DESPUES_DEL_CIERRE = date(2026, 12, 16)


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


def auditorias(inscripcion):
    return RegistroAuditoria.objects.filter(
        modelo='inscripcion', objeto_id=inscripcion.pk).order_by('pk')


class TransicionesValidasTests(BaseBeneficios):
    def test_el_delegado_valida_la_inscripcion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        antes = timezone.now()

        respuesta = self.client.post(url_validar(inscripcion))

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(inscripcion))
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.VALIDADA)
        self.assertIsNone(guardada.entregado_en)
        self.assertIsNone(guardada.entregado_por)
        self.assertEqual(guardada.estado_visible(), 'Validada')
        self.assertTrue(guardada.permite_asignar())
        registro = auditorias(inscripcion).get()
        self.assertEqual(registro.actor, self.delegado)
        self.assertGreaterEqual(registro.fecha, antes)
        self.assertEqual(registro.detalle['estado_anterior'], 'inscrita')
        self.assertEqual(registro.detalle['estado_nuevo'], 'validada')

    def test_el_delegado_entrega_una_inscripcion_validada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        antes = timezone.now()

        respuesta = self.client.post(url_entregar(inscripcion))

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(inscripcion))
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertGreaterEqual(guardada.entregado_en, antes)
        self.assertLessEqual(guardada.entregado_en, timezone.now())
        self.assertEqual(guardada.entregado_por, self.delegado)
        self.assertTrue(guardada.tiene_entrega())
        self.assertFalse(guardada.permite_asignar())
        self.assertEqual(guardada.estado_visible(), 'Entregada')
        # Una marca, una fecha y un responsable: la entrega no guarda archivos.
        archivos = [campo.name for campo in Inscripcion._meta.get_fields()
                    if campo.get_internal_type() == 'FileField']
        self.assertEqual(archivos, [])
        entregas = auditorias(inscripcion).filter(detalle__estado_nuevo='entregada').get()
        self.assertEqual(entregas.actor, self.delegado)
        self.assertEqual(entregas.detalle['estado_anterior'], 'validada')

    def test_el_funcionario_asignado_valida_y_entrega(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.funcionario)

        self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 302)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.VALIDADA)
        self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 302)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_por, self.funcionario)
        actores = list(auditorias(inscripcion).values_list('actor__pk', flat=True))
        self.assertEqual(actores, [self.funcionario.pk, self.funcionario.pk])

    def test_el_delegado_entrega_una_inscripcion_asignada_sin_quitar_la_asignacion(self):
        # El responsable de la entrega es quien la registra; el punto acredita al
        # asignado (RN-22), que es T4.
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.entregado_por, self.delegado)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)

    def test_el_delegado_anula_una_inscripcion_inscrita(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_anular(inscripcion))

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(inscripcion))
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ANULADA)
        self.assertIsNone(guardada.entregado_en)
        self.assertIsNone(guardada.entregado_por)
        self.assertEqual(guardada.estado_visible(), 'Anulada')
        self.assertFalse(guardada.permite_asignar())
        registro = auditorias(inscripcion).get()
        self.assertEqual(registro.actor, self.delegado)
        self.assertEqual(registro.detalle['estado_nuevo'], 'anulada')

    def test_el_delegado_anula_una_inscripcion_validada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))

        self.client.post(url_anular(inscripcion))

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ANULADA)
        self.assertIsNone(guardada.entregado_en)
        self.assertEqual(
            list(auditorias(inscripcion).values_list(
                'detalle__estado_nuevo', flat=True)),
            ['validada', 'anulada'])


class TransicionesInvalidasTests(BaseBeneficios):
    def test_no_se_entrega_una_inscripcion_sin_validar(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_entregar(inscripcion), follow=True)

        self.assertContains(respuesta,
                            'La inscripción debe validarse antes de registrar la entrega.')
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.INSCRITA)
        self.assertIsNone(guardada.entregado_en)
        self.assertIsNone(guardada.entregado_por)
        self.assertFalse(auditorias(inscripcion).exists())

    def test_una_inscripcion_validada_no_vuelve_a_inscrita(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))

        respuesta = self.client.post(url_validar(inscripcion), follow=True)

        self.assertContains(
            respuesta, 'La inscripción no puede pasar de «Validada» a «Validada».')
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.VALIDADA)
        self.assertEqual(auditorias(inscripcion).count(), 1)

    def test_una_inscripcion_entregada_no_admite_cambios_de_estado(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))
        entregada = Inscripcion.objects.get(pk=inscripcion.pk)

        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            with self.subTest(url=url):
                respuesta = self.client.post(url, follow=True)
                self.assertContains(
                    respuesta,
                    'La inscripción ya tiene una entrega registrada y no admite cambios')
                guardada = Inscripcion.objects.get(pk=inscripcion.pk)
                self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
                self.assertEqual(guardada.entregado_en, entregada.entregado_en)
                self.assertEqual(guardada.entregado_por, self.delegado)
        self.assertEqual(auditorias(inscripcion).count(), 2)

    def test_una_inscripcion_anulada_no_admite_cambios_de_estado(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_anular(inscripcion))

        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            with self.subTest(url=url):
                respuesta = self.client.post(url, follow=True)
                self.assertContains(
                    respuesta,
                    'La inscripción está anulada y no admite cambios de estado.')
                self.assertEqual(
                    Inscripcion.objects.get(pk=inscripcion.pk).estado,
                    Inscripcion.Estado.ANULADA)
        self.assertEqual(auditorias(inscripcion).count(), 1)

    def test_la_entrega_duplicada_se_rechaza_sin_alterar_el_registro(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))
        primera = Inscripcion.objects.get(pk=inscripcion.pk)

        respuesta = self.client.post(url_entregar(inscripcion), follow=True)

        self.assertContains(
            respuesta, 'La inscripción ya tiene una entrega registrada y no admite cambios')
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_en, primera.entregado_en)
        self.assertEqual(guardada.entregado_por, primera.entregado_por)
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertEqual(auditorias(inscripcion).count(), 2)

    def test_el_servicio_rechaza_un_destino_que_no_existe(self):
        inscripcion = self.crear_inscripcion()

        with self.assertRaisesMessage(ValidationError, 'no es válido'):
            transicionar(inscripcion, destino='entregadísima', actor=self.delegado)

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)
        self.assertFalse(auditorias(inscripcion).exists())

    def test_el_modelo_exige_fecha_y_responsable_para_el_estado_entregada(self):
        inscripcion = self.crear_inscripcion()
        for cambios in (
                {'estado': Inscripcion.Estado.ENTREGADA},
                {'estado': Inscripcion.Estado.ENTREGADA, 'entregado_en': timezone.now()},
                {'estado': Inscripcion.Estado.ENTREGADA, 'entregado_por': self.delegado}):
            with self.subTest(cambios=cambios):
                guardada = Inscripcion.objects.get(pk=inscripcion.pk)
                for campo, valor in cambios.items():
                    setattr(guardada, campo, valor)
                with self.assertRaisesMessage(
                        ValidationError, 'La entrega requiere fecha y responsable'):
                    guardada.save()
                self.assertEqual(
                    Inscripcion.objects.get(pk=inscripcion.pk).estado,
                    Inscripcion.Estado.INSCRITA)

    def test_el_modelo_rechaza_la_entrega_sin_marca_de_entregado(self):
        inscripcion = self.crear_inscripcion()
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        guardada.entregado_en = timezone.now()
        guardada.entregado_por = self.delegado

        with self.assertRaisesMessage(
                ValidationError, 'Solo una inscripción entregada registra fecha y responsable'):
            guardada.save()

    def test_la_base_rechaza_el_estado_y_la_entrega_incoherentes(self):
        inscripcion = self.crear_inscripcion()
        for cambios in (
                {'estado': 'entregada'},
                {'estado': 'desconocida'},
                {'entregado_en': timezone.now(), 'entregado_por_id': self.delegado.pk}):
            with self.subTest(cambios=cambios):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        Inscripcion.objects.filter(pk=inscripcion.pk).update(**cambios)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)


class PermisosDeTransicionTests(BaseBeneficios):
    def test_el_funcionario_no_asignado_no_valida_ni_entrega(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        otro = crear_usuario(
            'funcionario3@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.client.force_login(otro)

        for url in (url_validar(inscripcion), url_entregar(inscripcion)):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)

    def test_el_funcionario_de_otra_delegacion_no_valida_ni_entrega(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        ajeno = crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        self.client.force_login(ajeno)

        for url in (url_validar(inscripcion), url_entregar(inscripcion)):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)

    def test_el_delegado_de_otra_delegacion_no_valida_ni_entrega_ni_anula(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado_b)

        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)
        self.assertFalse(auditorias(inscripcion).exists())

    def test_coordinador_y_administrador_no_validan_ni_entregan_ni_anulan(self):
        inscripcion = self.crear_inscripcion()
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            for url in (url_validar(inscripcion), url_entregar(inscripcion),
                        url_anular(inscripcion)):
                with self.subTest(usuario=usuario, url=url):
                    self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)

    def test_el_funcionario_no_anula(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(url_anular(inscripcion)).status_code, 403)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)

    def test_anonimo_va_al_login(self):
        inscripcion = self.crear_inscripcion()
        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            with self.subTest(url=url):
                respuesta = self.client.post(url)
                self.assertEqual(respuesta.status_code, 302)
                self.assertIn('/login/', respuesta['Location'])

    def test_las_acciones_solo_se_aceptan_por_post(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 405)

    def test_el_servicio_rechaza_por_fuera_de_la_vista(self):
        # El alcance se comprueba en el servicio: la vista no es la única barrera.
        inscripcion = self.crear_inscripcion()
        with self.assertRaisesMessage(PermissionDenied, 'no está a su alcance'):
            validar(inscripcion, actor=self.delegado_b)
        with self.assertRaises(PermissionDenied):
            entregar(inscripcion, actor=self.funcionario)
        with self.assertRaises(PermissionDenied):
            anular(inscripcion, actor=self.coordinador)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).estado, Inscripcion.Estado.INSCRITA)


class VentanaSoloEnLaCreacionTests(BaseBeneficios):
    def test_crear_despues_del_cierre_se_rechaza(self):
        with patch('django.utils.timezone.localdate',
                   return_value=DESPUES_DEL_CIERRE):
            with self.assertRaisesMessage(
                    ValidationError, 'fuera de la ventana de la festividad'):
                self.crear_inscripcion()
            self.assertEqual(Inscripcion.objects.count(), 0)

            self.client.force_login(self.delegado)
            respuesta = self.client.post(
                reverse('beneficios:inscripcion_crear'), self.datos_alta())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'fuera de la ventana de la festividad')
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_asignar_despues_del_cierre_esta_permitido(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        with patch('django.utils.timezone.localdate',
                   return_value=DESPUES_DEL_CIERRE):
            respuesta = self.client.post(
                url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)
        self.assertEqual(guardada.asignado_por, self.delegado)

    def test_validar_y_entregar_despues_del_cierre_estan_permitidos(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.funcionario)

        with patch('django.utils.timezone.localdate',
                   return_value=DESPUES_DEL_CIERRE):
            self.assertEqual(self.client.post(url_validar(inscripcion)).status_code, 302)
            self.assertEqual(self.client.post(url_entregar(inscripcion)).status_code, 302)

        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.estado, Inscripcion.Estado.ENTREGADA)
        self.assertEqual(guardada.entregado_por, self.funcionario)

    def test_editar_despues_del_cierre_esta_permitido(self):
        inscripcion = self.crear_inscripcion()

        with patch('django.utils.timezone.localdate',
                   return_value=DESPUES_DEL_CIERRE):
            inscripcion.telefono = '900000000'
            inscripcion.save()

        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).telefono, '900000000')

    def test_la_ventana_sigue_condicionando_la_creacion_dentro_del_plazo(self):
        # PRESERVE: la regla anterior para el alta no cambia.
        limites = ((self.festividad.apertura_inscripcion, '11111111-1'),
                   (self.festividad.cierre_inscripcion, '22222222-2'))
        for fecha, rut in limites:
            with self.subTest(fecha=fecha):
                with patch('django.utils.timezone.localdate', return_value=fecha):
                    inscripcion = self.crear_inscripcion(
                        persona=self.crear_persona(rut=rut))
                self.assertEqual(inscripcion.estado, Inscripcion.Estado.INSCRITA)


class AuditoriaDeTransicionesTests(BaseBeneficios):
    def test_cada_transicion_registra_actor_fecha_y_estados(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.delegado)
        antes = timezone.now()
        self.client.post(url_validar(inscripcion))
        self.client.force_login(self.funcionario)
        self.client.post(url_entregar(inscripcion))

        registros = list(auditorias(inscripcion))
        self.assertEqual(len(registros), 2)
        self.assertEqual([registro.actor for registro in registros],
                         [self.delegado, self.funcionario])
        for registro in registros:
            self.assertEqual(registro.accion, RegistroAuditoria.Accion.MODIFICACION)
            self.assertGreaterEqual(registro.fecha, antes)
            self.assertEqual(registro.detalle['campos'], ['estado'])
        self.assertEqual(
            [(registro.detalle['estado_anterior'], registro.detalle['estado_nuevo'])
             for registro in registros],
            [('inscrita', 'validada'), ('validada', 'entregada')])

    def test_la_anulacion_queda_auditada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        self.client.post(url_anular(inscripcion))

        registro = auditorias(inscripcion).get()
        self.assertEqual(registro.actor, self.delegado)
        self.assertEqual(registro.detalle['estado_anterior'], 'inscrita')
        self.assertEqual(registro.detalle['estado_nuevo'], 'anulada')
        self.assertIsNotNone(registro.fecha)

    def test_el_detalle_muestra_la_auditoria_con_actor_y_hora(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))
        registros = list(auditorias(inscripcion))
        self.client.force_login(self.administrador)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn('Inscrita → Validada', contenido)
        self.assertIn('Validada → Entregada', contenido)
        self.assertLess(contenido.index('Inscrita → Validada'),
                        contenido.index('Validada → Entregada'))
        self.assertIn(self.delegado.get_full_name(), contenido)
        for registro in registros:
            self.assertIn(
                timezone.localtime(registro.fecha).strftime('%d/%m/%Y %H:%M'), contenido)
        self.assertEqual(len(respuesta.context['auditorias']), 2)

    def test_el_detalle_sin_transiciones_no_inventa_auditoria(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        respuesta = self.client.get(url_detalle(inscripcion))
        self.assertEqual(list(respuesta.context['auditorias']), [])
        self.assertContains(respuesta, 'Sin cambios de estado registrados.')


class AccionesEnElDetalleTests(BaseBeneficios):
    def test_el_delegado_ve_validar_y_anular_en_una_inscripcion_inscrita(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertIn(url_validar(inscripcion), contenido)
        self.assertIn(url_anular(inscripcion), contenido)
        self.assertNotIn(url_entregar(inscripcion), contenido)
        self.assertIn('Validar', contenido)
        self.assertIn('Anular', contenido)

    def test_el_delegado_ve_entregar_y_anular_en_una_inscripcion_validada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertIn(url_entregar(inscripcion), contenido)
        self.assertIn(url_anular(inscripcion), contenido)
        self.assertNotIn(url_validar(inscripcion), contenido)

    def test_una_inscripcion_entregada_no_ofrece_acciones(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            self.assertNotIn(url, contenido)
        self.assertIn('Entregada', contenido)
        self.assertIn(self.delegado.get_full_name(), contenido)
        self.assertIn(timezone.localtime(guardada.entregado_en)
                      .strftime('%d/%m/%Y %H:%M'), contenido)

    def test_el_funcionario_asignado_ve_solo_las_acciones_de_ejecucion(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertIn(url_validar(inscripcion), contenido)
        self.assertNotIn(url_entregar(inscripcion), contenido)
        self.assertNotIn(url_anular(inscripcion), contenido)

    def test_el_coordinador_ve_el_detalle_sin_acciones(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.coordinador)

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        for url in (url_validar(inscripcion), url_entregar(inscripcion),
                    url_anular(inscripcion)):
            self.assertNotIn(url, contenido)


class MensajesDeLasAccionesTests(BaseBeneficios):
    """PRESERVE: el mensaje de validar, entregar y anular no cambia (S7, S9, L22)."""

    def test_los_mensajes_de_validar_entregar_y_anular_se_conservan(self):
        inscripcion = self.crear_inscripcion()
        otra = self.crear_inscripcion(
            persona=self.crear_persona('11111111-1', 'Menor Anulado'))
        self.client.force_login(self.delegado)

        respuesta = self.client.post(url_validar(inscripcion), follow=True)
        self.assertContains(
            respuesta, f'Inscripción {inscripcion.codigo} validada.')

        respuesta = self.client.post(url_entregar(inscripcion), follow=True)
        self.assertContains(
            respuesta, f'Inscripción {inscripcion.codigo}: entrega registrada.')

        respuesta = self.client.post(url_anular(otra), follow=True)
        self.assertContains(respuesta, f'Inscripción {otra.codigo} anulada.')


class AsignacionDespuesDeLaEntregaTests(BaseBeneficios):
    def test_no_se_puede_reasignar_una_inscripcion_entregada(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))
        self.client.post(url_entregar(inscripcion))
        otro = crear_usuario(
            'funcionario2@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': otro.pk}, follow=True)

        self.assertContains(respuesta, 'ya no admite cambios: no se asigna')
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)
        self.assertEqual(guardada.asignado_por, self.delegado)

    def test_no_se_puede_asignar_una_inscripcion_anulada(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_anular(inscripcion))

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk}, follow=True)

        self.assertContains(respuesta, 'no admite cambios')
        self.assertIsNone(
            Inscripcion.objects.get(pk=inscripcion.pk).funcionario_asignado)

    def test_la_asignacion_sigue_disponible_antes_de_la_entrega(self):
        # PRESERVE: el comportamiento de T3a no cambia antes de la entrega.
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)
        self.assertEqual(guardada.estado, Inscripcion.Estado.INSCRITA)

    def test_la_asignacion_sigue_disponible_despues_de_validar(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_validar(inscripcion))

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            Inscripcion.objects.get(pk=inscripcion.pk).funcionario_asignado,
            self.funcionario)
