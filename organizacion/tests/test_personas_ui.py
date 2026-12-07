"""Interfaz pública de personas, asignaciones, vigencias y auditoría (S1-S9, T2).

Cubre el reemplazo de la escritura directa sobre ``PersonaDirectiva`` por
``Persona`` + ``AsignacionDirectiva``: alta, reutilización por RUT, contacto
compartido, permisos, referencias adulteradas, vigencias, historial, auditoría,
búsquedas y filtros del catálogo.
"""

from datetime import date, timedelta
from unittest.mock import patch

from django.test import TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import (
    AsignacionDirectiva,
    Cargo,
    CategoriaOrganizacion,
    Delegacion,
    OrganizacionComunitaria,
    Persona,
    PersonaDirectiva,
    RegistroAuditoria,
)

CLAVE = 'Clave!Prueba873'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BasePersonasUI(TestCase):
    lista = '/organizacion/comunitarias/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo_municipal = Cargo.objects.create(nombre='Gestor')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.admin = self.usuario('admin', Rol.ADMINISTRADOR)
        self.coordinador = self.usuario('coord', Rol.COORDINADOR)
        self.delegado = self.usuario('delegado', Rol.DELEGADO, self.norte)
        self.otro_delegado = self.usuario('otro', Rol.DELEGADO, self.sur)
        self.funcionario = self.usuario('func', Rol.FUNCIONARIO, self.norte)
        self.propia = self.organizacion('Propia Norte', self.norte)
        self.hermana = self.organizacion('Hermana Norte', self.norte)
        self.ajena = self.organizacion('Ajena Sur', self.sur)

    def rut(self, cuerpo):
        """RUT con dígito verificador correcto para los datos de prueba."""
        suma = sum(int(digito) * (2 + posicion % 6)
                   for posicion, digito in enumerate(reversed(str(cuerpo))))
        resto = 11 - suma % 11
        return f'{cuerpo}-{"0" if resto == 11 else "K" if resto == 10 else resto}'

    def usuario(self, nombre, rol, delegacion=None):
        return Usuario.objects.create_user(
            email=f'{nombre}@ejemplo.cl', password=CLAVE, first_name=nombre.title(),
            last_name='Prueba', rol=rol, delegacion=delegacion,
            cargo=self.cargo_municipal if rol == Rol.FUNCIONARIO else None)

    def organizacion(self, nombre, delegacion):
        return OrganizacionComunitaria.objects.create(
            nombre=nombre, delegacion=delegacion, categoria=self.categoria)

    def ficha(self, organizacion):
        return f'{self.lista}{organizacion.pk}/'

    def url_alta(self, organizacion):
        return f'{self.ficha(organizacion)}directiva/nueva/'

    def url_editar(self, organizacion, asignacion):
        return f'{self.ficha(organizacion)}directiva/{asignacion.pk}/editar/'

    def url_cerrar(self, organizacion, asignacion):
        return f'{self.ficha(organizacion)}directiva/{asignacion.pk}/cerrar/'

    def url_persona(self, organizacion, persona):
        return f'{self.ficha(organizacion)}directiva/persona/{persona.pk}/editar/'

    def datos_alta(self, **extra):
        datos = {'rut': '12.345.678-5', 'nombre': 'Ana Pérez', 'telefono': '+56911111111',
                 'email': '', 'cargo': 'presidente', 'tipo': 'titular',
                 'fecha_inicio': '2024-01-01', 'fecha_termino_prevista': '',
                 'respaldo_fecha': '', 'respaldo_referencia': ''}
        datos.update(extra)
        return datos

    def alta(self, organizacion, **extra):
        return self.client.post(self.url_alta(organizacion), self.datos_alta(**extra))

    def crear_persona(self, **extra):
        datos = {'nombre': 'Ana Pérez', 'rut': '12.345.678-5', 'telefono': '+56911111111'}
        datos.update(extra)
        persona = Persona(**datos)
        persona.save()
        return persona

    def crear_asignacion(self, organizacion, persona=None, **extra):
        datos = {'persona': persona or self.crear_persona(), 'organizacion': organizacion,
                 'cargo': 'presidente', 'tipo': AsignacionDirectiva.Tipo.TITULAR,
                 'fecha_inicio': date(2024, 1, 1)}
        datos.update(extra)
        asignacion = AsignacionDirectiva(**datos)
        asignacion.save()
        return asignacion


