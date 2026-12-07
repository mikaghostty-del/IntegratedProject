"""Pantalla de alta, permisos y rechazos de la inscripción (S1-S3, S5, S10)."""

from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from beneficios.models import Festividad, Inscripcion, RangoEdad, TramoRSH
from organizacion.models import Persona

from .base import BaseBeneficios, HOY

URL_ALTA = reverse('beneficios:inscripcion_crear')


class AltaInscripcionTests(BaseBeneficios):
    def test_delegado_crea_la_inscripcion_y_el_menor_en_el_maestro(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(respuesta['Location'], URL_ALTA)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.delegacion, self.delegacion)
        self.assertEqual(inscripcion.festividad, self.festividad)
        self.assertEqual(inscripcion.creado_por, self.delegado)
        self.assertEqual(inscripcion.codigo, f'INS-2026-{inscripcion.pk:06d}')
        # S4: el correo registrado es el de la cuenta que inscribe, no el del POST.
        self.assertEqual(inscripcion.correo, self.delegado.email)
        self.assertIsNone(inscripcion.funcionario_asignado)
        persona = Persona.buscar_por_rut('12345678-5')
        self.assertIsNotNone(persona)
        self.assertEqual(persona.nombre, 'Menor Demo')
        self.assertEqual(Persona.objects.count(), 1)

    def test_reutiliza_el_menor_que_ya_esta_en_el_maestro(self):
        existente = self.crear_persona(rut='12345678-5', nombre='Menor Existente')
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(nombre='Otro nombre'))
        self.assertEqual(respuesta.status_code, 302)
        inscripcion = Inscripcion.objects.get()
        self.assertEqual(inscripcion.persona, existente)
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(Persona.objects.get(pk=existente.pk).nombre, 'Menor Existente')

    def test_administrador_y_coordinador_tambien_crean(self):
        for indice, (usuario, delegacion, rut) in enumerate((
                (self.administrador, self.delegacion, '11111111-1'),
                (self.coordinador, self.otra_delegacion, '22222222-2'))):
            with self.subTest(usuario=usuario):
                self.client.force_login(usuario)
                respuesta = self.client.post(URL_ALTA, self.datos_alta(
                    delegacion=delegacion.pk, rut=rut,
                    agrupacion=self.agrupacion.pk if indice == 0 else self.agrupacion_b.pk))
                self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.count(), 2)

    def test_funcionario_no_crea_ni_por_url_directa(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.get(URL_ALTA).status_code, 403)
        respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_delegado_no_crea_en_una_delegacion_ajena(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            delegacion=self.otra_delegacion.pk, agrupacion=self.agrupacion_b.pk))
        self.assertEqual(respuesta.status_code, 403)
        self.assertFalse(Inscripcion.objects.exists())

    def test_el_formulario_del_delegado_no_ofrece_elegir_delegacion(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(URL_ALTA)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'RUT del menor')
        self.assertNotIn('name="delegacion"', respuesta.content.decode())

    def test_duplicado_en_la_misma_festividad_desde_otra_delegacion(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta()).status_code, 302)
        self.client.force_login(self.delegado_b)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            delegacion=self.otra_delegacion.pk, agrupacion=self.agrupacion_b.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'RUT ya ingresado')
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(Inscripcion.objects.get().delegacion, self.delegacion)

    def test_mismo_rut_permitido_en_otra_festividad(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(URL_ALTA, self.datos_alta()).status_code, 302)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            festividad=self.otra_festividad.pk))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Inscripcion.objects.count(), 2)
        self.assertEqual(Persona.objects.count(), 1)


class RechazosDeAltaTests(BaseBeneficios):
    def test_ventana_cerrada_no_crea_ni_toca_el_maestro(self):
        self.client.force_login(self.delegado)
        with patch('django.utils.timezone.localdate',
                   return_value=self.festividad.cierre_inscripcion + timedelta(days=1)):
            respuesta = self.client.post(URL_ALTA, self.datos_alta())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'fuera de la ventana de la festividad')
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_festividad_inactiva_no_se_ofrece_ni_se_acepta(self):
        festividad = Festividad.objects.create(
            nombre='Aniversario inactivo', anio=2026, fecha_evento=HOY,
            apertura_inscripcion=HOY - timedelta(days=1),
            cierre_inscripcion=HOY + timedelta(days=1), activa=False)
        self.client.force_login(self.administrador)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(festividad=festividad.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('festividad', respuesta.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())

    def test_delegacion_inactiva_no_se_acepta(self):
        self.client.force_login(self.administrador)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            delegacion=self.delegacion_inactiva.pk,
            agrupacion=self.agrupacion_inactiva.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('delegacion', respuesta.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())

    def test_rut_con_puntos_se_guarda_normalizado(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(rut='12.345.678-5'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Persona.objects.get().rut, '12345678-5')

    def test_rut_invalido_no_crea_persona_ni_inscripcion(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(rut='12345678-9'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ingrese un RUT válido')
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())

    def test_telefono_invalido_no_crea_registro(self):
        self.client.force_login(self.delegado)
        for telefono in ('91234567', '812345678', '9123456789'):
            with self.subTest(telefono=telefono):
                respuesta = self.client.post(URL_ALTA, self.datos_alta(telefono=telefono))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'nueve dígitos')
                self.assertFalse(Inscripcion.objects.exists())

    def test_catalogo_inactivo_no_se_acepta(self):
        rango = RangoEdad.objects.create(nombre='Otro', valor=11, activo=False)
        tramo = TramoRSH.objects.create(nombre='80%', valor=80, activo=False)
        self.client.force_login(self.delegado)
        respuesta_rango = self.client.post(URL_ALTA, self.datos_alta(rango_edad=rango.pk))
        self.assertEqual(respuesta_rango.status_code, 200)
        self.assertIn('rango_edad', respuesta_rango.context['form'].errors)
        respuesta_tramo = self.client.post(URL_ALTA, self.datos_alta(tramo_rsh=tramo.pk))
        self.assertEqual(respuesta_tramo.status_code, 200)
        self.assertIn('tramo_rsh', respuesta_tramo.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())

    def test_agrupacion_de_otra_delegacion_no_crea_registro(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(
            agrupacion=self.agrupacion_b.pk))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'agrupación pertenece a otra delegación')
        self.assertFalse(Inscripcion.objects.exists())

    def test_agrupacion_inexistente_no_crea_registro(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(URL_ALTA, self.datos_alta(agrupacion=999999))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('agrupacion', respuesta.context['form'].errors)
        self.assertFalse(Inscripcion.objects.exists())
