from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import CategoriaOrganizacion, Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ComunitariasTests(TestCase):
    lista = '/organizacion/comunitarias/'
    crear = '/organizacion/comunitarias/nueva/'

    def setUp(self):
        self.norte = Delegacion.objects.create(nombre='Norte')
        self.sur = Delegacion.objects.create(nombre='Sur')
        self.categoria = CategoriaOrganizacion.objects.get_or_create(nombre='Cultural')[0]
        self.cargo = Cargo.objects.create(nombre='Gestor')
        self.admin = self.usuario('admin', Rol.ADMINISTRADOR)
        self.delegado = self.usuario('delegado', Rol.DELEGADO, self.norte)
        self.otro = self.usuario('otro', Rol.DELEGADO, self.sur)
        self.funcionario = self.usuario('funcionario', Rol.FUNCIONARIO, self.norte)
        self.coordinador = self.usuario('coord', Rol.COORDINADOR)

    def usuario(self, nombre, rol, delegacion=None):
        return Usuario.objects.create_user(email=nombre+'@ejemplo.cl', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=rol, delegacion=delegacion,
            cargo=self.cargo if rol == Rol.FUNCIONARIO else None)

    def entrar(self, usuario):
        self.client.force_login(usuario)

    def alta(self, nombre='Junta Norte', delegacion=None):
        return self.client.post(self.crear, {'nombre': nombre, 'categoria': self.categoria.pk,
                                             'delegacion': str(delegacion or self.norte.pk)})

    def test_administrador_crea_busca_edita_y_conserva_estado(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta().status_code, 302)
        respuesta = self.client.get(self.lista, {'q': 'Junta', 'estado': 'activo', 'delegacion': self.norte.pk})
        self.assertContains(respuesta, 'Junta Norte')
        self.assertContains(respuesta, 'Norte')
        self.assertContains(respuesta, 'Limpiar')
        self.assertEqual(self.client.post(self.lista+'1/editar/', {'nombre': 'Junta Nueva', 'delegacion': self.sur.pk}).status_code, 302)
        antes = self.foto()
        self.assertEqual(self.client.get(self.lista+'1/desactivar/').status_code, 405)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.post(self.lista+'1/desactivar/').status_code, 302)
        self.assertContains(self.client.get(self.lista, {'estado': 'inactivo'}), 'Junta Nueva')
        self.assertEqual(self.client.post(self.lista+'1/activar/').status_code, 302)
        self.assertContains(self.client.get(self.lista, {'estado': 'activo'}), 'Junta Nueva')

    def test_delegado_limita_propiedad_y_rechaza_delegacion_falsificada(self):
        self.entrar(self.delegado)
        antes = self.foto()
        self.assertEqual(self.alta('Ajena', self.sur.pk).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertNotContains(self.client.get(self.lista), 'Ajena')
        self.assertEqual(self.alta('Propia').status_code, 302)
        self.entrar(self.otro)
        antes = self.foto()
        self.assertEqual(self.client.post(self.lista+'1/editar/', {'nombre': 'Ataque', 'delegacion': self.sur.pk}).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.post(self.lista+'1/desactivar/').status_code, 403)
        self.assertEqual(self.foto(), antes)

    def test_duplicados_globales_inactivos_y_nombres_invalidos(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta('  Junta   Norte  ').status_code, 302)
        self.assertEqual(self.client.post(self.lista+'1/desactivar/').status_code, 302)
        antes = self.foto()
        for nombre in (' junta norte ', '  ', 'JUNTA NORTE'):
            respuesta = self.alta(nombre, self.sur.pk)
            self.assertEqual(self.foto(), antes)
            self.assertEqual(respuesta.status_code, 200)
            self.assertContains(respuesta, 'Ya existe una organización con ese nombre.' if nombre.strip() else 'Este campo es obligatorio.')
        lista = self.client.get(self.lista)
        self.assertEqual(len(lista.context['organizaciones']), 1)

    def test_funcionario_y_coordinador_administran(self):
        self.entrar(self.funcionario)
        self.assertEqual(self.alta('Propia').status_code, 302)
        self.assertContains(self.client.get(self.lista), 'Propia')
        self.entrar(self.coordinador)
        self.assertEqual(self.alta('Otra', self.sur.pk).status_code, 302)
        self.assertContains(self.client.get(self.lista), 'Otra')

    def test_delegacion_inactiva_y_csrf(self):
        self.entrar(self.delegado)
        self.norte.desactivar()
        antes = self.foto()
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.alta().status_code, 403)
        self.assertEqual(self.foto(), antes)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.admin)
        self.assertEqual(cliente.post(self.crear, {'nombre': 'Sin token', 'delegacion': self.sur.pk}).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.entrar(self.admin)
        self.assertNotContains(self.client.get(self.lista), 'Sin token')

    def test_navegacion_y_sin_controles_en_registro_ajeno(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta().status_code, 302)
        for actor in (self.admin, self.delegado, self.funcionario):
            self.entrar(actor)
            self.assertContains(self.client.get(self.lista), 'href="/organizacion/comunitarias/"')
        self.entrar(self.otro)
        respuesta = self.client.get(self.lista)
        self.assertNotContains(respuesta, self.lista+'1/editar/')
        self.assertNotContains(respuesta, self.lista+'1/desactivar/')

    def test_cambio_de_rol_persistido_y_delegacion_inactiva_funcionario(self):
        self.entrar(self.delegado)
        # Persistir el perfil por la API pública sincroniza su grupo; el actor
        # de la sesión permanece con la identidad anterior hasta la petición.
        vigente = Usuario.objects.get(pk=self.delegado.pk)
        vigente.rol = Rol.COORDINADOR
        vigente.save(update_fields=["rol"])
        antes = self.foto()
        self.assertEqual(self.alta().status_code, 302)
        self.assertEqual(self.foto()[0], antes[0] + 1)
        antes = self.foto()
        self.entrar(self.funcionario)
        self.norte.desactivar()
        self.assertEqual(self.client.get(self.lista).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.entrar(self.admin)
        self.assertEqual(len(self.client.get(self.lista).context['organizaciones']), 1)

    def test_acentos_y_casefold(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta('Straße').status_code, 302)
        antes = self.foto()
        respuesta = self.alta('STRASSE', self.sur.pk)
        self.assertContains(respuesta, 'Ya existe una organización con ese nombre.')
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.alta('Árbol').status_code, 302)
        self.assertEqual(self.alta('Arbol').status_code, 302)
        self.assertEqual(len(self.client.get(self.lista).context['organizaciones']), 3)

    def test_edicion_falsificada_y_delegacion_inactiva_no_modifican(self):
        self.entrar(self.delegado)
        self.assertEqual(self.alta().status_code, 302)
        antes = self.foto()
        self.assertEqual(self.client.post(self.lista+'1/editar/', {'nombre': 'Cambio', 'delegacion': self.sur.pk}).status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.entrar(self.admin)
        self.sur.desactivar()
        respuesta = self.alta('Rechazada', self.sur.pk)
        self.assertContains(respuesta, 'Escoja una opción válida.')
        self.assertEqual(self.foto(), antes)

    def test_conflicto_de_unicidad_de_base_no_deja_escrituras(self):
        self.entrar(self.admin)
        antes = self.foto()
        with patch('organizacion.models.OrganizacionComunitaria.save', side_effect=IntegrityError('unique')):
            respuesta = self.alta('Carrera')
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe una organización con ese nombre.')
        self.assertEqual(len(self.client.get(self.lista).context['organizaciones']), 0)
        self.assertEqual(self.foto(), antes)

    def foto(self):
        cliente = Client()
        cliente.force_login(self.admin)
        respuesta = cliente.get(self.lista)
        self.assertEqual(respuesta.status_code, 200)
        filas = sorted((o.pk, o.nombre, o.delegacion_id, o.activa) for o in respuesta.context['organizaciones'])
        return len(filas), filas

    def test_matriz_lectura_denegaciones_y_metodos(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta().status_code, 302)
        antes = self.foto()
        pk = antes[1][0][0]
        rutas = (self.crear, *(self.lista + f'{pk}/{accion}/' for accion in ('editar', 'activar', 'desactivar')))
        for actor in (self.admin, self.delegado, self.otro, self.funcionario):
            self.entrar(actor)
            respuesta = self.client.get(self.lista)
            self.assertContains(respuesta, 'Junta Norte')
            self.assertContains(respuesta, 'Norte')
            self.assertEqual(self.foto(), antes)
        for actor in (self.otro,):
            self.entrar(actor)
            for ruta in rutas[1:]:
                with self.subTest(actor=actor.email, ruta=ruta):
                    self.assertEqual(self.client.post(ruta, {'nombre': 'Ataque', 'delegacion': self.sur.pk}).status_code, 403)
                    self.assertEqual(self.foto(), antes)
        self.client.logout()
        for ruta in (self.lista, *rutas):
            self.assertEqual(self.client.get(ruta).status_code, 302)
            self.assertEqual(self.client.post(ruta, {}).status_code, 302)
            self.assertEqual(self.foto(), antes)
        self.entrar(self.admin)
        for accion in ('activar', 'desactivar'):
            for metodo in (self.client.get, self.client.head):
                self.assertEqual(metodo(self.lista + f'{pk}/{accion}/').status_code, 405)
                self.assertEqual(self.foto(), antes)
        for metodo in (self.client.get, self.client.head):
            for ruta in (self.lista, self.crear, self.lista + f'{pk}/editar/'):
                self.assertEqual(metodo(ruta).status_code, 200)
                self.assertEqual(self.foto(), antes)
        for accion in ('editar', 'activar', 'desactivar'):
            self.assertEqual(self.client.post(self.lista + f'{pk + 10000}/{accion}/', {}).status_code, 404)
            self.assertEqual(self.foto(), antes)

    def test_cuentas_y_delegaciones_no_vigentes(self):
        self.entrar(self.admin)
        self.alta()
        antes = self.foto()
        pk = antes[1][0][0]
        for actor in (self.delegado, self.funcionario):
            for campo, valor in (('delegacion_id', None), ('is_active', False)):
                with self.subTest(actor=actor.email, campo=campo):
                    self.entrar(actor)
                    if campo == 'delegacion_id':
                        with self.assertRaises(IntegrityError), transaction.atomic():
                            Usuario.objects.filter(pk=actor.pk).update(delegacion_id=None)
                    else:
                        Usuario._base_manager.filter(pk=actor.pk).update(is_active=False)
                        self.assertEqual(self.client.get(self.lista).status_code, 302)
                        self.assertEqual(self.client.post(self.lista + f'{pk}/desactivar/').status_code, 302)
                        Usuario._base_manager.filter(pk=actor.pk).update(is_active=True)
                    self.assertEqual(self.foto(), antes)
            self.entrar(actor)
            self.norte.desactivar()
            self.assertEqual(self.client.get(self.lista).status_code, 403)
            self.assertEqual(self.client.post(self.crear, {'categoria': self.categoria.pk, 'nombre': 'Ataque'}).status_code, 403)
            self.assertEqual(self.foto(), antes)
            self.norte.activar()

    def test_validacion_edicion_y_campos_forjados(self):
        self.entrar(self.admin)
        self.alta('Primera')
        self.alta('Segunda', self.sur.pk)
        antes = self.foto()
        pk = next(f[0] for f in antes[1] if f[1] == 'Segunda')
        self.client.post(self.lista + f'{pk}/desactivar/')
        antes = self.foto()
        primero = next(f[0] for f in antes[1] if f[1] == 'Primera')
        for nombre, mensaje in (('  sEGUNDA  ', 'Ya existe una organización con ese nombre.'),
                                ('   ', 'Este campo es obligatorio.'),
                                ('x' * 151, 'Asegúrese de que este valor tenga menos de 150 caracteres (tiene 151).')):
            for ruta in (self.crear, self.lista + f'{primero}/editar/'):
                respuesta = self.client.post(ruta, {'nombre': nombre, 'delegacion': self.norte.pk})
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, mensaje)
                self.assertEqual(self.foto(), antes)
        self.entrar(self.delegado)
        respuesta = self.client.post(self.lista + f'{primero}/editar/', {'nombre': 'Forjada', 'delegacion': self.sur.pk, 'activa': 'false'})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.client.post(self.lista + f'{primero}/editar/', {'nombre': 'Primera', 'activa': 'false'}).status_code, 302)
        self.assertEqual(self.foto(), antes)

    def test_restriccion_real_de_base_ante_prevalidacion_obsoleta(self):
        self.entrar(self.admin)
        self.alta('Existente')
        antes = self.foto()
        with patch('organizacion.formularios_comunitarias.OrganizacionComunitariaForm.clean_nombre', lambda form: form.cleaned_data['nombre']), patch('organizacion.models.OrganizacionComunitaria.full_clean', autospec=True, side_effect=lambda obj, **kwargs: obj.clean_fields(exclude=kwargs.get('exclude'))):
            respuesta = self.alta(' EXISTENTE ', self.sur.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe una organización con ese nombre.')
        self.assertEqual(self.foto(), antes)
        self.assertEqual(self.alta('Posterior').status_code, 302)

    def test_revalidacion_al_entrar_en_transaccion(self):
        from organizacion.comunitarias import actor_vigente
        from organizacion.models import OrganizacionComunitaria
        self.entrar(self.admin)
        self.alta()
        antes = self.foto()
        pk = antes[1][0][0]
        for cambio in ('rol', 'activo', 'dueno'):
            self.entrar(self.delegado)
            def vigente(actor, **kwargs):
                if kwargs.get('bloqueo'):
                    if cambio == 'rol':
                        Usuario.objects.filter(pk=actor.pk).update(rol=Rol.FUNCIONARIO, delegacion=self.sur, cargo=self.cargo)
                    elif cambio == 'activo':
                        Usuario._base_manager.filter(pk=actor.pk).update(is_active=False)
                    else:
                        OrganizacionComunitaria.objects.filter(pk=pk).update(delegacion=self.sur)
                return actor_vigente(actor, **kwargs)
            with patch('organizacion.vistas_comunitarias.actor_vigente', side_effect=vigente):
                self.assertEqual(self.client.post(self.lista + f'{pk}/editar/', {'nombre': 'Ataque'}).status_code, 403)
            self.assertEqual(self.foto(), antes)
            Usuario.objects.filter(pk=self.delegado.pk).update(rol=Rol.DELEGADO)

    def test_filtros_vacios_reset_y_actualizacion_parcial_nombre(self):
        from organizacion.models import OrganizacionComunitaria
        self.entrar(self.admin)
        self.alta('Primera')
        self.alta('Segunda', self.sur.pk)
        filas = self.foto()[1]
        pk = next(f[0] for f in filas if f[1] == 'Primera')
        objeto = OrganizacionComunitaria.objects.get(pk=pk)
        objeto.nombre = 'Cambiada'
        objeto.save(update_fields=['nombre'])
        antes = self.foto()
        respuesta = self.alta(' CAMBIADA ', self.sur.pk)
        self.assertContains(respuesta, 'Ya existe una organización con ese nombre.')
        self.assertEqual(self.foto(), antes)
        respuesta = self.client.get(self.lista, {'q': 'no existe', 'estado': 'activo', 'delegacion': self.sur.pk})
        self.assertContains(respuesta, 'Ningún registro coincide con el filtro.')
        self.assertContains(respuesta, 'Limpiar')
        self.assertEqual(len(respuesta.context['organizaciones']), 0)
        respuesta = self.client.get(self.lista, {'delegacion': self.sur.pk})
        self.assertEqual([o.nombre for o in respuesta.context['organizaciones']], ['Segunda'])
        self.assertEqual(len(self.client.get(self.lista).context['organizaciones']), 2)
        self.assertEqual(self.foto(), antes)

    def test_csrf_cubre_todas_las_mutaciones(self):
        self.entrar(self.admin)
        self.alta()
        antes = self.foto()
        pk = antes[1][0][0]
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.admin)
        for ruta in (self.crear, *(self.lista + f'{pk}/{accion}/' for accion in ('editar', 'activar', 'desactivar'))):
            self.assertEqual(cliente.post(ruta, {'nombre': 'Ataque', 'delegacion': self.norte.pk}).status_code, 403)
            self.assertEqual(self.foto(), antes)

    def test_edicion_duplicada_unicode(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta('Straße').status_code, 302)
        self.assertEqual(self.alta('Otra', self.sur.pk).status_code, 302)
        antes = self.foto()
        pk = next(f[0] for f in antes[1] if f[1] == 'Otra')
        respuesta = self.client.post(self.lista + f'{pk}/editar/', {'nombre': 'STRASSE', 'delegacion': self.sur.pk})
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Ya existe una organización con ese nombre.')
        self.assertEqual(self.foto(), antes)

    def test_estado_forjado_ignorado_en_creacion_y_edicion(self):
        for actor, nombre in ((self.admin, 'Admin'), (self.delegado, 'Delegado')):
            with self.subTest(actor=nombre):
                self.entrar(actor)
                antes = self.foto()
                respuesta = self.client.post(self.crear, {'categoria': self.categoria.pk, 'nombre': nombre, 'delegacion': self.norte.pk, 'activa': 'false', 'active': 'false'})
                self.assertEqual(respuesta.status_code, 302)
                despues = self.foto()
                nuevas = [f for f in despues[1] if f not in antes[1]]
                self.assertEqual(len(nuevas), 1)
                pk = nuevas[0][0]
                self.assertEqual(despues, (antes[0] + 1, sorted(antes[1] + [(pk, nombre, self.norte.pk, True)])))
                self.assertEqual(self.client.post(self.lista + f'{pk}/desactivar/').status_code, 302)
                inactiva = self.foto()
                self.assertIn((pk, nombre, self.norte.pk, False), inactiva[1])
                respuesta = self.client.post(self.lista + f'{pk}/editar/', {'nombre': nombre, 'delegacion': self.norte.pk, 'activa': 'true', 'active': 'true'})
                self.assertEqual(respuesta.status_code, 302)
                self.assertEqual(self.foto(), inactiva)

    def test_navegacion_representativa_y_controles_ocultos(self):
        from organizacion.tests.test_navegacion import EnlacesNavbar
        self.entrar(self.admin)
        self.assertEqual(self.alta().status_code, 302)
        pk = self.foto()[1][0][0]
        for actor in (self.admin, self.delegado, self.funcionario, self.coordinador):
            with self.subTest(actor=actor.rol):
                self.entrar(actor)
                respuesta = self.client.get('/cuentas/mi-cuenta/')
                self.assertEqual(respuesta.status_code, 200)
                enlaces = EnlacesNavbar(respuesta.content.decode()).enlaces
                enlace = (self.lista, 'Organizaciones comunitarias')
                self.assertEqual(enlaces.count(enlace), 1)
        for actor in (self.otro,):
            self.entrar(actor)
            respuesta = self.client.get(self.lista)
            self.assertNotContains(respuesta, self.lista + f'{pk}/editar/')
            self.assertNotContains(respuesta, self.lista + f'{pk}/desactivar/')
            self.assertNotContains(respuesta, self.lista + f'{pk}/activar/')

    def test_csrf_tambien_protege_estado(self):
        self.entrar(self.admin)
        self.assertEqual(self.alta().status_code, 302)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.admin)
        antes = self.foto()
        self.assertEqual(cliente.post(self.lista+'1/desactivar/').status_code, 403)
        self.assertEqual(self.foto(), antes)
        respuesta = self.client.get(self.lista, {'estado': 'activo'})
        self.assertEqual(len(respuesta.context['organizaciones']), 1)
