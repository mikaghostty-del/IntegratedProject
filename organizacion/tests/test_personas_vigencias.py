from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from organizacion.models import (
    AsignacionDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    PersonaDirectiva,
    RegistroAuditoria,
)


class AsignacionVigenciaTests(TestCase):
    """Asignaciones con fechas de inicio y término, historial y contacto sin cargo (S2-S5, L4)."""

    def setUp(self):
        delegacion = Delegacion.objects.create(nombre='Norte')
        categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.organizacion = OrganizacionComunitaria.objects.create(
            nombre='Junta Norte', delegacion=delegacion, categoria=categoria)
        self.otra = OrganizacionComunitaria.objects.create(
            nombre='Club Sur', delegacion=delegacion, categoria=categoria)
        self.ana = Persona(nombre='Ana Pérez', rut='12.345.678-5', telefono='+56911111111')
        self.ana.save()
        self.luis = Persona(nombre='Luis Soto', rut='11.111.111-1', telefono='221234567')
        self.luis.save()

    def asignacion(self, **extra):
        datos = {'persona': self.ana, 'organizacion': self.organizacion, 'cargo': 'presidente',
                 'tipo': AsignacionDirectiva.Tipo.TITULAR, 'fecha_inicio': date(2024, 1, 1)}
        datos.update(extra)
        return AsignacionDirectiva(**datos)

    def test_tipo_obligatorio_con_cargo_y_fecha_de_inicio_opcional(self):
        """Una fecha desconocida puede quedar sin completar (S5)."""
        auditorias = RegistroAuditoria.objects.count()
        with self.assertRaises(ValidationError) as error:
            self.asignacion(tipo='').save()
        errores = error.exception.message_dict
        self.assertEqual(errores['tipo'], ['Seleccione si la persona es titular o suplente.'])
        self.assertNotIn('fecha_inicio', errores)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), auditorias)
        sin_fechas = self.asignacion(fecha_inicio=None)
        sin_fechas.save()
        self.assertIsNone(sin_fechas.fecha_inicio)
        self.assertIsNone(sin_fechas.fecha_termino_prevista)

    def test_cargo_y_tipo_se_informan_juntos(self):
        with self.assertRaises(ValidationError) as error:
            self.asignacion(cargo='', tipo=AsignacionDirectiva.Tipo.SUPLENTE).save()
        self.assertEqual(error.exception.message_dict['cargo'],
                         ['Seleccione el cargo de la persona.'])
        with self.assertRaises(ValidationError) as error:
            self.asignacion(tipo='').save()
        self.assertEqual(error.exception.message_dict['tipo'],
                         ['Seleccione si la persona es titular o suplente.'])
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)

    def test_impide_dos_titulares_en_periodo_superpuesto(self):
        self.asignacion(fecha_termino_prevista=date(2026, 1, 1)).save()
        with self.assertRaises(ValidationError) as error:
            self.asignacion(persona=self.luis, fecha_inicio=date(2025, 6, 1),
                            fecha_termino_prevista=date(2027, 1, 1)).save()
        self.assertEqual(error.exception.message_dict['cargo'],
                         ['Ya existe un titular para ese cargo en un período superpuesto.'])
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)
        self.assertEqual(AsignacionDirectiva.objects.get().persona, self.ana)

    def test_permite_suplentes_identificados_en_periodo_superpuesto(self):
        self.asignacion(fecha_termino_prevista=date(2026, 1, 1)).save()
        self.asignacion(persona=self.luis, tipo=AsignacionDirectiva.Tipo.SUPLENTE,
                        fecha_inicio=date(2025, 1, 1), fecha_termino_prevista=date(2026, 1, 1)).save()
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)
        self.assertEqual(AsignacionDirectiva.objects.get(tipo='suplente').persona, self.luis)

    def test_permite_otro_cargo_y_periodos_contiguos(self):
        self.asignacion(fecha_termino_prevista=date(2024, 12, 31)).save()
        self.asignacion(persona=self.luis, cargo='tesorero',
                        fecha_termino_prevista=date(2024, 12, 31)).save()
        self.asignacion(persona=self.luis, fecha_inicio=date(2025, 1, 1)).save()
        self.assertEqual(AsignacionDirectiva.objects.count(), 3)

    def test_periodo_sin_termino_sigue_bloqueando_superposiciones(self):
        self.asignacion().save()
        with self.assertRaises(ValidationError) as error:
            self.asignacion(persona=self.luis, fecha_inicio=date(2030, 1, 1)).save()
        self.assertIn('cargo', error.exception.message_dict)
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)

    def test_reemplazo_conserva_la_asignacion_anterior(self):
        anterior = self.asignacion(fecha_termino_prevista=date(2025, 3, 31))
        anterior.save()
        anterior.cerrar(date(2025, 3, 31))
        self.asignacion(persona=self.luis, fecha_inicio=date(2025, 4, 1)).save()
        anterior.refresh_from_db()
        self.assertEqual((anterior.persona, anterior.fecha_inicio, anterior.fecha_termino_prevista,
                          anterior.fecha_termino_efectiva),
                         (self.ana, date(2024, 1, 1), date(2025, 3, 31), date(2025, 3, 31)))
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)

    def test_reeleccion_se_agrega_sin_sobrescribir(self):
        primera = self.asignacion(fecha_termino_prevista=date(2025, 12, 31))
        primera.save()
        self.asignacion(fecha_inicio=date(2026, 1, 1), fecha_termino_prevista=date(2029, 12, 31)).save()
        primera.refresh_from_db()
        self.assertEqual((primera.fecha_inicio, primera.fecha_termino_prevista),
                         (date(2024, 1, 1), date(2025, 12, 31)))
        self.assertEqual(self.ana.asignaciones.count(), 2)

    def test_terminos_desconocidos_quedan_sin_completar(self):
        asignacion = self.asignacion()
        asignacion.save()
        self.assertIsNone(asignacion.fecha_termino_prevista)
        self.assertIsNone(asignacion.fecha_termino_efectiva)
        asignacion.fecha_termino_prevista = date(2026, 6, 30)
        asignacion.save()
        asignacion.refresh_from_db()
        self.assertEqual(asignacion.fecha_termino_prevista, date(2026, 6, 30))
        self.assertIsNone(asignacion.fecha_termino_efectiva)

    def test_termino_anterior_al_inicio_es_invalido(self):
        with self.assertRaises(ValidationError) as error:
            self.asignacion(fecha_termino_prevista=date(2023, 12, 31)).save()
        self.assertEqual(error.exception.message_dict['fecha_termino_prevista'],
                         ['La fecha de término prevista no puede ser anterior a la fecha de inicio.'])
        with self.assertRaises(ValidationError) as error:
            self.asignacion(fecha_termino_efectiva=date(2023, 12, 31)).save()
        self.assertEqual(error.exception.message_dict['fecha_termino_efectiva'],
                         ['La fecha de término efectiva no puede ser anterior a la fecha de inicio.'])
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)

    def test_contacto_sin_cargo_para_quien_no_integra_la_directiva(self):
        contacto = self.asignacion(cargo='', tipo='', fecha_inicio=None)
        contacto.save()
        self.assertTrue(contacto.es_contacto)
        self.assertEqual(self.organizacion.asignaciones.get(), contacto)
        self.assertEqual(PersonaDirectiva.objects.count(), 0)
        self.assertEqual(self.organizacion.directiva.count(), 0)

    def test_asignacion_cerrada_no_admite_reescritura(self):
        """Un reemplazo se registra como asignación nueva; la cerrada queda intacta (S3)."""
        asignacion = self.asignacion(fecha_termino_prevista=date(2025, 3, 31))
        asignacion.save()
        asignacion.cerrar(date(2025, 3, 31))
        asignacion.fecha_termino_prevista = date(2030, 1, 1)
        with self.assertRaises(ValidationError) as error:
            asignacion.save()
        self.assertEqual(error.exception.messages,
                         ['La asignación está cerrada: registre una nueva asignación para un reemplazo.'])
        asignacion.refresh_from_db()
        self.assertEqual(asignacion.fecha_termino_prevista, date(2025, 3, 31))
