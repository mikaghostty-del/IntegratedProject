"""Mantenedor de Ítems y pantalla de Metas por cargo (valores rellenables por el Delegado y el Administrador)."""
from datetime import date

from django.test import override_settings
from django.urls import reverse

from actividades.models import Actividad, Evidencia, CupoDiario
from actividades.tests.base import BaseActividades, crear_asignacion
from agenda.tests.test_portal import confirmar_puntaje
from cuentas.validadores import Rol
from indicadores.models import Item, MetaItem, Periodo
from organizacion.models import Cargo
from organizacion.tests.test_navegacion import EnlacesNavbar


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ItemsTests(BaseActividades):
    def entrar(self, usuario):
        self.client.force_login(usuario)

    def test_acceso_por_rol(self):
        url = reverse('indicadores:items')
        self.assertEqual(self.client.get(url).status_code, 302)  # anónimo
        for usuario, esperado in ((self.funcionario, 403), (self.coordinador, 403),
                                  (self.delegado, 200), (self.administrador, 200)):
            with self.subTest(rol=usuario.rol):
                self.entrar(usuario)
                self.assertEqual(self.client.get(url).status_code, esperado)

    def test_sin_sesion_va_al_acceso_real_y_no_a_una_pagina_inexistente(self):
        for nombre in ('indicadores:items', 'indicadores:metas', 'indicadores:periodos'):
            with self.subTest(pantalla=nombre):
                self.assertRedirects(self.client.get(reverse(nombre)), f'/login/?next={reverse(nombre)}',
                                     fetch_redirect_response=False)

    def test_delegado_solo_ve_su_delegacion_y_administrador_todas(self):
        self.entrar(self.delegado)
        propio = self.client.get(reverse('indicadores:items'))
        self.assertContains(propio, self.item.nombre)
        self.assertNotContains(propio, 'Visitas B')
        self.entrar(self.administrador)
        todo = self.client.get(reverse('indicadores:items'))
        self.assertContains(todo, self.item.nombre)
        self.assertContains(todo, 'Visitas B')

    def test_buscar_y_filtrar(self):
        self.entrar(self.delegado)
        url = reverse('indicadores:items')
        editar = lambda item: reverse('indicadores:item_editar', args=[item.pk])   # una fila de la tabla = su enlace Editar

        def filas(datos):
            return self.client.get(url, datos).content.decode()

        html = filas({'q': 'terreno'})
        self.assertIn(editar(self.item), html)
        self.assertNotIn(editar(self.item_otro_cargo), html)
        html = filas({'cargo': self.otro_cargo.pk})
        self.assertIn(editar(self.item_otro_cargo), html)
        self.assertNotIn(editar(self.item), html)
        self.item_otro_cargo.activo = False
        self.item_otro_cargo.save()
        html = filas({'estado': 'inactivo'})
        self.assertIn(editar(self.item_otro_cargo), html)
        self.assertNotIn(editar(self.item), html)
        self.assertContains(self.client.get(url, {'q': 'no-existe'}), 'Ningún ítem coincide con el filtro.')

    def test_delegado_crea_en_su_delegacion_con_alerta(self):
        self.entrar(self.delegado)
        r = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': 'Talleres', 'cargo': self.cargo.pk}, follow=True)
        nuevo = Item.objects.get(nombre='Talleres')
        self.assertEqual(nuevo.delegacion, self.delegacion)
        self.assertEqual(nuevo.cargo, self.cargo)
        self.assertContains(r, 'class="swal swal-success"')
        self.assertContains(r, 'Ítem «Talleres» creado correctamente.')

    def test_nombre_repetido_en_el_mismo_cargo_y_delegacion_se_rechaza(self):
        self.entrar(self.delegado)
        r = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': self.item.nombre.upper(), 'cargo': self.cargo.pk})
        self.assertContains(r, 'Ya existe un ítem con ese nombre')
        self.assertEqual(Item.objects.filter(delegacion=self.delegacion, cargo=self.cargo).count(), 1)
        # mismo nombre en otro cargo: permitido
        r = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': self.item.nombre, 'cargo': self.otro_cargo.pk})
        self.assertEqual(r.status_code, 302)

    def test_cargo_inactivo_no_se_puede_elegir(self):
        inactivo = Cargo.objects.create(nombre='Antiguo', activo=False)
        self.entrar(self.delegado)
        r = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': 'Nuevo', 'cargo': inactivo.pk})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Item.objects.filter(nombre='Nuevo').exists())

    def test_administrador_elige_la_delegacion(self):
        self.entrar(self.administrador)
        sin = self.client.post(reverse('indicadores:item_nuevo'), {'nombre': 'Global', 'cargo': self.cargo.pk})
        self.assertEqual(sin.status_code, 200)
        self.assertFalse(Item.objects.filter(nombre='Global').exists())
        con = self.client.post(reverse('indicadores:item_nuevo'),
                               {'nombre': 'Global', 'cargo': self.cargo.pk, 'delegacion': self.otra_delegacion.pk})
        self.assertEqual(con.status_code, 302)
        self.assertEqual(Item.objects.get(nombre='Global').delegacion, self.otra_delegacion)

    def test_editar_solo_el_nombre_y_no_items_ajenos(self):
        self.entrar(self.delegado)
        url = reverse('indicadores:item_editar', args=[self.item.pk])
        r = self.client.post(url, {'nombre': 'Visitas largas', 'cargo': self.otro_cargo.pk}, follow=True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.nombre, 'Visitas largas')
        self.assertEqual(self.item.cargo, self.cargo)            # el cargo no cambia
        self.assertContains(r, 'Ítem «Visitas largas» actualizado correctamente.')
        ajeno = reverse('indicadores:item_editar', args=[self.item_otra_delegacion.pk])
        self.assertEqual(self.client.get(ajeno).status_code, 404)

    def test_desactivar_y_activar_con_alerta_y_sin_borrar(self):
        self.entrar(self.delegado)
        r = self.client.post(reverse('indicadores:item_desactivar', args=[self.item.pk]), follow=True)
        self.item.refresh_from_db()
        self.assertFalse(self.item.activo)
        self.assertContains(r, 'Ítem «Visitas a terreno» desactivado.')
        r = self.client.post(reverse('indicadores:item_activar', args=[self.item.pk]), follow=True)
        self.item.refresh_from_db()
        self.assertTrue(self.item.activo)
        self.assertContains(r, 'activado.')
        self.assertEqual(self.client.get(reverse('indicadores:item_desactivar', args=[self.item.pk])).status_code, 405)
        self.assertEqual(self.client.post(reverse('indicadores:item_desactivar', args=[self.item_otra_delegacion.pk])).status_code, 404)

    def test_lista_usa_aviso_emergente_para_desactivar(self):
        self.entrar(self.delegado)
        html = self.client.get(reverse('indicadores:items')).content.decode()
        self.assertIn(f'popovertarget="conf-{self.item.pk}"', html)
        self.assertIn(f'action="{reverse("indicadores:item_desactivar", args=[self.item.pk])}"', html)


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MetasPorCargoTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.item2 = Item.objects.create(nombre='Talleres', cargo=cls.cargo, delegacion=cls.delegacion)

    def datos(self, **extra):
        base = {'cargo': self.cargo.pk, 'periodo': self.periodo.pk,
                f'peso_{self.item.pk}': '60', f'objetivo_{self.item.pk}': '20',
                f'peso_{self.item2.pk}': '40', f'objetivo_{self.item2.pk}': '10'}
        base.update(extra)
        return base

    def abrir(self, usuario, datos=None):
        self.client.force_login(usuario)
        return self.client.get(reverse('indicadores:metas'), datos or {})

    def preparar_meta_inactiva(self, usuario):
        activa = MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=80, objetivo=10)
        inactiva = MetaItem.objects.create(item=self.item2, periodo=self.periodo, peso=20, objetivo=5)
        self.crear_actividad()
        self.client.force_login(usuario)
        respuesta = self.client.post(reverse('indicadores:item_desactivar', args=[self.item2.pk]))
        self.assertEqual(respuesta.status_code, 302)
        return activa, inactiva

    def estado_metas(self):
        return {modelo.__name__: list(modelo.objects.order_by('pk').values())
                for modelo in (MetaItem, Item, Actividad, Evidencia, CupoDiario)}

    def test_guardar_con_meta_inactiva_conserva_historial(self):
        from django.db import transaction
        for usuario in (self.delegado, self.administrador):
            with self.subTest(rol=usuario.rol), transaction.atomic():
                activa, inactiva = self.preparar_meta_inactiva(usuario)
                antes = self.estado_metas()
                datos = {'cargo': self.cargo.pk, 'periodo': self.periodo.pk,
                         f'peso_{self.item.pk}': '80', f'objetivo_{self.item.pk}': '25'}
                if usuario == self.administrador:
                    datos['delegacion'] = self.delegacion.pk
                respuesta = self.client.post(reverse('indicadores:metas'), datos)
                destino = f'{reverse("indicadores:metas")}?cargo={self.cargo.pk}&periodo={self.periodo.pk}'
                if usuario == self.administrador:
                    destino += f'&delegacion={self.delegacion.pk}'
                self.assertRedirects(respuesta, destino + "&vista=plantilla", fetch_redirect_response=False)
                pagina = self.client.get(destino)
                self.assertContains(pagina, 'Metas de «Cargo demo» guardadas correctamente.')
                self.assertContains(pagina, self.item2.nombre)
                self.assertNotContains(pagina, f'name="peso_{self.item2.pk}"')
                self.assertNotContains(pagina, f'name="objetivo_{self.item2.pk}"')
                activa.refresh_from_db()
                inactiva.refresh_from_db()
                self.assertEqual((activa.peso, activa.objetivo), (80, 25))
                despues = self.estado_metas()
                for fila in antes['MetaItem']:
                    if fila['id'] == activa.pk:
                        fila['objetivo'] = 25
                self.assertEqual(despues, antes)
                transaction.set_rollback(True)

    def test_rechaza_sumas_con_meta_inactiva_sin_mutaciones(self):
        self.preparar_meta_inactiva(self.delegado)
        antes = self.estado_metas()
        for peso, total in ((90, 110), (70, 90), (100, 120)):
            with self.subTest(peso=peso):
                datos = {'cargo': self.cargo.pk, 'periodo': self.periodo.pk,
                         f'peso_{self.item.pk}': str(peso), f'objetivo_{self.item.pk}': '25'}
                respuesta = self.client.post(reverse('indicadores:metas'), datos)
                self.assertContains(respuesta, f'Los ponderadores deben sumar exactamente 100 % (ahora suman {total} %).', status_code=400)
                self.assertEqual(self.estado_metas(), antes)

    def test_acceso_por_rol(self):
        self.assertEqual(self.client.get(reverse('indicadores:metas')).status_code, 302)
        for usuario in (self.funcionario, self.coordinador):
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.abrir(usuario).status_code, 403)
        for usuario in (self.delegado, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.abrir(usuario).status_code, 200)

    def test_no_hay_boton_ver_y_el_periodo_se_elige_con_botones(self):
        html = self.abrir(self.delegado).content.decode()
        self.assertNotIn('>Ver<', html)
        self.assertIn(f'periodo={self.periodo.pk}', html)       # botón de selección del período
        self.assertIn('aria-label="Períodos"', html)

    def test_administrador_elige_la_delegacion_y_ve_sus_items(self):
        r = self.abrir(self.administrador, {'delegacion': self.delegacion.pk, 'cargo': self.cargo.pk})
        self.assertContains(r, 'aria-label="Delegaciones"')
        self.assertContains(r, self.item.nombre)
        self.assertNotContains(r, 'Visitas B')
        r = self.abrir(self.administrador, {'delegacion': self.otra_delegacion.pk, 'cargo': self.cargo.pk})
        self.assertContains(r, 'Visitas B')
        self.assertNotContains(r, self.item.nombre + '</td>')
        # El Delegado no ve selector de delegación ni puede cambiarla por la URL
        r = self.abrir(self.delegado, {'delegacion': self.otra_delegacion.pk, 'cargo': self.cargo.pk})
        self.assertNotContains(r, 'aria-label="Delegaciones"')
        self.assertNotContains(r, 'Visitas B')

    def test_administrador_rellena_y_guarda_las_metas_de_cualquier_delegacion(self):
        self.client.force_login(self.administrador)
        datos = self.datos(delegacion=self.delegacion.pk)
        r = self.client.post(reverse('indicadores:metas'), datos, follow=True)
        self.assertContains(r, 'Metas de «Cargo demo» guardadas correctamente.')
        self.assertEqual(MetaItem.objects.get(item=self.item, periodo=self.periodo).peso, 60)
        # otra delegación
        otra = {'delegacion': self.otra_delegacion.pk, 'cargo': self.cargo.pk, 'periodo': self.periodo.pk,
                f'peso_{self.item_otra_delegacion.pk}': '100', f'objetivo_{self.item_otra_delegacion.pk}': '7'}
        self.assertEqual(self.client.post(reverse('indicadores:metas'), otra).status_code, 302)
        self.assertEqual(MetaItem.objects.get(item=self.item_otra_delegacion, periodo=self.periodo).objetivo, 7)

    def test_el_administrador_no_puede_mezclar_items_de_otra_delegacion(self):
        self.client.force_login(self.administrador)
        datos = self.datos(delegacion=self.otra_delegacion.pk)      # ítems de Delegación A en Delegación B
        r = self.client.post(reverse('indicadores:metas'), datos)
        self.assertEqual(r.status_code, 400)
        self.assertFalse(MetaItem.objects.exists())

    def test_muestra_pestanas_de_cargos_y_los_items_de_su_delegacion(self):
        r = self.abrir(self.delegado, {'cargo': self.cargo.pk})
        self.assertContains(r, 'Plantilla del cargo · Cargo demo')
        self.assertContains(r, self.cargo.nombre)
        self.assertContains(r, self.otro_cargo.nombre)           # pestaña de otro cargo
        self.assertContains(r, self.item.nombre)
        self.assertContains(r, self.item2.nombre)
        self.assertNotContains(r, 'Visitas B')                    # ítem de otra delegación
        self.assertContains(r, f'name="peso_{self.item.pk}"')     # los valores se rellenan en la tabla
        self.assertContains(r, f'name="objetivo_{self.item.pk}"')

    def test_el_delegado_rellena_y_guarda_las_metas(self):
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('indicadores:metas'), self.datos(), follow=True)
        self.assertContains(r, 'class="swal swal-success"')
        self.assertContains(r, 'Metas de «Cargo demo» guardadas correctamente.')
        meta = MetaItem.objects.get(item=self.item, periodo=self.periodo)
        self.assertEqual((meta.peso, meta.objetivo), (60, 20))
        # se pueden volver a editar
        self.client.post(reverse('indicadores:metas'), self.datos(**{f'peso_{self.item.pk}': '70', f'peso_{self.item2.pk}': '30'}))
        self.assertEqual(MetaItem.objects.get(item=self.item, periodo=self.periodo).peso, 70)

    def test_ponderadores_que_no_suman_100_no_se_guardan(self):
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('indicadores:metas'), self.datos(**{f'peso_{self.item2.pk}': '30'}))
        self.assertContains(r, 'deben sumar exactamente 100', status_code=400)
        self.assertFalse(MetaItem.objects.exists())

    def test_item_a_medias_o_sin_valores(self):
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('indicadores:metas'), self.datos(**{f'objetivo_{self.item2.pk}': ''}))
        self.assertContains(r, 'Complete el ponderador y la meta', status_code=400)
        # un ítem sin ponderador ni meta queda fuera de la pauta
        solo = {'cargo': self.cargo.pk, 'periodo': self.periodo.pk, f'peso_{self.item.pk}': '100', f'objetivo_{self.item.pk}': '8'}
        self.assertEqual(self.client.post(reverse('indicadores:metas'), solo).status_code, 302)
        self.assertEqual(MetaItem.objects.count(), 1)
        # una meta existente no se puede vaciar
        r = self.client.post(reverse('indicadores:metas'), {'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(MetaItem.objects.count(), 1)

    def test_valores_invalidos(self):
        self.client.force_login(self.delegado)
        for malo in ('0', '101', '-5', 'abc', '2.5'):
            with self.subTest(peso=malo):
                r = self.client.post(reverse('indicadores:metas'), self.datos(**{f'peso_{self.item.pk}': malo}))
                self.assertEqual(r.status_code, 400)
        self.assertFalse(MetaItem.objects.exists())

    def test_periodo_cerrado_es_solo_lectura(self):
        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=4)
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        r = self.abrir(self.delegado, {'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertContains(r, 'período cerrado: solo lectura')
        self.assertNotContains(r, f'name="peso_{self.item.pk}"')
        self.assertNotContains(r, 'Guardar metas')
        self.client.force_login(self.delegado)
        r = self.client.post(reverse('indicadores:metas'), self.datos(**{f'peso_{self.item.pk}': '60'}))
        self.assertContains(r, 'período abierto', status_code=400)
        self.assertEqual(MetaItem.objects.get().peso, 100)

    def test_avance_y_cumplimiento_salen_de_las_evidencias_aprobadas(self):
        MetaItem.objects.create(item=self.item, periodo=self.periodo, peso=100, objetivo=4)
        # Desde T2a el avance del cargo cuenta solo actividades con asignación propia vigente.
        crear_asignacion(self.funcionario, self.item, objetivo=4)
        evidencia = self.crear_evidencia(self.crear_actividad())
        evidencia.aprobar(self.delegado)
        confirmar_puntaje(evidencia.actividad, self.delegado)
        self.crear_evidencia(self.crear_actividad())             # pendiente: no cuenta
        r = self.abrir(self.delegado, {'cargo': self.cargo.pk})
        fila = next(fila for fila in r.context['filas'] if fila['item'].pk == self.item.pk)
        self.assertEqual((fila['avance'], fila['pct'], fila['ponderado']), (1, 25, 25))

    def test_sin_periodo_abierto(self):
        Periodo.objects.update(abierto=False)
        r = self.abrir(self.delegado)
        self.assertContains(r, 'No hay un período abierto')

    def test_enlaces_del_menu(self):
        for usuario, enlaces in ((self.delegado, [('indicadores:metas', 'Ítems y Metas')]),
                                 (self.administrador, [('indicadores:metas', 'Ítems y Metas')])):
            self.client.force_login(usuario)
            pagina = EnlacesNavbar(self.client.get(reverse('cuentas:inicio'), follow=True).content.decode()).enlaces
            for nombre, etiqueta in enlaces:
                with self.subTest(rol=usuario.rol, enlace=etiqueta):
                    self.assertIn((reverse(nombre), etiqueta), pagina)
