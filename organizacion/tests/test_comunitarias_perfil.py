from unittest.mock import patch

from django.test import Client, TestCase, override_settings

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, CategoriaOrganizacion, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PerfilComunitarioTests(TestCase):
    lista = '/organizacion/comunitarias/'
    crear = '/organizacion/comunitarias/nueva/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.cultural = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.deportiva = CategoriaOrganizacion.objects.get_or_create(nombre='Deportiva')[0]
        cargo = Cargo.objects.create(nombre='Gestor')
        def usuario(email, rol, delegacion=None):
            return Usuario.objects.create_user(
                email=email + '@ejemplo.cl', password='Clave!Prueba873',
                first_name='Ana', last_name='Prueba', rol=rol, delegacion=delegacion,
                cargo=cargo if rol == Rol.FUNCIONARIO else None,
            )
        self.admin = usuario('admin', Rol.ADMINISTRADOR)
        self.coordinador = usuario('coord', Rol.COORDINADOR)
        self.funcionario = usuario('func', Rol.FUNCIONARIO, self.norte)

    def foto(self):
        cliente = self.client_class()
        cliente.force_login(self.admin)
        respuesta = cliente.get(self.lista)
        self.assertEqual(respuesta.status_code, 200)
        filas = [(o.pk, o.nombre, o.delegacion_id, o.activa, o.categoria_id, o.domicilio_legal,
                  o.socios_activos, o.fecha_constitucion, o.numero_registro_pj,
                  o.fecha_inscripcion, o.registro_directorio)
                 for o in respuesta.context['organizaciones']]
        return len(filas), filas

    def test_opcionales_validacion_y_limpieza(self):
        self.client.force_login(self.admin)
        base = {'nombre': 'Club', 'delegacion': self.norte.pk, 'categoria': self.cultural.pk}
        self.assertEqual(self.client.post(self.crear, base).status_code, 302)
        formulario = self.client.get(self.lista + '1/editar/')
        self.assertContains(formulario, 'Cultural')
        datos = dict(base, categoria=self.deportiva.pk, domicilio_legal='Calle 1', socios_activos='0',
                     fecha_constitucion='2030-05-01', numero_registro_pj='001A',
                     fecha_inscripcion='2000-01-01', registro_directorio='002B')
        self.assertEqual(self.client.post(self.lista + '1/editar/', datos).status_code, 302)
        ficha = self.client.get(self.lista + '1/')
        for texto in ('Deportiva', 'Calle 1', '001A', '002B'):
            self.assertContains(ficha, texto)
        antes = self.foto()
        for campo, valor in (('socios_activos', '-1'), ('fecha_constitucion', '2020-02-30'),
                             ('fecha_inscripcion', 'fecha'), ('categoria', '999999')):
            invalido = dict(datos, **{campo: valor})
            respuesta = self.client.post(self.lista + '1/editar/', invalido)
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context['form'].errors)
            self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.post(self.lista + '1/editar/', base).status_code, 302)
        formulario = self.client.get(self.lista + '1/editar/')
        for texto in ('Calle 1', '001A', '002B', '2030-05-01'):
            self.assertNotContains(formulario, texto)
        self.assertEqual(self.foto()[1][0][4:], (self.cultural.pk, '', None, None, '', None, ''))

    def test_perfil_se_guarda_y_muestra(self):
        self.client.force_login(self.admin)
        datos = {'nombre': 'Club', 'delegacion': self.norte.pk, 'categoria': self.cultural.pk,
                 'domicilio_legal': 'Calle Uno 123', 'socios_activos': '42',
                 'fecha_constitucion': '2020-02-03', 'numero_registro_pj': '00AB12',
                 'fecha_inscripcion': '2021-04-05', 'registro_directorio': '00CD34'}
        self.assertEqual(self.client.post(self.crear, datos).status_code, 302)
        ficha = self.client.get(self.lista + '1/')
        for valor in ('Calle Uno 123', '42', '00AB12', '00CD34'):
            self.assertContains(ficha, valor)
        formulario = self.client.get(self.lista + '1/editar/')
        self.assertContains(formulario, 'value="2020-02-03"')
        self.assertContains(formulario, 'value="2021-04-05"')

    def test_nombre_duplicado_muestra_un_solo_mensaje(self):
        self.client.force_login(self.admin)
        datos = {'nombre': 'Club', 'delegacion': self.norte.pk, 'categoria': self.cultural.pk}
        self.assertEqual(self.client.post(self.crear, datos).status_code, 302)
        respuesta = self.client.post(self.crear, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(list(respuesta.context['form'].errors['nombre']),
                         ['Ya existe una organización con ese nombre.'])

    def test_socios_detalle_se_guarda_junto_al_numero(self):
        from organizacion.models import OrganizacionComunitaria
        self.client.force_login(self.admin)
        datos = {'nombre': 'Club', 'delegacion': self.norte.pk, 'categoria': self.cultural.pk,
                 'socios_activos': '6', 'socios_detalle': '6 CLUBES'}
        self.assertEqual(self.client.post(self.crear, datos).status_code, 302)
        organizacion = OrganizacionComunitaria.objects.get(nombre='Club')
        self.assertEqual((organizacion.socios_activos, organizacion.socios_detalle), (6, '6 CLUBES'))
        self.assertEqual(self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Otro', 'delegacion': self.norte.pk,
                                                       'socios_activos': '15'}).status_code, 302)
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Otro').socios_detalle, '')

    def test_coordinador_administra_catalogo(self):
        self.client.force_login(self.coordinador)
        self.assertEqual(self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Club Sur', 'delegacion': self.sur.pk}).status_code, 302)
        self.assertContains(self.client.get(self.lista), 'Club Sur')
        self.assertEqual(self.client.post(self.lista + '1/desactivar/').status_code, 302)

    def test_alcance_controles_y_mutaciones_del_funcionario(self):
        self.client.force_login(self.admin)
        self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Propia', 'delegacion': self.norte.pk,
                                      'domicilio_legal': 'Norte 1'})
        self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Ajena', 'delegacion': self.sur.pk,
                                      'registro_directorio': '003Z'})
        self.client.force_login(self.funcionario)
        lista = self.client.get(self.lista)
        self.assertContains(lista, self.lista + '1/editar/')
        self.assertNotContains(lista, self.lista + '2/editar/')
        self.assertNotContains(lista, self.lista + '2/desactivar/')
        antes = self.foto()
        for ruta, datos in ((self.crear, {'nombre': 'Forjada', 'delegacion': self.sur.pk}),
                            (self.lista + '1/editar/', {'nombre': 'Propia', 'delegacion': self.sur.pk}),
                            (self.lista + '2/editar/', {'nombre': 'Cambio', 'domicilio_legal': 'Ataque'}),
                            (self.lista + '2/desactivar/', {})):
            self.assertEqual(self.client.post(ruta, datos).status_code, 403)
            self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.get(self.lista + '1/desactivar/').status_code, 405)
        self.assertEqual(self.foto(), antes)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.funcionario)
        self.assertEqual(csrf.post(self.lista + '1/desactivar/').status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.post(self.lista + '1/editar/', {'nombre': 'Propia', 'socios_activos': '7'}).status_code, 302)
        self.assertContains(self.client.get(self.lista), '7')
        self.assertEqual(self.client.post(self.lista + '1/desactivar/').status_code, 302)
        self.assertEqual(self.client.post(self.lista + '1/activar/').status_code, 302)

    def test_propietario_y_estado_revalidados_en_transaccion(self):
        from organizacion.comunitarias import actor_vigente
        from organizacion.models import OrganizacionComunitaria
        self.client.force_login(self.admin)
        self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Propia', 'delegacion': self.norte.pk,
                                      'numero_registro_pj': '001A'})
        antes = self.foto()
        for cambio in ('propietario', 'cuenta', 'delegacion'):
            self.client.force_login(self.funcionario)
            def vigente(actor, **kwargs):
                if kwargs.get('bloqueo'):
                    if cambio == 'propietario':
                        OrganizacionComunitaria.objects.filter(pk=1).update(delegacion=self.sur)
                    elif cambio == 'cuenta':
                        Usuario._base_manager.filter(pk=actor.pk).update(is_active=False)
                    else:
                        Delegacion.objects.filter(pk=self.norte.pk).update(activa=False)
                return actor_vigente(actor, **kwargs)
            with patch('organizacion.vistas_comunitarias.actor_vigente', side_effect=vigente):
                self.assertEqual(self.client.post(self.lista + '1/editar/', {'nombre': 'Ataque'}).status_code, 403)
            self.assertEqual(self.foto(), antes)

    def test_duplicado_y_validacion_no_cambian_ficha_ni_cantidad(self):
        self.client.force_login(self.admin)
        datos = {'nombre': 'Club', 'delegacion': self.norte.pk, 'categoria': self.cultural.pk,
                 'socios_activos': '2', 'numero_registro_pj': '001A'}
        self.assertEqual(self.client.post(self.crear, datos).status_code, 302)
        antes = self.foto()
        for cambios in ({'nombre': ' CLUB ', 'delegacion': self.sur.pk},
                        {'nombre': 'Otro', 'socios_activos': '-1'},
                        {'nombre': 'Otro', 'categoria': '999999'},
                        {'nombre': 'Otro', 'fecha_inscripcion': '2024-02-30'}):
            respuesta = self.client.post(self.crear, dict(datos, **cambios))
            self.assertEqual(respuesta.status_code, 200)
            self.assertTrue(respuesta.context['form'].errors)
            self.assertEqual(self.foto(), antes)

    def test_funcionario_administra_propia_y_rechaza_ajena(self):
        self.client.force_login(self.admin)
        self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Ajena', 'delegacion': self.sur.pk})
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.crear, {'categoria': self.cultural.pk, 'nombre': 'Propia'}).status_code, 302)
        self.assertEqual(self.client.post(self.lista + '1/editar/', {'nombre': 'Ataque'}).status_code, 403)
        self.assertEqual(self.client.post(self.lista + '1/desactivar/').status_code, 403)
        self.assertEqual(self.client.post(self.lista + '2/desactivar/').status_code, 302)
        respuesta = self.client.get(self.lista)
        self.assertContains(respuesta, 'Ajena')
        self.assertNotContains(respuesta, 'Ataque')
