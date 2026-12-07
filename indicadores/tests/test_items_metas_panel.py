"""Comportamiento público de la gestión integrada de ítems y metas."""
from copy import deepcopy

from django.conf import settings
from django.test import Client, override_settings
from django.urls import reverse

from actividades.cupos import CupoDiario, admitir
from actividades.models import Actividad, Evidencia
from actividades.tests.base import BaseActividades
from cuentas.models import Usuario
from indicadores.models import Item, MetaItem, Periodo
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PanelItemsMetasTests(BaseActividades):
    def setUp(self):
        super().setUp()
        # Usar las mismas vías de admisión y creación que el dominio; MEDIA_ROOT es temporal.
        with admitir(self.funcionario.pk):
            actividad = self.crear_actividad()
            self.crear_evidencia(actividad)

    def snapshot(self):
        modelos = (Item, MetaItem, Actividad, Evidencia, CupoDiario, Usuario, Cargo, Delegacion)
        return {modelo.__name__: {fila['id']: fila for fila in modelo.objects.order_by('pk').values()}
                for modelo in modelos}

    def test_catalogo_sin_periodo_incluye_inactivos_sin_inventar_metas(self):
        Periodo.objects.update(abierto=False)
        inactivo = Item.objects.create(nombre='Ítem inactivo sin meta', cargo=self.cargo,
                                       delegacion=self.delegacion, activo=False)
        self.client.force_login(self.delegado)
        antes = self.snapshot()
        respuesta = self.client.get(reverse('indicadores:metas'), {'cargo': self.cargo.pk})
        self.assertContains(respuesta, self.item.nombre)
        self.assertContains(respuesta, inactivo.nombre)
        self.assertContains(respuesta, 'Añadir ítem')
        self.assertNotContains(respuesta, f'name="peso_{self.item.pk}"')
        self.assertNotContains(respuesta, 'Guardar metas')
        self.assertEqual(self.snapshot(), antes)
        self.assertFalse(MetaItem.objects.exists())

    def test_formulario_heredado_sigue_disponible_y_redirige(self):
        self.client.force_login(self.delegado)
        url = reverse('indicadores:item_nuevo')
        antes = self.snapshot()
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.snapshot(), antes)
        respuesta = self.client.post(url, {'nombre': 'Ítem heredado', 'cargo': self.cargo.pk})
        self.assertRedirects(respuesta, reverse('indicadores:items'), fetch_redirect_response=False)
        item = Item.objects.get(nombre='Ítem heredado')
        esperado = deepcopy(antes)
        esperado['Item'][item.pk] = {'id': item.pk, 'nombre': 'Ítem heredado', 'cargo_id': self.cargo.pk,
                                    'delegacion_id': self.delegacion.pk, 'activo': True}
        self.assertEqual(self.snapshot(), esperado)
        for accion, activo in [('desactivar', False), ('activar', True)]:
            respuesta = self.client.post(reverse(f'indicadores:item_{accion}', args=[item.pk]))
            self.assertRedirects(respuesta, reverse('indicadores:items'), fetch_redirect_response=False)
            esperado['Item'][item.pk]['activo'] = activo
            self.assertEqual(self.snapshot(), esperado)

    def test_panel_crea_edita_y_cambia_estado_por_rol(self):
        for usuario in (self.delegado, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.client.force_login(usuario)
                antes = self.snapshot()
                nuevo = reverse('indicadores:item_nuevo')
                datos = {'cargo': self.cargo.pk, 'delegacion': self.delegacion.pk}
                panel = self.client.get(nuevo, datos, HTTP_X_METAS_PANEL='1')
                self.assertContains(panel, self.cargo.nombre)
                self.assertContains(panel, self.delegacion.nombre)
                self.assertEqual(self.snapshot(), antes)
                nombre = f'<Nombre {usuario.pk}>'
                respuesta = self.client.post(nuevo, {**datos, 'nombre': nombre}, HTTP_X_METAS_PANEL='1')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.json(), {'ok': True})
                item = Item.objects.get(nombre=nombre)
                esperado = deepcopy(antes)
                esperado['Item'][item.pk] = {'id': item.pk, 'nombre': nombre, 'cargo_id': self.cargo.pk,
                                            'delegacion_id': self.delegacion.pk, 'activo': True}
                self.assertEqual(self.snapshot(), esperado)
                self.assertFalse(MetaItem.objects.filter(item=item).exists())
                editar = reverse('indicadores:item_editar', args=[item.pk])
                self.assertContains(self.client.get(editar, HTTP_X_METAS_PANEL='1'), '&lt;Nombre')
                self.assertEqual(self.snapshot(), esperado)
                respuesta = self.client.post(editar, {'nombre': f'Cambiado {usuario.pk}', 'cargo': self.otro_cargo.pk}, HTTP_X_METAS_PANEL='1')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.json(), {'ok': True})
                esperado['Item'][item.pk]['nombre'] = f'Cambiado {usuario.pk}'
                self.assertEqual(self.snapshot(), esperado)
                for accion, activo in [('desactivar', False), ('activar', True)]:
                    respuesta = self.client.post(reverse(f'indicadores:item_{accion}', args=[item.pk]), HTTP_X_METAS_PANEL='1')
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertEqual(respuesta.json(), {'ok': True})
                    esperado['Item'][item.pk]['activo'] = activo
                    self.assertEqual(self.snapshot(), esperado)

    def test_duplicado_rechazado_sin_mutaciones(self):
        self.client.force_login(self.delegado)
        antes = self.snapshot()
        respuesta = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': self.item.nombre, 'cargo': self.cargo.pk}, HTTP_X_METAS_PANEL='1')
        self.assertContains(respuesta, 'Ya existe un ítem con ese nombre en este cargo y delegación.', status_code=400)
        self.assertEqual(self.snapshot(), antes)

    def test_permisos_alcance_y_csrf(self):
        editar_ajeno = reverse('indicadores:item_editar', args=[self.item_otra_delegacion.pk])
        nuevo = reverse('indicadores:item_nuevo')
        self.client.force_login(self.delegado)
        antes = self.snapshot()
        for cabeceras in ({}, {'HTTP_X_METAS_PANEL': '1'}):
            for metodo in ('get', 'post'):
                respuesta = getattr(self.client, metodo)(editar_ajeno, {'nombre': 'Ajeno'}, **cabeceras)
                self.assertEqual(respuesta.status_code, 404)
                self.assertEqual(self.snapshot(), antes)
            for accion in ('activar', 'desactivar'):
                url = reverse(f'indicadores:item_{accion}', args=[self.item_otra_delegacion.pk])
                self.assertEqual(self.client.post(url, **cabeceras).status_code, 404)
                self.assertEqual(self.snapshot(), antes)
        for usuario in (self.funcionario, self.coordinador):
            self.client.force_login(usuario)
            antes = self.snapshot()
            for cabeceras in ({}, {'HTTP_X_METAS_PANEL': '1'}):
                for metodo in ('get', 'post'):
                    respuesta = getattr(self.client, metodo)(nuevo, {'nombre': 'Prohibido', 'cargo': self.cargo.pk}, **cabeceras)
                    self.assertEqual(respuesta.status_code, 403)
                    self.assertEqual(self.snapshot(), antes)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.delegado)
        antes = self.snapshot()
        for cabeceras in ({}, {'HTTP_X_METAS_PANEL': '1'}):
            self.assertEqual(cliente.post(nuevo, {'nombre': 'Sin CSRF', 'cargo': self.cargo.pk}, **cabeceras).status_code, 403)
            self.assertEqual(self.snapshot(), antes)
            for accion in ('activar', 'desactivar'):
                url = reverse(f'indicadores:item_{accion}', args=[self.item.pk])
                self.assertEqual(cliente.post(url, **cabeceras).status_code, 403)
                self.assertEqual(self.snapshot(), antes)
                self.assertEqual(cliente.get(url, **cabeceras).status_code, 405)
                self.assertEqual(self.snapshot(), antes)

    def test_anonimo_e_inactivo_son_redirigidos_al_login(self):
        nuevo = reverse('indicadores:item_nuevo')
        for inactivo in (False, True):
            cliente = Client()
            if inactivo:
                self.delegado.is_active = False
                self.delegado.save(update_fields=['is_active'])
                cliente.force_login(self.delegado)
            antes = self.snapshot()
            for cabeceras in ({}, {'HTTP_X_METAS_PANEL': '1'}):
                for metodo in ('get', 'post'):
                    datos = {'nombre': 'No permitido', 'cargo': self.cargo.pk} if metodo == 'post' else {}
                    respuesta = getattr(cliente, metodo)(nuevo, datos, **cabeceras)
                    self.assertRedirects(respuesta, f'{reverse(settings.LOGIN_URL)}?next={nuevo}', fetch_redirect_response=False)
                    self.assertEqual(self.snapshot(), antes)

    def test_inactivo_fijo_y_periodo_cerrado(self):
        otro = Item.objects.create(nombre='Segundo', cargo=self.cargo, delegacion=self.delegacion, activo=False)
        activa = MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=80, objetivo=10)
        fija = MetaItem.objects.create(item=otro, periodo=self.periodo, peso=20, objetivo=5)
        self.client.force_login(self.delegado)
        url = reverse('indicadores:metas')
        datos = {'cargo': self.cargo.pk, 'periodo': self.periodo.pk, f'peso_{self.item.pk}': '80', f'objetivo_{self.item.pk}': '12', f'peso_{otro.pk}': '99'}
        antes = self.snapshot()
        respuesta = self.client.get(url, {'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertContains(respuesta, 'inactivo')
        self.assertContains(respuesta, '<td class="r" data-label="Ponderación base">20%</td>', html=True)
        self.assertContains(respuesta, '<td class="r" data-label="Objetivo base">5</td>', html=True)
        self.assertNotContains(respuesta, f'name="peso_{otro.pk}"')
        self.assertNotContains(respuesta, f'name="objetivo_{otro.pk}"')
        self.assertEqual(self.snapshot(), antes)
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        esperado = deepcopy(antes)
        esperado['MetaItem'][activa.pk]['objetivo'] = 12
        self.assertEqual(self.snapshot(), esperado)
        fija.refresh_from_db()
        self.assertEqual((fija.peso, fija.objetivo), (20, 5))
        self.periodo.abierto = False
        self.periodo.save()
        antes = self.snapshot()
        respuesta = self.client.get(url, {'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertContains(respuesta, 'Añadir ítem')
        self.assertNotContains(respuesta, f'name="peso_{self.item.pk}"')
        self.assertNotContains(respuesta, 'Guardar metas')
        respuesta = self.client.post(url, datos)
        self.assertContains(respuesta, 'Solo se pueden editar las metas de un período abierto.', status_code=400)
        self.assertEqual(self.snapshot(), antes)
