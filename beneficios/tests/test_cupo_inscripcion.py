"""Cupo de inscripciones en los dos niveles del alta (S8, RN-11, REQ-23, CP-20).

El cupo global de la festividad, el ``CupoDelegacion`` de la delegación que
inscribe o ambos conviven; se rechaza el nivel que se agotó primero y el
mensaje dice cuál fue y con qué límite. La tarea no fija cupo: cada prueba
configura el que necesita sobre la festividad compartida.
"""

from django.core.exceptions import ValidationError
from django.db import OperationalError
from django.urls import reverse
from unittest.mock import patch

from beneficios.models import CupoDelegacion, Festividad, Inscripcion
from organizacion.models import Persona

from .base import BaseBeneficios

URL_ALTA = reverse('beneficios:inscripcion_crear')

GLOBAL_UNO = 'La festividad alcanzó su cupo de 1 inscripción.'
GLOBAL_DOS = 'La festividad alcanzó su cupo de 2 inscripciones.'
DELEGACION_UNO = 'La delegación alcanzó su cupo de 1 inscripción en esta festividad.'
DELEGACION_DOS = 'La delegación alcanzó su cupo de 2 inscripciones en esta festividad.'


class BaseCupoAlta(BaseBeneficios):
    """Configura el cupo de la festividad compartida y ofrece las dos vías de alta."""

    def fijar_cupo(self, cupo):
        Festividad.objects.filter(pk=self.festividad.pk).update(cupo=cupo)
        self.festividad.refresh_from_db()

    def fijar_cupo_delegacion(self, limite, delegacion=None):
        return CupoDelegacion.objects.create(
            festividad=self.festividad, delegacion=delegacion or self.delegacion,
            limite=limite)

    def inscribir(self, rut, delegacion=None):
        """Alta por el modelo: crea la persona del menor y su inscripción."""
        delegacion = delegacion or self.delegacion
        agrupacion = self.agrupacion if delegacion == self.delegacion else self.agrupacion_b
        return Inscripcion.objects.create(**self.datos_inscripcion(
            persona=self.crear_persona(rut=rut), delegacion=delegacion,
            agrupacion=agrupacion))

    def postular(self, rut, **cambios):
        self.client.force_login(self.delegado)
        return self.client.post(URL_ALTA, self.datos_alta(rut=rut, **cambios))


class CupoGlobalTests(BaseCupoAlta):
    """Reglas 1 y 4: el cupo global rechaza al alcanzarlo y sin cupo no hay límite."""

    def test_sin_cupo_configurado_no_hay_limite(self):
        for rut in ('11111111-1', '22222222-2', '33333333-3'):
            with self.subTest(rut=rut):
                self.inscribir(rut)
        self.assertEqual(Inscripcion.objects.count(), 3)

    def test_admite_la_inscripcion_exacta_del_limite_y_rechaza_la_siguiente(self):
        self.fijar_cupo(2)
        self.inscribir('11111111-1')
        segunda = self.inscribir('22222222-2')
        self.assertEqual(segunda.festividad, self.festividad)
        with self.assertRaisesMessage(ValidationError, GLOBAL_DOS):
            self.inscribir('33333333-3')
        self.assertEqual(Inscripcion.objects.count(), 2)

    def test_cupo_uno_rechaza_la_segunda_inscripcion(self):
        self.fijar_cupo(1)
        self.inscribir('11111111-1')
        with self.assertRaisesMessage(ValidationError, GLOBAL_UNO):
            self.inscribir('22222222-2')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_el_cupo_no_alcanzado_permite_una_inscripcion_mas(self):
        self.fijar_cupo(3)
        self.inscribir('11111111-1')
        self.inscribir('22222222-2')
        tercera = self.inscribir('33333333-3')
        self.assertEqual(tercera.festividad, self.festividad)
        self.assertEqual(Inscripcion.objects.filter(festividad=self.festividad).count(), 3)


class CupoDelegacionTests(BaseCupoAlta):
    """Regla 2: el límite de la delegación cuenta solo sus inscripciones."""

    def test_admite_la_inscripcion_exacta_del_limite_y_rechaza_la_siguiente(self):
        self.fijar_cupo_delegacion(2)
        self.inscribir('11111111-1')
        self.inscribir('22222222-2')
        with self.assertRaisesMessage(ValidationError, DELEGACION_DOS):
            self.inscribir('33333333-3')
        self.assertEqual(Inscripcion.objects.filter(delegacion=self.delegacion).count(), 2)

    def test_limite_uno_rechaza_la_segunda_inscripcion_de_la_delegacion(self):
        self.fijar_cupo_delegacion(1)
        self.inscribir('11111111-1')
        with self.assertRaisesMessage(ValidationError, DELEGACION_UNO):
            self.inscribir('22222222-2')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_el_cupo_de_una_delegacion_no_limita_a_otra(self):
        self.fijar_cupo_delegacion(1)
        self.inscribir('11111111-1')
        otra = self.inscribir('22222222-2', delegacion=self.otra_delegacion)
        self.assertEqual(otra.delegacion, self.otra_delegacion)
        with self.assertRaisesMessage(ValidationError, DELEGACION_UNO):
            self.inscribir('33333333-3')
        self.assertEqual(Inscripcion.objects.count(), 2)

    def test_sin_cupo_de_delegacion_esa_delegacion_no_tiene_limite(self):
        self.fijar_cupo_delegacion(1, delegacion=self.otra_delegacion)
        for rut in ('11111111-1', '22222222-2', '33333333-3'):
            with self.subTest(rut=rut):
                self.inscribir(rut)
        self.assertEqual(Inscripcion.objects.filter(delegacion=self.delegacion).count(), 3)


