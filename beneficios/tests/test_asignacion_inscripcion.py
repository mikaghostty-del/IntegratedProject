"""Asignación de la inscripción a un Funcionario y pantalla de detalle (S6, RN-18).

El Delegado asigna a un Funcionario **de su propia delegación** por la pantalla
de detalle y el rechazo se comprueba en el servidor, también por URL directa.
Quién asignó y cuándo se guardan y se muestran; el cambio se permite mientras no
haya entrega registrada (la entrega es T3b).
"""

from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from beneficios.models import Inscripcion
from cuentas.validadores import Rol

from .base import BaseBeneficios, crear_usuario


def url_detalle(inscripcion):
    return reverse('beneficios:inscripcion_detalle', args=[inscripcion.pk])


def url_asignar(inscripcion):
    return reverse('beneficios:inscripcion_asignar', args=[inscripcion.pk])


class AsignacionTests(BaseBeneficios):
    def setUp(self):
        super().setUp()
        self.segundo_funcionario = crear_usuario(
            'funcionario2@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.funcionario_ajeno = crear_usuario(
            'funcionario.b@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        self.funcionario_inactivo = crear_usuario(
            'funcionario.inactivo@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.funcionario_inactivo.is_active = False
        self.funcionario_inactivo.save()

    def test_delegado_asigna_a_un_funcionario_de_su_delegacion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        antes = timezone.now()

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], url_detalle(inscripcion))
        self.assertEqual(Inscripcion.objects.count(), 1)
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.funcionario_asignado, self.funcionario)
        self.assertEqual(inscripcion.asignado_por, self.delegado)
        self.assertIsNotNone(inscripcion.asignado_en)
        self.assertGreaterEqual(inscripcion.asignado_en, antes)
        self.assertLessEqual(inscripcion.asignado_en, timezone.now())
        # La asignación no altera la identidad ni la delegación de la inscripción.
        self.assertEqual(inscripcion.delegacion, self.delegacion)
        self.assertEqual(inscripcion.creado_por, self.delegado)

    def test_cambia_la_asignacion_antes_de_la_entrega(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk}).status_code, 302)
        primera = Inscripcion.objects.get(pk=inscripcion.pk)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.segundo_funcionario.pk})

        self.assertEqual(respuesta.status_code, 302)
        inscripcion.refresh_from_db()
        self.assertEqual(inscripcion.funcionario_asignado, self.segundo_funcionario)
        self.assertEqual(inscripcion.asignado_por, self.delegado)
        self.assertGreaterEqual(inscripcion.asignado_en, primera.asignado_en)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_rechaza_funcionario_de_otra_delegacion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario_ajeno.pk})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Funcionario activo de su delegación')
        inscripcion.refresh_from_db()
        self.assertIsNone(inscripcion.funcionario_asignado)
        self.assertIsNone(inscripcion.asignado_por)
        self.assertIsNone(inscripcion.asignado_en)

    def test_rechaza_funcionario_inactivo(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario_inactivo.pk})

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Funcionario activo de su delegación')
        inscripcion.refresh_from_db()
        self.assertIsNone(inscripcion.funcionario_asignado)

    def test_rechaza_un_destinatario_que_no_es_funcionario(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        for destinatario in (self.delegado, self.delegado_b, self.coordinador,
                             self.administrador):
            with self.subTest(destinatario=destinatario):
                respuesta = self.client.post(
                    url_asignar(inscripcion), {'funcionario': destinatario.pk})
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'Funcionario activo de su delegación')
                inscripcion.refresh_from_db()
                self.assertIsNone(inscripcion.funcionario_asignado)

    def test_exige_elegir_un_funcionario(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        for datos in ({}, {'funcionario': ''}):
            with self.subTest(datos=datos):
                respuesta = self.client.post(url_asignar(inscripcion), datos)
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn('funcionario',
                              respuesta.context['form_asignacion'].errors)
                inscripcion.refresh_from_db()
                self.assertIsNone(inscripcion.funcionario_asignado)

    def test_otros_roles_no_asignan_ni_por_url_directa(self):
        inscripcion = self.crear_inscripcion()
        for usuario in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(usuario=usuario):
                self.client.force_login(usuario)
                respuesta = self.client.post(
                    url_asignar(inscripcion), {'funcionario': self.funcionario.pk})
                self.assertEqual(respuesta.status_code, 403)
                inscripcion.refresh_from_db()
                self.assertIsNone(inscripcion.funcionario_asignado)
                self.assertIsNone(inscripcion.asignado_por)

    def test_delegado_de_otra_delegacion_no_asigna(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado_b)

        respuesta = self.client.post(
            url_asignar(inscripcion), {'funcionario': self.funcionario.pk})

        self.assertEqual(respuesta.status_code, 403)
        inscripcion.refresh_from_db()
        self.assertIsNone(inscripcion.funcionario_asignado)

    def test_la_asignacion_solo_se_acepta_por_post(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.get(url_asignar(inscripcion)).status_code, 405)


class ModeloAsignacionTests(BaseBeneficios):
    def test_el_modelo_rechaza_destinatarios_invalidos_sin_pasar_por_la_vista(self):
        inactivo = crear_usuario(
            'inactivo@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        inactivo.is_active = False
        inactivo.save()
        ajeno = crear_usuario(
            'ajeno@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        for rut, destinatario in zip(
                ('11111111-1', '22222222-2', '9876543-3'), (ajeno, inactivo, self.delegado)):
            with self.subTest(destinatario=destinatario):
                with self.assertRaisesMessage(
                        ValidationError, 'Funcionario activo de la misma delegación'):
                    self.crear_inscripcion(
                        persona=self.crear_persona(rut=rut),
                        funcionario_asignado=destinatario)
                self.assertEqual(Inscripcion.objects.count(), 0)

    def test_editar_otros_datos_conserva_la_asignacion(self):
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        inscripcion.telefono = '900000000'
        inscripcion.save()
        guardada = Inscripcion.objects.get(pk=inscripcion.pk)
        self.assertEqual(guardada.telefono, '900000000')
        self.assertEqual(guardada.funcionario_asignado, self.funcionario)
        self.assertEqual(guardada.asignado_por, self.delegado)
        self.assertEqual(guardada.asignado_en, inscripcion.asignado_en)

    def test_una_asignacion_historica_sigue_valida_si_el_funcionario_se_desactiva(self):
        # La asignación ya guardada no se revalida: desactivar la cuenta después
        # no puede dejar la inscripción histórica sin poder editarse.
        inscripcion = self.crear_inscripcion(
            funcionario_asignado=self.funcionario, asignado_por=self.delegado,
            asignado_en=timezone.now())
        self.funcionario.is_active = False
        self.funcionario.save()
        inscripcion.telefono = '900000000'
        inscripcion.save()
        self.assertEqual(Inscripcion.objects.get(pk=inscripcion.pk).telefono, '900000000')


class DetalleInscripcionTests(BaseBeneficios):
    def test_detalle_muestra_persona_festividad_delegacion_estado_y_asignacion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        for texto in (inscripcion.codigo, 'Menor Demo', '12.345.678-5',
                      str(self.festividad), str(self.delegacion), 'Inscrita',
                      'Sin asignar'):
            self.assertIn(texto, contenido)
        self.assertIn('name="funcionario"', contenido)
        self.assertIn(url_asignar(inscripcion), contenido)

    def test_detalle_muestra_quien_asigno_y_cuando(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado)
        self.client.post(url_asignar(inscripcion), {'funcionario': self.funcionario.pk})
        inscripcion.refresh_from_db()

        respuesta = self.client.get(url_detalle(inscripcion))

        contenido = respuesta.content.decode()
        self.assertIn(self.funcionario.get_full_name(), contenido)
        self.assertIn(self.delegado.get_full_name(), contenido)
        # La fecha se muestra en la zona horaria local, no en UTC.
        self.assertIn(timezone.localtime(inscripcion.asignado_en)
                      .strftime('%d/%m/%Y %H:%M'), contenido)
        self.assertNotIn('Sin asignar', contenido)
        # El Delegado puede reasignar: la acción sigue disponible antes de la entrega.
        self.assertIn('name="funcionario"', contenido)

    def test_el_funcionario_asignado_ve_el_detalle_sin_la_accion(self):
        inscripcion = self.crear_inscripcion(funcionario_asignado=self.funcionario)
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(url_detalle(inscripcion))

        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn(inscripcion.codigo, contenido)
        self.assertNotIn('name="funcionario"', contenido)
        self.assertNotIn(url_asignar(inscripcion), contenido)

    def test_el_funcionario_no_asignado_no_ve_la_inscripcion(self):
        inscripcion = self.crear_inscripcion(funcionario_asignado=self.funcionario)
        otro_funcionario = crear_usuario(
            'funcionario3@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.client.force_login(otro_funcionario)
        self.assertEqual(self.client.get(url_detalle(inscripcion)).status_code, 403)

    def test_el_delegado_de_otra_delegacion_no_ve_la_inscripcion(self):
        inscripcion = self.crear_inscripcion()
        self.client.force_login(self.delegado_b)
        self.assertEqual(self.client.get(url_detalle(inscripcion)).status_code, 403)

    def test_coordinador_y_administrador_ven_el_detalle_sin_asignar(self):
        inscripcion = self.crear_inscripcion()
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(usuario=usuario):
                self.client.force_login(usuario)
                respuesta = self.client.get(url_detalle(inscripcion))
                self.assertEqual(respuesta.status_code, 200)
                self.assertIn(inscripcion.codigo, respuesta.content.decode())
                # Solo el Delegado de la delegación asigna (RN-18).
                self.assertNotIn('name="funcionario"', respuesta.content.decode())

    def test_anonimo_va_al_login(self):
        inscripcion = self.crear_inscripcion()
        respuesta = self.client.get(url_detalle(inscripcion))
        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/login/', respuesta['Location'])
        self.assertIn(url_detalle(inscripcion), respuesta['Location'])

    def test_detalle_inexistente_da_404(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(
            reverse('beneficios:inscripcion_detalle', args=[999999]))
        self.assertEqual(respuesta.status_code, 404)
