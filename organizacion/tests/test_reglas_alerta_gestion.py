from unittest.mock import patch

from django.test import Client, override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades
from cuentas.validadores import Rol
from organizacion.models import ReglaAlerta


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class GestionReglasTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.administrador)
        self.regla = ReglaAlerta.objects.get(tipo='por_vencer')
        self.vencida = ReglaAlerta.objects.get(tipo='vencida')
        self.lista = reverse('organizacion:regla_alerta_list')
        self.crear = reverse('organizacion:regla_alerta_create')
        self.editar = reverse('organizacion:regla_alerta_update', args=[self.regla.pk])
        self.desactivar = reverse('organizacion:regla_alerta_desactivar', args=[self.regla.pk])
        self.activar = reverse('organizacion:regla_alerta_activar', args=[self.regla.pk])
        self.datos = {'nombre': 'Aviso modificado', 'tipo': 'por_vencer', 'dias_anticipacion': 3, 'prioridad': 'critica'}

    def snapshot(self):
        return list(ReglaAlerta.objects.order_by('pk').values())

    def test_listar_editar_y_estado(self):
        antes = self.snapshot()
        self.assertContains(self.client.get(self.lista), self.regla.nombre)
        self.assertEqual(self.client.get(self.crear).status_code, 200)
        self.assertEqual(self.client.get(self.editar).status_code, 200)
        self.assertEqual(self.snapshot(), antes)
        self.assertEqual(self.client.post(self.editar, self.datos).status_code, 302)
        self.regla.refresh_from_db()
        self.assertEqual((self.regla.nombre, self.regla.tipo, self.regla.activa, self.regla.actualizado_por_id),
                         ('Aviso modificado', 'por_vencer', True, self.administrador.pk))
        self.assertContains(self.client.get(self.lista), self.administrador.email)
        for url, estado in [(self.desactivar, False), (self.activar, True)]:
            antes = self.snapshot()
            self.assertEqual(self.client.get(url).status_code, 405)
            self.assertEqual(self.snapshot(), antes)
            self.assertEqual(self.client.post(url).status_code, 302)
            self.regla.refresh_from_db()
            self.assertEqual((self.regla.activa, self.regla.actualizado_por_id), (estado, self.administrador.pk))

    def test_crear_tipo_faltante_y_duplicados_incluso_inactivos(self):
        self.assertEqual(self.client.post(self.desactivar).status_code, 302)
        antes = self.snapshot()
        respuesta = self.client.post(self.crear, self.datos)
        self.assertContains(respuesta, 'tipo')
        self.assertEqual(self.snapshot(), antes)
        self.regla.delete()  # Solo en la base aislada de prueba.
        respuesta = self.client.post(self.crear, self.datos)
        self.assertEqual(respuesta.status_code, 302)
        nueva = ReglaAlerta.objects.get(tipo='por_vencer')
        self.assertEqual((nueva.activa, nueva.actualizado_por_id), (True, self.administrador.pk))

    def test_invalidos_no_mutan(self):
        for cambios in ({'tipo': 'inventado'}, {'prioridad': 'inventada'},
                        {'dias_anticipacion': -1}, {'tipo': 'vencida', 'dias_anticipacion': 1},
                        {'tipo': 'por_vencer'}):
            with self.subTest(cambios=cambios):
                antes = self.snapshot()
                respuesta = self.client.post(self.crear, dict(self.datos, **cambios))
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context['form'].errors)
                self.assertEqual(self.snapshot(), antes)

    def test_edicion_invalida_y_regla_inactiva(self):
        self.client.post(self.desactivar)
        antes = self.snapshot()
        respuesta = self.client.post(self.editar, dict(self.datos, prioridad='invalida'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context['form'].errors)
        self.assertEqual(self.snapshot(), antes)
        datos = {clave: valor for clave, valor in self.datos.items() if clave != 'tipo'}
        self.assertEqual(self.client.post(self.editar, datos).status_code, 302)
        self.regla.refresh_from_db()
        self.assertEqual((self.regla.tipo, self.regla.activa), ('por_vencer', False))

    def test_rechaza_tipo_modificado(self):
        for tipo in ('vencida', '', ['vencida', 'por_vencer']):
            with self.subTest(tipo=tipo):
                antes = self.snapshot()
                respuesta = self.client.post(self.editar, dict(self.datos, tipo=tipo))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, 'El tipo no se puede cambiar.')
                self.assertEqual(self.snapshot(), antes)

    def test_rechaza_campos_protegidos_en_formularios(self):
        self.regla.delete()  # Tipo libre en la base aislada para que crear sea válido.
        editar = reverse('organizacion:regla_alerta_update', args=[self.vencida.pk])
        for url, tipo, dias in ((self.crear, 'por_vencer', 3), (editar, 'vencida', 0)):
            for campo in ('activa', 'actualizado_por', 'actualizado_en', 'delegacion', 'rol', 'is_staff', 'is_superuser'):
                with self.subTest(url=url, campo=campo):
                    antes = self.snapshot()
                    datos = dict(self.datos, tipo=tipo, dias_anticipacion=dias, **{campo: ''})
                    respuesta = self.client.post(url, datos)
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertContains(respuesta, 'No se permite enviar campos protegidos.')
                    self.assertEqual(self.snapshot(), antes)

    def test_rechaza_datos_extra_en_cambio_estado(self):
        for url in (self.desactivar, self.activar):
            for campo in ('activa', 'actualizado_por', 'actualizado_en', 'delegacion', 'rol', 'is_staff', 'is_superuser', 'otro'):
                with self.subTest(url=url, campo=campo):
                    antes = self.snapshot()
                    self.assertEqual(self.client.post(url, {campo: ''}).status_code, 400)
                    self.assertEqual(self.snapshot(), antes)

    def test_busqueda_y_estado(self):
        self.client.post(self.desactivar)
        antes = self.snapshot()
        respuesta = self.client.get(self.lista, {'q': self.regla.nombre, 'estado': 'inactivo'})
        self.assertContains(respuesta, self.regla.nombre)
        self.assertNotContains(respuesta, self.vencida.nombre)
        self.assertContains(respuesta, 'Limpiar')
        respuesta = self.client.get(self.lista, {'q': self.regla.nombre, 'estado': 'activo'})
        self.assertNotContains(respuesta, f'<td>{self.regla.nombre}</td>', html=True)
        self.assertEqual(self.snapshot(), antes)

    def test_permisos_anonimo_roles_y_cuenta_inactiva(self):
        urls = [(self.lista, 'get'), (self.crear, 'get'), (self.editar, 'get'),
                (self.crear, 'post'), (self.editar, 'post'), (self.desactivar, 'post'), (self.activar, 'post')]
        antes = self.snapshot()
        self.funcionario.is_staff = True
        self.funcionario.is_superuser = True
        self.funcionario.save(update_fields=['is_staff', 'is_superuser'])
        for usuario in (self.funcionario, self.delegado, self.coordinador):
            self.client.force_login(usuario)
            for url, metodo in urls:
                self.assertEqual(getattr(self.client, metodo)(url, self.datos).status_code, 403)
        self.client.logout()
        for url, metodo in urls:
            self.assertEqual(getattr(self.client, metodo)(url, self.datos).status_code, 302)
        self.client.force_login(self.administrador)
        self.administrador.is_active = False
        self.administrador.save(update_fields=['is_active'])
        for url, metodo in urls:
            self.assertNotEqual(getattr(self.client, metodo)(url, self.datos).status_code, 200)
        self.assertEqual(self.snapshot(), antes)

    def test_autoridad_revocada_durante_escritura(self):
        from cuentas.servicios import _identidad_serializada
        from contextlib import contextmanager
        @contextmanager
        def revocada(actor):
            with _identidad_serializada(actor) as vigente:
                vigente.rol = Rol.COORDINADOR
                yield vigente
        antes = self.snapshot()
        with patch('organizacion.vistas_alertas._identidad_serializada', revocada):
            for url in (self.crear, self.editar, self.desactivar, self.activar):
                self.assertEqual(self.client.post(url, self.datos).status_code, 403)
        @contextmanager
        def desactivada(actor):
            with _identidad_serializada(actor) as vigente:
                vigente.is_active = False
                yield vigente
        with patch('organizacion.vistas_alertas._identidad_serializada', desactivada):
            for url in (self.crear, self.editar, self.desactivar, self.activar):
                self.assertEqual(self.client.post(url, self.datos).status_code, 403)
        self.assertEqual(self.snapshot(), antes)

    def test_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.administrador)
        antes = self.snapshot()
        for url in (self.crear, self.editar, self.desactivar, self.activar):
            self.assertEqual(cliente.post(url, self.datos).status_code, 403)
        self.assertEqual(self.snapshot(), antes)
        cliente.get(self.lista)
        token = cliente.cookies['csrftoken'].value
        self.assertEqual(cliente.post(self.desactivar, HTTP_X_CSRFTOKEN=token).status_code, 302)
        self.regla.refresh_from_db()
        self.assertFalse(self.regla.activa)
