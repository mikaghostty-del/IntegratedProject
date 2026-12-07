"""Directiva comunitaria a través de la interfaz pública (T2).

La escritura directa sobre ``PersonaDirectiva`` se reemplazó por ``Persona`` +
``AsignacionDirectiva``: los permisos, la ficha, los diálogos de confirmación y
el comportamiento móvil se conservan; «Quitar» pasa a «Cerrar vigencia» porque
el historial no se borra (S3, S9).
"""

from datetime import date

from django.core.exceptions import ValidationError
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
)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class DirectivaComunitariaTests(TestCase):
    lista = '/organizacion/comunitarias/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cargo_municipal = Cargo.objects.create(nombre='Gestor')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.admin = Usuario.objects.create_user(
            email='admin@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
        self.funcionario = Usuario.objects.create_user(
            email='func@ejemplo.cl', password='Clave!Prueba873',
            first_name='Rosa', last_name='Prueba', rol=Rol.FUNCIONARIO,
            delegacion=self.norte, cargo=self.cargo_municipal)
        self.propia = OrganizacionComunitaria.objects.create(
            nombre='Propia', delegacion=self.norte, categoria=self.categoria)
        self.ajena = OrganizacionComunitaria.objects.create(
            nombre='Ajena', delegacion=self.sur, categoria=self.categoria)
        self._personas = 0

    def rut(self, cuerpo):
        """RUT con dígito verificador correcto para los datos de prueba."""
        suma = sum(int(digito) * (2 + posicion % 6)
                   for posicion, digito in enumerate(reversed(str(cuerpo))))
        resto = 11 - suma % 11
        return f'{cuerpo}-{"0" if resto == 11 else "K" if resto == 10 else resto}'

    def nueva_persona(self, **extra):
        self._personas += 1
        datos = {'nombre': 'Ana Pérez', 'rut': self.rut(12000000 + self._personas),
                 'telefono': '+56911111111'}
        datos.update(extra)
        persona = Persona(**datos)
        persona.save()
        return persona

    def alta(self, organizacion, **extra):
        datos = {'rut': '12.345.678-5', 'nombre': 'Ana Pérez', 'telefono': '+56911111111',
                 'email': '', 'cargo': 'presidente', 'tipo': 'titular',
                 'fecha_inicio': '2024-01-01', 'fecha_termino_prevista': '',
                 'respaldo_fecha': '', 'respaldo_referencia': ''}
        datos.update(extra)
        return self.client.post(f'{self.lista}{organizacion.pk}/directiva/nueva/', datos)

    def asignacion(self, organizacion, persona=None, **extra):
        datos = {'persona': persona or self.nueva_persona(), 'organizacion': organizacion,
                 'cargo': 'presidente', 'tipo': AsignacionDirectiva.Tipo.TITULAR,
                 'fecha_inicio': date(2024, 1, 1)}
        datos.update(extra)
        asignacion = AsignacionDirectiva(**datos)
        asignacion.save()
        return asignacion

    def test_un_solo_titular_por_cargo_y_periodo(self):
        self.asignacion(self.propia)
        with self.assertRaises(ValidationError) as error:
            self.asignacion(self.propia)
        self.assertIn('cargo', error.exception.message_dict)
        self.asignacion(self.ajena)
        self.assertEqual(AsignacionDirectiva.objects.count(), 2)

    def test_exige_al_menos_un_contacto_en_el_alta(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, telefono='', email='')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Indique al menos un contacto: teléfono o email.')
        self.assertEqual(Persona.objects.count(), 0)

    def test_ficha_lista_la_directiva(self):
        self.asignacion(self.propia, persona=self.nueva_persona())
        self.asignacion(self.propia, cargo='tesorero',
                        persona=self.nueva_persona(nombre='Luis Soto',
                                                   email='luis@ejemplo.cl'))
        self.client.force_login(self.admin)
        respuesta = self.client.get(f'{self.lista}{self.propia.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        for texto in ('Presidente', 'Ana Pérez', '+56911111111', 'Tesorero', 'Luis Soto',
                      'luis@ejemplo.cl'):
            self.assertContains(respuesta, texto)

    def test_administrador_agrega_desde_la_ficha(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, cargo='secretario', nombre='Marta Rojas',
                              telefono='221234567')
        self.assertEqual(respuesta.status_code, 302)
        asignacion = AsignacionDirectiva.objects.get(organizacion=self.propia)
        self.assertEqual((asignacion.cargo, asignacion.persona.nombre,
                          asignacion.persona.telefono),
                         ('secretario', 'Marta Rojas', '221234567'))
        self.assertContains(self.client.get(f'{self.lista}{self.propia.pk}/'), 'Marta Rojas')

    def test_cargo_invalido_no_crea(self):
        self.client.force_login(self.admin)
        respuesta = self.alta(self.propia, cargo='inventado')
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form_directiva'].errors)
        self.assertEqual(AsignacionDirectiva.objects.count(), 0)

    def test_funcionario_solo_administra_su_delegacion(self):
        self.client.force_login(self.funcionario)
        self.assertEqual(self.alta(self.propia, cargo='secretario', nombre='Marta',
                                   telefono='1').status_code, 302)
        self.assertEqual(self.alta(self.ajena, cargo='secretario', nombre='Intrusa',
                                   telefono='1').status_code, 403)
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)

    def test_editar_asignacion_no_cambia_el_contacto_compartido(self):
        asignacion = self.asignacion(self.propia)
        self.client.force_login(self.admin)
        editar = f'{self.lista}{self.propia.pk}/directiva/{asignacion.pk}/editar/'
        self.assertEqual(self.client.post(editar, {
            'cargo': 'secretario', 'tipo': 'titular', 'fecha_inicio': '2024-01-01',
            'fecha_termino_prevista': '2027-12-31', 'respaldo_fecha': '',
            'respaldo_referencia': '', 'nombre': 'Nombre Adulterado',
            'telefono': '229999999'}).status_code, 302)
        asignacion.refresh_from_db()
        asignacion.persona.refresh_from_db()
        self.assertEqual((asignacion.cargo, asignacion.fecha_termino_prevista),
                         ('secretario', date(2027, 12, 31)))
        self.assertEqual((asignacion.persona.nombre, asignacion.persona.telefono),
                         ('Ana Pérez', '+56911111111'))

    def test_cerrar_vigencia_conserva_el_registro(self):
        asignacion = self.asignacion(self.propia)
        self.client.force_login(self.admin)
        cerrar = f'{self.lista}{self.propia.pk}/directiva/{asignacion.pk}/cerrar/'
        self.assertEqual(self.client.get(cerrar).status_code, 405)
        self.assertEqual(self.client.post(cerrar).status_code, 302)
        asignacion.refresh_from_db()
        self.assertEqual(asignacion.fecha_termino_efectiva, date.today())
        self.assertEqual(AsignacionDirectiva.objects.count(), 1)
        self.assertEqual(Persona.objects.count(), 1)

    def test_cada_boton_de_cerrar_apunta_a_su_dialogo(self):
        self.asignacion(self.propia, cargo='presidente')
        self.asignacion(self.propia, cargo='tesorero', persona=self.nueva_persona(
            nombre='Luis Soto', telefono='221234567'))
        self.client.force_login(self.admin)
        html = self.client.get(f'{self.lista}{self.propia.pk}/').content.decode()
        for asignacion in AsignacionDirectiva.objects.filter(organizacion=self.propia):
            self.assertIn(f'popovertarget="conf-directiva-{asignacion.pk}"', html)
            self.assertIn(f'<dialog id="conf-directiva-{asignacion.pk}"', html)

    def test_funcionario_no_edita_ni_cierra_directiva_ajena(self):
        asignacion = self.asignacion(self.ajena)
        self.client.force_login(self.funcionario)
        editar = f'{self.lista}{self.ajena.pk}/directiva/{asignacion.pk}/editar/'
        self.assertEqual(self.client.get(editar).status_code, 403)
        self.assertEqual(self.client.post(editar, {
            'cargo': 'presidente', 'tipo': 'titular', 'fecha_inicio': '2024-01-01',
            'fecha_termino_prevista': '', 'respaldo_fecha': '',
            'respaldo_referencia': ''}).status_code, 403)
        self.assertEqual(self.client.post(
            f'{self.lista}{self.ajena.pk}/directiva/{asignacion.pk}/cerrar/').status_code, 403)
        asignacion.refresh_from_db()
        self.assertEqual((asignacion.persona.nombre, asignacion.fecha_termino_efectiva),
                         ('Ana Pérez', None))

    def test_la_directiva_se_renderiza_dentro_del_contenido(self):
        self.client.force_login(self.admin)
        html = self.client.get(f'{self.lista}{self.propia.pk}/').content.decode()
        inicio = html.index('<main')
        fin = html.index('</main>')
        self.assertTrue(inicio < html.index('Directiva') < fin,
                        'la tarjeta de la directiva debe quedar dentro de <main>')
        self.assertIn('class="comunitarias-tabla"', html,
                      'la tabla de la directiva debe reusar el apilado móvil del catálogo')

    def test_el_menu_movil_usa_boton_accesible(self):
        self.client.force_login(self.admin)
        html = self.client.get(f'{self.lista}{self.propia.pk}/').content.decode()
        self.assertIn('<button type="button" class="nav-toggle"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn('data-nav-toggle', html)