class AltaDirectivaTests(BasePersonasUI):
    """Alta desde la ficha: RUT obligatorio, persona nueva y avisos (S1, S2, S4, S7, L6)."""

    def test_alta_crea_persona_y_asignacion_sin_tocar_la_tabla_anterior(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia, respaldo_fecha='2024-01-15',
                                   respaldo_referencia='Acta N° 12/2024').status_code, 302)
        persona = Persona.objects.get()
        self.assertEqual((persona.nombre, persona.rut, persona.telefono),
                         ('Ana Pérez', '12345678-5', '+56911111111'))
        asignacion = AsignacionDirectiva.objects.get()
        self.assertEqual((asignacion.organizacion, asignacion.cargo, asignacion.tipo,
                          asignacion.fecha_inicio, asignacion.fecha_termino_prevista,
                          asignacion.respaldo_fecha, asignacion.respaldo_referencia),
                         (self.propia, 'presidente', 'titular', date(2024, 1, 1), None,
                          date(2024, 1, 15), 'Acta N° 12/2024'))
        self.assertEqual(PersonaDirectiva.objects.count(), 0)
        self.assertContains(self.client.get(self.ficha(self.propia)), 'Ana Pérez')

    def test_rut_obligatorio_en_alta_nueva(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, rut='')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'El RUT es obligatorio.')
        self.assertEqual(Persona.objects.count(), 0)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), 0)

    def test_rut_invalido_no_crea_nada(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, rut='12.345.678-9')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ingrese un RUT válido.')
        self.assertEqual(Persona.objects.count(), 0)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)

    def test_reutiliza_la_persona_por_rut_normalizado_y_avisa_contacto_compartido(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia).status_code, 302)
        respuesta = self.alta(self.hermana, rut='123456785', nombre='Ana Pérez')
        self.assertRedirects(respuesta, self.ficha(self.hermana))
        self.assertEqual(Persona.objects.count(), 1)
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)
        self.assertContains(self.client.get(self.ficha(self.hermana)), 'contacto es compartido')
        ficha = self.client.get(self.ficha(self.hermana))
        self.assertContains(ficha, '12.345.678-5')

    def test_la_persona_reutilizada_conserva_sus_datos_y_el_aviso_los_muestra(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia).status_code, 302)
        respuesta = self.client.post(self.url_alta(self.hermana), self.datos_alta(
            rut='12.345.678-5', nombre='Ana P. Soto', telefono='229999999'), follow=True)
        persona = Persona.objects.get()
        self.assertEqual((persona.nombre, persona.telefono), ('Ana Pérez', '+56911111111'))
        self.assertContains(respuesta, 'Se reutilizó la persona con RUT 12345678-5 (Ana Pérez)')
        self.assertContains(respuesta, 'contacto es compartido')

    def test_personas_con_el_mismo_nombre_y_distinto_rut_no_se_fusionan(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia).status_code, 302)
        self.assertEqual(self.alta(self.hermana, rut='11.111.111-1').status_code, 302)
        self.assertEqual(Persona.objects.filter(nombre='Ana Pérez').count(), 2)
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)

    def test_persona_preservada_sin_rut_puede_completarlo(self):
        persona = self.crear_persona(nombre='Ana Histórica', rut='', telefono='221234567',
                                     preservada=True)
        self.crear_asignacion(self.propia, persona=persona, fecha_inicio=None, preservada=True)
        self.client.force_login(self.admin)
        respuesta = self.client.post(self.url_persona(self.propia, persona),
                                     {'rut': '12.345.678-5', 'nombre': 'Ana Histórica',
                                      'telefono': '221234567', 'email': ''})
        self.assertEqual(respuesta.status_code, 302)
        persona.refresh_from_db()
        self.assertEqual(persona.rut, '12345678-5')
        self.assertEqual(RegistroAuditoria.objects.filter(
            modelo='persona', accion=RegistroAuditoria.Accion.MODIFICACION).count(), 1)

    def test_persona_preservada_sin_rut_puede_guardar_su_contacto_sin_completarlo(self):
        persona = self.crear_persona(nombre='Luis Histórico', rut='', telefono='221234567',
                                     preservada=True)
        self.crear_asignacion(self.propia, persona=persona, fecha_inicio=None, preservada=True)
        self.client.force_login(self.admin)
        respuesta = self.client.post(self.url_persona(self.propia, persona),
                                     {'rut': '', 'nombre': 'Luis Histórico',
                                      'telefono': '229876543', 'email': ''})
        self.assertEqual(respuesta.status_code, 302)
        persona.refresh_from_db()
        self.assertEqual((persona.rut, persona.telefono), (None, '229876543'))

    def test_exige_un_contacto_al_crear_una_persona_nueva(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, telefono='', email='')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Indique al menos un contacto: teléfono o email.')
        self.assertEqual(Persona.objects.count(), 0)

    def test_contacto_sin_cargo_ni_fechas(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, cargo='', tipo='', fecha_inicio='',
                              fecha_termino_prevista='', es_contacto='on')
        self.assertEqual(respuesta.status_code, 302)
        asignacion = AsignacionDirectiva.objects.get()
        self.assertTrue(asignacion.es_contacto)
        self.assertIsNone(asignacion.fecha_inicio)
        ficha = self.client.get(self.ficha(self.propia))
        self.assertContains(ficha, 'Contactos sin cargo')
        self.assertContains(ficha, 'Contacto')

    def test_contacto_con_tipo_explicito_muestra_el_error_sin_guardar(self):
        """Un tipo informado junto a es_contacto se rechaza en vez de descartarse (S4).

        Antes solo se validaba el cargo: con ``tipo`` explícito y cargo vacío el
        formulario borraba el tipo en silencio y guardaba el contacto. El aviso y
        los contadores deben quedar igual que en el rechazo por cargo.
        """
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, cargo='', tipo='titular', es_contacto='on')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(
            respuesta,
            'Un contacto sin cargo no puede tener cargo ni tipo: deje el cargo vacío.')
        self.assertEqual(Persona.objects.count(), 0)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)
        self.assertEqual(RegistroAuditoria.objects.count(), 0)

    def test_fechas_desconocidas_quedan_sin_completar(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, fecha_inicio='', fecha_termino_prevista='')
        self.assertEqual(respuesta.status_code, 302)
        asignacion = AsignacionDirectiva.objects.get()
        self.assertIsNone(asignacion.fecha_inicio)
        self.assertIsNone(asignacion.fecha_termino_prevista)
        self.assertContains(self.client.get(self.ficha(self.propia)), 'Sin fechas suficientes')

    def test_un_solo_titular_por_periodo_superpuesto(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia, fecha_termino_prevista='2026-01-01').status_code, 302)
        respuesta = self.alta(self.propia, rut='11.111.111-1', nombre='Luis Soto',
                              telefono='221234567', fecha_inicio='2025-06-01',
                              fecha_termino_prevista='2027-01-01')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe un titular para ese cargo en un período superpuesto.')
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)

    def test_permite_suplentes_en_periodo_superpuesto(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia, fecha_termino_prevista='2026-01-01').status_code, 302)
        self.assertEqual(self.alta(self.propia, rut='11.111.111-1', nombre='Luis Soto',
                                   telefono='221234567', tipo='suplente',
                                   fecha_inicio='2025-01-01',
                                   fecha_termino_prevista='2026-01-01').status_code, 302)
        self.assertEqual(AsignacionDirectiva.objects.filter(tipo='suplente').count(), 1)

    def test_cargo_fuera_del_catalogo_no_crea(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, cargo='inventado')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)
        self.assertEqual(Persona.objects.count(), 0)


