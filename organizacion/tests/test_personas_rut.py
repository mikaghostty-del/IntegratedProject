from datetime import date

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase, override_settings

from organizacion.models import (
    AsignacionDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    RegistroAuditoria,
)
from organizacion.validadores import normalizar_rut


class RutPersonaTests(SimpleTestCase):
    def test_rut_opcional_y_valido(self):
        self.assertEqual(normalizar_rut(''), '')
        self.assertEqual(normalizar_rut('12.345.678-5'), '12345678-5')

    def test_rut_invalido(self):
        with self.assertRaises(ValidationError):
            normalizar_rut('12.345.678-9')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PersonaModeloTests(TestCase):
    """RUT obligatorio en altas nuevas (S1) y reutilización por RUT (L6, L9)."""

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.org_norte = OrganizacionComunitaria.objects.create(
            nombre='Junta Norte', delegacion=self.norte, categoria=self.categoria)
        self.org_sur = OrganizacionComunitaria.objects.create(
            nombre='Club Sur', delegacion=self.norte, categoria=self.categoria)

    def persona(self, **extra):
        datos = {'nombre': 'Ana Pérez', 'rut': '12.345.678-5', 'telefono': '+56911111111'}
        datos.update(extra)
        return Persona(**datos)

    def test_rut_obligatorio_en_alta_nueva(self):
        with self.assertRaises(ValidationError) as error:
            self.persona(rut='').save()
        self.assertEqual(error.exception.message_dict['rut'], ['El RUT es obligatorio.'])
        self.assertEqual(Persona.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), 0)

    def test_rut_se_guarda_normalizado_y_se_reutiliza(self):
        persona = self.persona()
        persona.save()
        persona.refresh_from_db()
        self.assertEqual(persona.rut, '12345678-5')
        self.assertEqual(Persona.buscar_por_rut('12.345.678-5'), persona)
        self.assertEqual(Persona.buscar_por_rut(' 12345678-5 '), persona)
        self.assertIsNone(Persona.buscar_por_rut(''))

    def test_rut_invalido_no_crea_persona(self):
        with self.assertRaises(ValidationError) as error:
            self.persona(rut='12.345.678-9').save()
        self.assertEqual(error.exception.message_dict['rut'], ['Ingrese un RUT válido.'])
        self.assertEqual(Persona.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), 0)

    def test_rut_duplicado_no_crea_otra_persona(self):
        self.persona().save()
        with self.assertRaises(ValidationError) as error:
            self.persona(nombre='Otra Persona', rut='123456785').save()
        self.assertEqual(error.exception.message_dict['rut'], ['Ya existe una persona con ese RUT.'])
        self.assertEqual(Persona.objects.count(), 1)

    def test_personas_con_el_mismo_nombre_no_se_fusionan(self):
        primera = self.persona()
        primera.save()
        segunda = self.persona(rut='11.111.111-1')
        segunda.save()
        self.assertEqual(Persona.objects.filter(nombre='Ana Pérez').count(), 2)
        self.assertEqual(Persona.buscar_por_rut('12.345.678-5'), primera)
        self.assertEqual(Persona.buscar_por_rut('11.111.111-1'), segunda)

    def test_persona_reutilizada_comparte_contacto_entre_organizaciones(self):
        persona = self.persona()
        persona.save()
        for organizacion in (self.org_norte, self.org_sur):
            AsignacionDirectiva(persona=persona, organizacion=organizacion, cargo='presidente',
                                tipo=AsignacionDirectiva.Tipo.TITULAR,
                                fecha_inicio=date(2024, 1, 1)).save()
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(persona.asignaciones.count(), 2)
        persona.telefono = '229876543'
        persona.save()
        for asignacion in persona.asignaciones.all():
            self.assertEqual(asignacion.persona.telefono, '229876543')

    def test_persona_preservada_sin_rut_admite_rut_posterior(self):
        historica = Persona(nombre='Ana Histórica', telefono='221234567', preservada=True)
        historica.save()
        historica.refresh_from_db()
        self.assertIsNone(historica.rut)
        historica.rut = '12.345.678-5'
        historica.save(update_fields=['rut'])
        historica.refresh_from_db()
        self.assertEqual(historica.rut, '12345678-5')
        historica.rut = ''
        with self.assertRaises(ValidationError) as error:
            historica.save(update_fields=['rut'])
        self.assertEqual(error.exception.message_dict['rut'],
                         ['El RUT ya registrado no puede quedar vacío.'])
        historica.refresh_from_db()
        self.assertEqual(historica.rut, '12345678-5')