class DosNivelesTests(BaseCupoAlta):
    """Regla 3: con ambos niveles configurados se informa el que se agotó."""

    def test_informa_la_delegacion_aunque_la_festividad_tenga_lugar(self):
        self.fijar_cupo(5)
        self.fijar_cupo_delegacion(1)
        self.inscribir('11111111-1')
        with self.assertRaisesMessage(ValidationError, DELEGACION_UNO):
            self.inscribir('22222222-2')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_informa_la_festividad_aunque_la_delegacion_tenga_lugar(self):
        self.fijar_cupo(1)
        self.fijar_cupo_delegacion(5)
        self.inscribir('11111111-1')
        with self.assertRaisesMessage(ValidationError, GLOBAL_UNO):
            self.inscribir('22222222-2')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_con_ambos_agotados_informa_el_cupo_de_la_festividad(self):
        # Orden de comprobación documentado: global primero, delegación después.
        self.fijar_cupo(1)
        self.fijar_cupo_delegacion(1)
        self.inscribir('11111111-1')
        with self.assertRaisesMessage(ValidationError, GLOBAL_UNO):
            self.inscribir('22222222-2')
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_el_cupo_de_la_festividad_cuenta_todas_las_delegaciones(self):
        self.fijar_cupo(2)
        self.fijar_cupo_delegacion(5)
        self.inscribir('11111111-1')
        self.inscribir('22222222-2', delegacion=self.otra_delegacion)
        with self.assertRaisesMessage(ValidationError, GLOBAL_DOS):
            self.inscribir('33333333-3')


class RechazoPorCupoSinEfectosTests(BaseCupoAlta):
    """Regla 5: el rechazo no crea la inscripción ni la persona."""

    def test_el_rechazo_global_por_la_pantalla_no_crea_inscripcion_ni_persona(self):
        self.fijar_cupo(1)
        self.assertEqual(self.postular('11111111-1').status_code, 302)
        personas = Persona.objects.count()
        respuesta = self.postular('22222222-2')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, GLOBAL_UNO)
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertFalse(Persona.objects.filter(rut='22222222-2').exists())
        self.assertEqual(Persona.objects.count(), personas)

    def test_el_rechazo_de_delegacion_por_la_pantalla_no_crea_inscripcion_ni_persona(self):
        self.fijar_cupo_delegacion(1)
        self.assertEqual(self.postular('11111111-1').status_code, 302)
        personas = Persona.objects.count()
        respuesta = self.postular('22222222-2')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, DELEGACION_UNO)
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertFalse(Persona.objects.filter(rut='22222222-2').exists())
        self.assertEqual(Persona.objects.count(), personas)

    def test_el_rechazo_no_altera_la_inscripcion_que_ocupo_el_cupo(self):
        self.fijar_cupo(1)
        primera = self.inscribir('11111111-1')
        with self.assertRaises(ValidationError):
            self.inscribir('22222222-2')
        primera.refresh_from_db()
        self.assertEqual(primera.codigo, f'INS-2026-{primera.pk:06d}')
        self.assertEqual(Inscripcion.objects.get().pk, primera.pk)


class AltasSucesivasTests(BaseCupoAlta):
    """Dos altas seguidas no superan el cupo y la edición no lo consume."""

    def test_dos_altas_seguidas_no_superan_el_cupo_de_uno(self):
        self.fijar_cupo(1)
        self.assertEqual(self.postular('11111111-1').status_code, 302)
        respuesta = self.postular('22222222-2')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, GLOBAL_UNO)
        self.assertEqual(Inscripcion.objects.count(), 1)
        self.assertEqual(Inscripcion.objects.get().persona.rut, '11111111-1')

    def test_dos_altas_seguidas_respetan_el_cupo_de_la_delegacion(self):
        self.fijar_cupo_delegacion(1)
        self.assertEqual(self.postular('11111111-1').status_code, 302)
        respuesta = self.postular('22222222-2')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, DELEGACION_UNO)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_dos_altas_seguidas_caben_cuando_el_cupo_es_dos(self):
        self.fijar_cupo(2)
        self.assertEqual(self.postular('11111111-1').status_code, 302)
        self.assertEqual(self.postular('22222222-2').status_code, 302)
        respuesta = self.postular('33333333-3')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, GLOBAL_DOS)
        self.assertEqual(Inscripcion.objects.count(), 2)

    def test_editar_una_inscripcion_no_consume_cupo(self):
        self.fijar_cupo(1)
        inscripcion = self.inscribir('11111111-1')
        inscripcion.telefono = '999999999'
        inscripcion.save()
        self.assertEqual(Inscripcion.objects.get().telefono, '999999999')


class ConflictoDeCupoTests(BaseCupoAlta):
    """Un bloqueo de la base al contar se informa; no crea registros ni reintenta."""

    def test_un_bloqueo_de_base_no_crea_registro_y_se_informa(self):
        self.fijar_cupo(1)
        self.client.force_login(self.delegado)
        with patch('beneficios.cupos.bloquear_festividad',
                   side_effect=OperationalError('database is locked')):
            respuesta = self.client.post(URL_ALTA, self.datos_alta(rut='11111111-1'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'El cupo está siendo utilizado. Recargue antes de reintentar.')
        self.assertFalse(Inscripcion.objects.exists())
        self.assertFalse(Persona.objects.exists())
