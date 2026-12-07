import json
from datetime import date

from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import (
    AsignacionDirectiva,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    RegistroAuditoria,
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class RespaldoYAuditoriaTests(TestCase):
    """Respaldo documental (S7) y constancia de cambios sin exponer datos personales (S9)."""

    def setUp(self):
        delegacion = Delegacion.objects.create(nombre='Norte')
        categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.organizacion = OrganizacionComunitaria.objects.create(
            nombre='Junta Norte', delegacion=delegacion, categoria=categoria)
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
        self.persona = Persona(nombre='Ana Pérez', rut='12.345.678-5', telefono='+56911111111')
        self.persona.save(actor=self.admin)

    def asignacion(self, **extra):
        datos = {'persona': self.persona, 'organizacion': self.organizacion, 'cargo': 'presidente',
                 'tipo': AsignacionDirectiva.Tipo.TITULAR, 'fecha_inicio': date(2024, 1, 1)}
        datos.update(extra)
        return AsignacionDirectiva(**datos)

    def auditorias(self, modelo):
        return RegistroAuditoria.objects.filter(modelo=modelo).order_by('pk')

    def test_respaldo_guarda_fecha_y_referencia_documental(self):
        asignacion = self.asignacion(respaldo_fecha=date(2024, 1, 15),
                                     respaldo_referencia='Acta N° 12/2024')
        asignacion.save()
        asignacion.refresh_from_db()
        self.assertEqual((asignacion.respaldo_fecha, asignacion.respaldo_referencia),
                         (date(2024, 1, 15), 'Acta N° 12/2024'))
        self.assertEqual(self.asignacion().respaldo_referencia, '')

    def test_creacion_de_asignacion_deja_constancia(self):
        asignacion = self.asignacion()
        asignacion.save(actor=self.admin)
        registro = self.auditorias('asignaciondirectiva').get()
        self.assertEqual((registro.objeto_id, registro.accion, registro.actor),
                         (asignacion.pk, RegistroAuditoria.Accion.CREACION, self.admin))
        self.assertIn('cargo', registro.detalle['campos'])
        self.assertIn('fecha_inicio', registro.detalle['campos'])

    def test_cierre_registra_el_cambio_sin_sobrescribir_el_historial(self):
        asignacion = self.asignacion(fecha_termino_prevista=date(2025, 3, 31))
        asignacion.save(actor=self.admin)
        asignacion.cerrar(date(2025, 3, 31), actor=self.admin)
        cambios = self.auditorias('asignaciondirectiva').last()
        self.assertEqual(cambios.accion, RegistroAuditoria.Accion.MODIFICACION)
        self.assertEqual(cambios.detalle['campos'], ['fecha_termino_efectiva'])
        self.assertEqual(cambios.actor, self.admin)
        asignacion.refresh_from_db()
        self.assertEqual((asignacion.fecha_inicio, asignacion.fecha_termino_prevista),
                         (date(2024, 1, 1), date(2025, 3, 31)))

    def test_auditoria_no_guarda_valores_personales(self):
        self.persona.telefono = '229876543'
        self.persona.save(actor=self.admin)
        self.asignacion().save(actor=self.admin)
        guardado = json.dumps(list(RegistroAuditoria.objects.values('detalle')), ensure_ascii=False)
        for valor in ('12345678-5', '+56911111111', '229876543', 'Ana Pérez'):
            self.assertNotIn(valor, guardado)
        self.assertIn('telefono', self.auditorias('persona').last().detalle['campos'])

    def test_auditoria_sin_actor_deja_constancia(self):
        persona = Persona(nombre='Luis Soto', rut='11.111.111-1', telefono='221234567')
        persona.save()
        registro = self.auditorias('persona').last()
        self.assertEqual((registro.accion, registro.actor),
                         (RegistroAuditoria.Accion.CREACION, None))

    def test_eliminar_la_cuenta_conserva_la_constancia(self):
        self.admin.delete()
        registro = self.auditorias('persona').get()
        self.assertIsNone(registro.actor)
        self.assertEqual(registro.accion, RegistroAuditoria.Accion.CREACION)