class CierreEHistorialTests(BasePersonasUI):
    """Cierre con término efectivo, historial y ausencia de borrado (S3, S5, S9)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.assertEqual(self.alta(self.propia, fecha_termino_prevista='2025-03-31').status_code, 302)
        self.asignacion = AsignacionDirectiva.objects.get()

    def test_cerrar_conserva_la_asignacion_en_el_historial(self):
        respuesta = self.client.post(self.url_cerrar(self.propia, self.asignacion),
                                     {'fecha_efectiva': '2025-03-31'})
        self.assertRedirects(respuesta, self.ficha(self.propia))
        self.asignacion.refresh_from_db()
        self.assertEqual(self.asignacion.fecha_termino_efectiva, date(2025, 3, 31))
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)
        ficha = self.client.get(self.ficha(self.propia))
        self.assertContains(ficha, 'Historial de asignaciones')
        self.assertContains(ficha, 'Ana Pérez')
        self.assertContains(ficha, 'Vencido')
        self.assertEqual(RegistroAuditoria.objects.filter(
            modelo='asignaciondirectiva',
            accion=RegistroAuditoria.Accion.MODIFICACION).count(), 1)

    def test_cerrar_sin_fecha_usa_la_fecha_de_hoy(self):
        self.client.post(self.url_cerrar(self.propia, self.asignacion))
        self.asignacion.refresh_from_db()
        self.assertEqual(self.asignacion.fecha_termino_efectiva, date.today())

    def test_no_se_cierra_dos_veces(self):
        self.client.post(self.url_cerrar(self.propia, self.asignacion),
                         {'fecha_efectiva': '2025-03-31'})
        respuesta = self.client.post(self.url_cerrar(self.propia, self.asignacion),
                                     {'fecha_efectiva': '2025-04-30'}, follow=True)
        self.assertContains(respuesta, 'ya está cerrada')
        self.asignacion.refresh_from_db()
        self.assertEqual(self.asignacion.fecha_termino_efectiva, date(2025, 3, 31))

    def test_la_asignacion_cerrada_no_se_sobrescribe_como_reemplazo(self):
        self.client.post(self.url_cerrar(self.propia, self.asignacion),
                         {'fecha_efectiva': '2025-03-31'})
        respuesta = self.client.post(self.url_editar(self.propia, self.asignacion), {
            'cargo': 'presidente', 'tipo': 'titular', 'fecha_inicio': '2024-01-01',
            'fecha_termino_prevista': '2030-12-31', 'respaldo_fecha': '',
            'respaldo_referencia': ''}, follow=True)
        self.assertContains(respuesta, 'La asignación está cerrada')
        self.asignacion.refresh_from_db()
        self.assertEqual(self.asignacion.fecha_termino_prevista, date(2025, 3, 31))
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)

    def test_cerrar_no_acepta_get_ni_elimina(self):
        self.assertEqual(self.client.get(self.url_cerrar(self.propia, self.asignacion)).status_code, 405)
        self.assertEqual(self.client.post(
            f'{self.ficha(self.propia)}directiva/{self.asignacion.pk}/quitar/').status_code, 404)
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)

    def test_editar_una_asignacion_abierta_actualiza_el_termino_previsto(self):
        respuesta = self.client.post(self.url_editar(self.propia, self.asignacion), {
            'cargo': 'secretario', 'tipo': 'titular', 'fecha_inicio': '2024-01-01',
            'fecha_termino_prevista': '2027-12-31', 'respaldo_fecha': '2024-01-15',
            'respaldo_referencia': 'Acta N° 13/2024'})
        self.assertRedirects(respuesta, self.ficha(self.propia))
        self.asignacion.refresh_from_db()
        self.assertEqual((self.asignacion.cargo, self.asignacion.fecha_termino_prevista,
                          self.asignacion.respaldo_referencia),
                         ('secretario', date(2027, 12, 31), 'Acta N° 13/2024'))


class PermisosYReferenciasTests(BasePersonasUI):
    """Visibilidad para todos los roles, escritura por delegación y referencias (S9)."""

    def setUp(self):
        super().setUp()
        self.persona = self.crear_persona()
        self.en_propia = self.crear_asignacion(self.propia, persona=self.persona)
        self.en_ajena = self.crear_asignacion(self.ajena, persona=self.persona)

    def test_los_cuatro_roles_consultan_la_ficha(self):
        for actor in (self.admin, self.coordinador, self.delegado, self.funcionario):
            with self.subTest(rol=actor.rol):
                self.client.force_login(actor)
                respuesta = self.client.get(self.ficha(self.ajena))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'Ana Pérez')

    def test_funcionario_administra_solo_su_delegacion(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.alta(self.ajena, rut='11.111.111-1', nombre='Luis Soto',
                                   telefono='221234567').status_code, 403)
        self.assertEqual(self.alta(self.hermana, rut='11.111.111-1', nombre='Luis Soto',
                                   telefono='221234567').status_code, 302)
        self.assertEqual(self.client.get(self.url_editar(self.ajena, self.en_ajena)).status_code, 403)
        self.assertEqual(self.client.post(self.url_cerrar(self.ajena, self.en_ajena)).status_code, 403)
        self.assertEqual(self.client.get(self.url_persona(self.ajena, self.persona)).status_code, 403)
        self.assertEqual(AsignacionDirectiva.objects.filter(organizacion=self.ajena).count(), 1)

    def test_delegado_administra_su_delegacion_y_coordinador_todo(self):
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_cerrar(self.propia, self.en_propia)).status_code, 302)
        self.client.force_login(self.coordinador)
        self.assertEqual(self.client.post(self.url_cerrar(self.ajena, self.en_ajena)).status_code, 302)

    def test_la_auditoria_conserva_el_responsable(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.alta(self.hermana, rut='11.111.111-1', nombre='Luis Soto',
                                   telefono='221234567').status_code, 302)
        registro = RegistroAuditoria.objects.filter(
            modelo='asignaciondirectiva', accion=RegistroAuditoria.Accion.CREACION).order_by('pk').last()
        self.assertEqual(registro.actor, self.funcionario)
        ficha = self.client.get(self.ficha(self.hermana))
        self.assertContains(ficha, 'Auditoría')
        self.assertContains(ficha, 'Creación')
        self.assertContains(ficha, 'func@ejemplo.cl')

    def test_contacto_compartido_se_actualiza_desde_cualquier_organizacion_vinculada(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(self.url_persona(self.propia, self.persona),
                                     {'rut': '12.345.678-5', 'nombre': 'Ana Pérez',
                                      'telefono': '229876543', 'email': 'ana@ejemplo.cl'})
        self.assertEqual(respuesta.status_code, 302)
        self.persona.refresh_from_db()
        self.assertEqual(self.persona.telefono, '229876543')
        self.assertContains(self.client.get(self.ficha(self.propia)), '229876543')
        self.client.force_login(self.otro_delegado)
        self.assertEqual(self.client.post(self.url_persona(self.ajena, self.persona),
                                          {'rut': '12.345.678-5', 'nombre': 'Ana Pérez',
                                           'telefono': '221111111', 'email': ''}).status_code, 302)
        self.assertContains(self.client.get(self.ficha(self.ajena)), '221111111')
        self.assertContains(self.client.get(self.ficha(self.propia)), '221111111')

    def test_avisa_que_el_contacto_es_compartido_al_editarlo(self):
        self.client.force_login(self.delegado)
        ficha = self.client.get(self.ficha(self.propia))
        self.assertContains(ficha, 'contacto es compartido')

    def test_rechaza_referencias_adulteradas_de_asignaciones(self):
        otra = self.crear_asignacion(self.hermana, persona=self.persona, cargo='tesorero')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url_editar(self.propia, otra)).status_code, 404)
        self.assertEqual(self.client.post(self.url_cerrar(self.propia, otra)).status_code, 404)

    def test_rechaza_referencias_adulteradas_de_personas(self):
        suelta = self.crear_persona(nombre='Persona Suelta', rut='11.111.111-1')
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url_persona(self.propia, suelta)).status_code, 404)
        self.assertEqual(self.client.post(self.url_persona(self.propia, suelta),
                                          {'rut': '11.111.111-1', 'nombre': 'Cambiada',
                                           'telefono': '1', 'email': ''}).status_code, 404)
        suelta.refresh_from_db()
        self.assertEqual(suelta.nombre, 'Persona Suelta')

    def test_el_formulario_no_permite_mover_la_asignacion_de_organizacion(self):
        self.client.force_login(self.admin)
        self.client.post(self.url_editar(self.propia, self.en_propia), {
            'cargo': 'presidente', 'tipo': 'titular', 'fecha_inicio': '2024-01-01',
            'fecha_termino_prevista': '', 'respaldo_fecha': '', 'respaldo_referencia': '',
            'organizacion': self.ajena.pk, 'persona': self.persona.pk})
        self.en_propia.refresh_from_db()
        self.assertEqual(self.en_propia.organizacion, self.propia)

    def test_el_registro_y_la_auditoria_son_atomicos(self):
        self.client.force_login(self.admin)
        with patch('organizacion.models.registrar_auditoria', side_effect=RuntimeError('sin auditoría')):
            with self.assertRaises(RuntimeError):
                self.alta(self.hermana, rut='22.222.222-2', nombre='Rosa Nueva',
                          telefono='229999999')
        self.assertFalse(Persona.objects.filter(rut='22222222-2').exists())
        self.assertFalse(AsignacionDirectiva.objects.filter(organizacion=self.hermana,
                                                            persona__rut='22222222-2').exists())


class EstadoVigenciaTests(BasePersonasUI):
    """Estado de vigencia claro y sin vencimiento legal automático (S5, S6, L5)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.hoy = date.today()

    def ficha_con(self, organizacion, **extra):
        persona = self.crear_persona(rut=extra.pop('rut', '12.345.678-5'))
        self.crear_asignacion(organizacion, persona=persona, **extra)
        return self.client.get(self.ficha(organizacion))

    def test_vigente_proximo_vencido_futuro_y_sin_fechas(self):
        casos = [
            ('Vigente', {'fecha_inicio': self.hoy - timedelta(days=365),
                         'fecha_termino_prevista': self.hoy + timedelta(days=31)}),
            ('Próximo a vencer', {'fecha_inicio': self.hoy - timedelta(days=365),
                                  'fecha_termino_prevista': self.hoy + timedelta(days=30)}),
            ('Vencido', {'fecha_inicio': self.hoy - timedelta(days=365),
                         'fecha_termino_prevista': self.hoy - timedelta(days=1)}),
            ('Futuro', {'fecha_inicio': self.hoy + timedelta(days=10)}),
            ('Sin fechas suficientes', {'fecha_inicio': None}),
        ]
        for indice, (etiqueta, fechas) in enumerate(casos):
            with self.subTest(estado=etiqueta):
                organizacion = self.organizacion(f'Estado {indice}', self.norte)
                respuesta = self.ficha_con(organizacion, rut=self.rut(11111110 + indice),
                                           **fechas)
                self.assertContains(respuesta, etiqueta)

    def test_alerta_desde_treinta_dias_antes_del_termino_previsto(self):
        self.crear_asignacion(self.propia, persona=self.crear_persona(),
                              fecha_inicio=self.hoy - timedelta(days=100),
                              fecha_termino_prevista=self.hoy + timedelta(days=10))
        ficha = self.client.get(self.ficha(self.propia))
        self.assertContains(ficha, 'Próximo a vencer')
        self.assertEqual(
            len(self.client.get(self.lista, {'proximo': '1'}).context['organizaciones']), 1)

    def test_una_vigencia_sin_termino_previsto_no_vence_sola(self):
        respuesta = self.ficha_con(self.propia, fecha_inicio=date(2010, 1, 1))
        self.assertContains(respuesta, 'Vigente')
        self.assertNotContains(respuesta, 'Vencido')


