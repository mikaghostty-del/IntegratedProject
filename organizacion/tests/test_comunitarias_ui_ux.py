"""Pruebas de regresión UI/UX del mantenedor de organizaciones comunitarias."""

from datetime import date
from html import escape

from django.contrib.staticfiles import finders
from django.test import TestCase, override_settings
from django.urls import reverse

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
class ComunitariasUIUXTests(TestCase):
    lista = '/organizacion/comunitarias/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Delegación Norte')
        self.sur = Delegacion.objects.create(nombre='Delegación Sur')
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Junta de Vecinos')[0]
        self.admin = Usuario.objects.create_user(
            email='admin-ui@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Admin', rol=Rol.ADMINISTRADOR,
        )
        self.coordinador = Usuario.objects.create_user(
            email='coord-ui@ejemplo.cl', password='Clave!Prueba873',
            first_name='Carlos', last_name='Coord', rol=Rol.COORDINADOR,
        )
        self.funcionario = Usuario.objects.create_user(
            email='func-ui@ejemplo.cl', password='Clave!Prueba873',
            first_name='Fran', last_name='Func', rol=Rol.FUNCIONARIO,
            delegacion=self.norte, cargo=self.cargo,
        )
        self.delegado = Usuario.objects.create_user(
            email='del-ui@ejemplo.cl', password='Clave!Prueba873',
            first_name='Diego', last_name='Del', rol=Rol.DELEGADO,
            delegacion=self.norte,
        )
        self.org = OrganizacionComunitaria.objects.create(
            nombre='Junta Vecinal Prueba',
            delegacion=self.norte,
            categoria=self.categoria,
        )
        self.persona = Persona(
            rut='12345678-5',
            nombre='María González',
            telefono='+56911111111',
            email='maria@ejemplo.cl',
        )
        self.persona.save(actor=self.admin)
        self.asignacion = AsignacionDirectiva(
            organizacion=self.org,
            persona=self.persona,
            cargo='presidente',
            tipo='titular',
            fecha_inicio=date(2024, 1, 1),
            respaldo_referencia='Acta 10/2024',
        )
        self.asignacion.save(actor=self.admin)

    def test_ficha_directiva_agrupa_datos_secundarios_sin_perder_informacion(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(f'{self.lista}{self.org.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'comunitarias-rut')
        self.assertContains(respuesta, '12.345.678-5')
        self.assertContains(respuesta, '<details class="comunitarias-detalle">')
        self.assertContains(respuesta, '+56911111111')
        self.assertContains(respuesta, 'maria@ejemplo.cl')
        self.assertContains(respuesta, 'Acta 10/2024')
        self.assertContains(respuesta, 'Editar contacto')
        self.assertContains(respuesta, 'Cerrar vigencia')

    def test_listado_colapsa_filtros_extra_y_muestra_estado_y_conteo(self):
        self.client.force_login(self.admin)
        respuesta = self.client.get(self.lista)
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, '<details')
        self.assertContains(respuesta, 'data-filtros-toggle')
        self.assertContains(respuesta, 'aria-expanded="false"')
        self.assertContains(respuesta, 'id="comunitarias-filtros-extra" class="comunitarias-filtros-extra comunitarias-form-grid" hidden')
        self.assertContains(respuesta, '1 resultado')
        self.assertNotContains(respuesta, 'Limpiar')

        filtrada = self.client.get(self.lista, {'estado': 'activo', 'delegacion': str(self.norte.pk)})
        self.assertContains(filtrada, 'aria-expanded="true"')
        self.assertContains(filtrada, '<span class="comunitarias-badge">2</span>')
        self.assertContains(filtrada, 'filtros activos')
        self.assertContains(filtrada, 'Limpiar')

    def test_alta_persona_oculta_por_defecto_y_abierta_con_errores(self):
        self.client.force_login(self.admin)
        ficha = self.client.get(f'{self.lista}{self.org.pk}/')
        self.assertContains(ficha, 'data-alta-toggle')
        self.assertContains(ficha, 'aria-expanded="false"')
        self.assertContains(ficha, 'id="panel-alta-persona" class="comunitarias-alta-panel" hidden')

        fallida = self.client.post(
            f'{self.lista}{self.org.pk}/directiva/nueva/',
            {'rut': '11111111-9', 'nombre': 'Persona Inválida', 'telefono': '+56900000000'},
        )
        self.assertEqual(fallida.status_code, 200)
        self.assertContains(fallida, 'aria-expanded="true"')
        self.assertNotContains(fallida, 'id="panel-alta-persona" class="comunitarias-alta-panel" hidden')
        self.assertContains(fallida, 'Persona Inválida')

    def test_conserva_contexto_filtrado_al_volver_y_rechaza_redireccion_abierta(self):
        self.client.force_login(self.admin)
        consulta = f'{self.lista}?q=Junta&estado=activo&page=1'
        listado = self.client.get(self.lista, {'q': 'Junta', 'estado': 'activo', 'page': '1'})
        self.assertContains(listado, f'data-next="{escape(consulta)}"')

        ficha = self.client.get(f'{self.lista}{self.org.pk}/', {'next': consulta})
        self.assertContains(ficha, f'href="{escape(consulta)}"')

        for maliciosa in (
            'https://evil.com/phishing',
            '//evil.com/phishing',
            '/cuentas/usuarios/',
            'javascript:alert(1)',
            '\\evil.com',
        ):
            with self.subTest(maliciosa=maliciosa):
                ficha_segura = self.client.get(f'{self.lista}{self.org.pk}/', {'next': maliciosa})
                self.assertContains(ficha_segura, f'<a class="btn lt" href="{self.lista}">Volver al catálogo</a>')
                self.assertNotContains(ficha_segura, f'href="{maliciosa}">Volver al catálogo')

    def test_navegacion_marca_seccion_actual_y_menu_movil_accesible(self):
        for usuario in (self.admin, self.coordinador, self.funcionario):
            with self.subTest(rol=usuario.rol):
                self.client.force_login(usuario)
                respuesta = self.client.get(self.lista)
                self.assertContains(respuesta, 'class="l on"')
                self.assertContains(respuesta, 'aria-current="page"')
                self.assertContains(respuesta, '<button type="button" class="nav-toggle"')
                self.assertContains(respuesta, 'aria-controls="nav-principal"')

        self.client.force_login(self.delegado)
        resp_del = self.client.get(self.lista)
        self.assertContains(
            resp_del,
            f'href="{reverse("organizacion:comunitaria_list")}" class="sidebar-item" title="Organizaciones comunitarias" aria-current="page"',
        )

    def test_css_y_js_incluyen_reglas_de_grilla_checkbox_y_escape(self):
        ruta_css = finders.find('organizacion/comunitarias.css')
        with open(ruta_css, encoding='utf-8') as fh:
            css = fh.read()
        self.assertIn('.comunitarias-form-grid', css)
        self.assertIn('flex-direction: row', css)
        self.assertIn('.comunitarias-rut', css)

        ruta_base_css = finders.find('agenda/base.css')
        with open(ruta_base_css, encoding='utf-8') as fh:
            base_css = fh.read()
        self.assertIn('min-height:44px', base_css)
        self.assertIn('.nav.nav-abierta', base_css)

        self.client.force_login(self.admin)
        html_base = self.client.get(self.lista).content.decode()
        self.assertIn('Escape', html_base)
        self.assertIn('aria-expanded', html_base)

    def test_busqueda_ignora_tildes_y_mayusculas_en_organizacion_y_persona(self):
        self.client.force_login(self.admin)
        org_con_tilde = OrganizacionComunitaria.objects.create(
            nombre='Agrupación Las Compañías',
            delegacion=self.norte,
            categoria=self.categoria,
        )
        for termino in ('companias', 'Compañias', 'COMPAÑÍAS', 'agrupacion'):
            with self.subTest(q=termino):
                resp = self.client.get(self.lista, {'q': termino})
                self.assertContains(resp, org_con_tilde.nombre)

        for termino in ('maria', 'Maria', 'MARÍA', 'gonzalez'):
            with self.subTest(persona=termino):
                resp = self.client.get(self.lista, {'persona': termino})
                self.assertContains(resp, self.org.nombre)
