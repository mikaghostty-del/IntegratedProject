"""Modelo y reglas de la inscripción (S1-S3, S5, S10, RN-01 a RN-08)."""

from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from beneficios.models import Festividad, Inscripcion, RangoEdad, TramoRSH
from organizacion.models import Persona

from .base import BaseBeneficios, HOY


class CodigoYPersonaTests(BaseBeneficios):
    def test_codigo_autogenerado_y_campos_de_trazabilidad(self):
        inscripcion = self.crear_inscripcion()
        self.assertEqual(inscripcion.codigo, f'INS-2026-{inscripcion.pk:06d}')
        self.assertIsNone(inscripcion.funcionario_asignado)
        self.assertIsNotNone(inscripcion.creado_en)
        self.assertEqual(inscripcion.creado_por, self.delegado)
        self.assertEqual(inscripcion.genero, Inscripcion.Genero.MASCULINO)
        self.assertIn('Menor Demo', str(inscripcion))

    def test_normaliza_telefono_folio_y_correo(self):
        inscripcion = self.crear_inscripcion(
            telefono=' 912345678 ', folio_rsh=' RSH-9 ', correo=' Persona@Example.COM ')
        self.assertEqual(inscripcion.telefono, '912345678')
        self.assertEqual(inscripcion.folio_rsh, 'RSH-9')
        self.assertEqual(inscripcion.correo, 'persona@example.com')

    def test_la_inscripcion_no_guarda_un_rut_propio(self):
        campos = {campo.name for campo in Inscripcion._meta.get_fields()}
        self.assertNotIn('rut', campos)
        self.assertIn('persona', campos)

    def test_reutiliza_la_persona_del_maestro_por_rut(self):
        persona = self.crear_persona(rut='11111111-1', nombre='Menor Existente')
        antes = Persona.objects.count()
        inscripcion = self.crear_inscripcion(persona=persona)
        self.assertEqual(inscripcion.persona, persona)
        self.assertEqual(Persona.objects.count(), antes)


class UnicidadPorFestividadTests(BaseBeneficios):
    def test_rechaza_el_mismo_rut_en_la_misma_festividad_desde_otra_delegacion(self):
        persona = self.crear_persona()
        self.crear_inscripcion(persona=persona)
        with self.assertRaisesMessage(ValidationError, 'RUT ya ingresado'):
            self.crear_inscripcion(
                persona=persona, delegacion=self.otra_delegacion,
                agrupacion=self.agrupacion_b)
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_la_base_rechaza_el_duplicado_aunque_no_pase_por_clean(self):
        persona = self.crear_persona()
        self.crear_inscripcion(persona=persona)
        repetida = Inscripcion(
            **self.datos_inscripcion(persona=persona, delegacion=self.otra_delegacion,
                                     agrupacion=self.agrupacion_b))
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Inscripcion.objects.bulk_create([repetida])
        self.assertEqual(Inscripcion.objects.count(), 1)

    def test_permite_el_mismo_rut_en_otra_festividad(self):
        persona = self.crear_persona()
        self.crear_inscripcion(persona=persona)
        segunda = self.crear_inscripcion(persona=persona, festividad=self.otra_festividad)
        self.assertEqual(Inscripcion.objects.count(), 2)
        self.assertEqual(segunda.persona, persona)


class VentanaYDelegacionTests(BaseBeneficios):
    def test_acepta_los_limites_de_la_ventana(self):
        for fecha in (self.festividad.apertura_inscripcion,
                      self.festividad.cierre_inscripcion):
            with self.subTest(fecha=fecha):
                with patch('django.utils.timezone.localdate', return_value=fecha):
                    inscripcion = self.crear_inscripcion(
                        persona=self.crear_persona(rut='9876543-3'))
                self.assertEqual(inscripcion.festividad, self.festividad)
                Inscripcion.objects.all().delete()
                Persona.objects.all().delete()

    def test_rechaza_antes_y_despues_de_la_ventana_sin_crear_registro(self):
        fuera = ((HOY - timedelta(days=20), '11111111-1'),
                 (self.festividad.cierre_inscripcion + timedelta(days=1), '22222222-2'))
        for fecha, rut in fuera:
            with self.subTest(fecha=fecha):
                with patch('django.utils.timezone.localdate', return_value=fecha):
                    with self.assertRaisesMessage(
                            ValidationError, 'fuera de la ventana de la festividad'):
                        self.crear_inscripcion(persona=self.crear_persona(rut=rut))
                self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_festividad_inactiva(self):
        festividad = Festividad.objects.create(
            nombre='Aniversario inactivo', anio=2026,
            fecha_evento=HOY, apertura_inscripcion=HOY - timedelta(days=1),
            cierre_inscripcion=HOY + timedelta(days=1), activa=False)
        with self.assertRaisesMessage(ValidationError, 'La festividad no está activa'):
            self.crear_inscripcion(festividad=festividad)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_delegacion_inactiva(self):
        with self.assertRaisesMessage(ValidationError, 'delegación inactiva'):
            self.crear_inscripcion(
                delegacion=self.delegacion_inactiva,
                agrupacion=self.agrupacion_inactiva)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_agrupacion_de_otra_delegacion(self):
        with self.assertRaisesMessage(ValidationError, 'agrupación pertenece a otra delegación'):
            self.crear_inscripcion(agrupacion=self.agrupacion_b)
        self.assertEqual(Inscripcion.objects.count(), 0)


class CatalogosYContactoTests(BaseBeneficios):
    def test_rechaza_rango_de_edad_inactivo(self):
        inactivo = RangoEdad.objects.create(nombre='Otro', valor=11, activo=False)
        with self.assertRaisesMessage(ValidationError, 'rango de edad no está activo'):
            self.crear_inscripcion(rango_edad=inactivo)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_tramo_rsh_inactivo(self):
        inactivo = TramoRSH.objects.create(nombre='80%', valor=80, activo=False)
        with self.assertRaisesMessage(ValidationError, 'tramo RSH no está activo'):
            self.crear_inscripcion(tramo_rsh=inactivo)
        self.assertEqual(Inscripcion.objects.count(), 0)

    def test_rechaza_telefonos_que_no_son_nueve_digitos_empezando_en_9(self):
        for telefono in ('91234567', '9123456789', '812345678', 'abcdefghi', '', None):
            with self.subTest(telefono=telefono):
                with self.assertRaises(ValidationError):
                    self.crear_inscripcion(telefono=telefono)
                self.assertEqual(Inscripcion.objects.count(), 0)

    def test_acepta_los_limites_del_telefono(self):
        for rut, telefono in (('11111111-1', '900000000'), ('22222222-2', '999999999')):
            with self.subTest(telefono=telefono):
                inscripcion = self.crear_inscripcion(
                    persona=self.crear_persona(rut=rut), telefono=telefono)
                self.assertEqual(inscripcion.telefono, telefono)

    def test_rechaza_correo_invalido(self):
        with self.assertRaises(ValidationError):
            self.crear_inscripcion(correo='no-es-correo')
        self.assertEqual(Inscripcion.objects.count(), 0)


class CodigoInmutableTests(BaseBeneficios):
    def test_el_codigo_no_se_puede_reescribir(self):
        inscripcion = self.crear_inscripcion()
        original = inscripcion.codigo
        inscripcion.codigo = 'INS-2026-999999'
        with self.assertRaisesMessage(ValidationError, 'no se puede modificar'):
            inscripcion.save()
        self.assertEqual(Inscripcion.objects.get(pk=inscripcion.pk).codigo, original)