class BusquedaYFiltrosTests(BasePersonasUI):
    """Búsqueda por persona o RUT, cargo y vencimiento próximo sin duplicados (S8)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        hoy = date.today()
        self.ana = self.crear_persona()
        self.crear_asignacion(self.propia, persona=self.ana, cargo='presidente',
                              fecha_inicio=hoy - timedelta(days=100),
                              fecha_termino_prevista=hoy + timedelta(days=10))
        self.crear_asignacion(self.propia, persona=self.ana, cargo='secretario',
                              tipo=AsignacionDirectiva.Tipo.SUPLENTE,
                              fecha_inicio=hoy - timedelta(days=100))
        self.luis = self.crear_persona(nombre='Luis Soto', rut='11.111.111-1',
                                       telefono='221234567')
        self.crear_asignacion(self.propia, persona=self.luis, cargo='tesorero',
                              fecha_inicio=hoy - timedelta(days=100),
                              fecha_termino_prevista=hoy + timedelta(days=400))
        self.crear_asignacion(self.hermana, persona=self.luis, cargo='presidente',
                              fecha_inicio=hoy - timedelta(days=100),
                              fecha_termino_prevista=hoy - timedelta(days=1))

    def nombres(self, **filtros):
        respuesta = self.client.get(self.lista, filtros)
        self.assertEqual(respuesta.status_code, 200)
        return [organizacion.nombre for organizacion in respuesta.context['organizaciones']]

    def test_busca_por_persona_sin_duplicar_organizaciones(self):
        self.assertEqual(self.nombres(persona='Luis'), ['Hermana Norte', 'Propia Norte'])
        self.assertEqual(self.nombres(persona='Ana'), ['Propia Norte'])
        # Ana tiene dos asignaciones en la misma organización y la fila aparece una sola vez.
        self.assertContains(self.client.get(self.lista, {'persona': 'Ana'}), 'Ver ficha', count=1)

    def test_busca_por_rut_normalizado(self):
        self.assertEqual(self.nombres(persona='11.111.111-1'), ['Hermana Norte', 'Propia Norte'])
        self.assertEqual(self.nombres(persona='111111111'), ['Hermana Norte', 'Propia Norte'])
        self.assertEqual(self.nombres(persona='12345678-5'), ['Propia Norte'])
        respuesta = self.client.get(self.lista, {'persona': 'Luis'})
        self.assertContains(respuesta, f'href="{self.lista}{self.propia.pk}/"', count=1)
        self.assertContains(respuesta, 'Ver ficha', count=2)

    def test_filtra_por_cargo_con_vigencia_abierta(self):
        self.assertEqual(self.nombres(cargo='presidente'), ['Propia Norte'])
        self.assertEqual(self.nombres(cargo='tesorero'), ['Propia Norte'])
        self.assertEqual(self.nombres(cargo='vicepresidente'), [])

    def test_filtra_por_vencimiento_proximo(self):
        self.assertEqual(self.nombres(proximo='1'), ['Propia Norte'])
        respuesta = self.client.get(self.lista, {'proximo': '1'})
        self.assertContains(respuesta, 'por vencer')

    def test_filtros_combinados_y_limpiar(self):
        self.assertEqual(self.nombres(persona='Luis', cargo='tesorero', proximo=''),
                         ['Propia Norte'])
        self.assertEqual(self.nombres(persona='Ana', cargo='vicepresidente'), [])
        respuesta = self.client.get(self.lista, {'persona': 'Luis'})
        self.assertContains(respuesta, 'Limpiar')
