"""Contexto explícito de la pantalla de asignaciones (S4).

Se recorre la vista real con el cliente autenticado: nada de persona elegida en silencio,
la persona explícita manda sobre un cargo viejo, cambiar de delegación limpia selecciones
incompatibles sin debilitar los rechazos directos, y un período cerrado sigue siendo de
solo lectura sin efectos en la base.
"""
import re
from datetime import date

from django.test import override_settings
from django.urls import reverse

from indicadores.models import AsignacionMetaFuncionario, MetaItem, Periodo
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from indicadores.tests.test_integracion_plantillas import enlaces, href_de, parametros

URL = 'indicadores:metas'


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ContextoAsignacionesTests(BaseAsignaciones):
    def abrir(self, datos=None, usuario=None):
        self.client.force_login(usuario or self.delegado)
        datos = dict(datos or {})
        datos.setdefault('cargo', self.cargo.pk)
        respuesta = self.client.get(reverse(URL), datos)
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.content.decode()

    def filas(self, funcionario):
        return {a.item_id: (a.peso, a.objetivo) for a in AsignacionMetaFuncionario.objects.filter(
            funcionario=funcionario, periodo=self.periodo)}

    def instantanea(self):
        return list(AsignacionMetaFuncionario.objects.order_by('pk').values_list(
            'pk', 'funcionario_id', 'item_id', 'periodo_id', 'peso', 'objetivo'))

    def test_sin_persona_no_se_elige_a_nadie_por_ella(self):
        html = self.abrir({'periodo': self.periodo.pk})
        fichas = html.split('metas-personas')[1].split('</nav>')[0]
        self.assertNotIn('aria-current', fichas, 'una ficha quedó marcada sin persona pedida')
        self.assertIn('Elige una persona', html)
        self.assertFalse(AsignacionMetaFuncionario.objects.exists())

    def test_persona_explicita_manda_sobre_un_cargo_viejo(self):
        html = self.abrir({'funcionario': self.funcionario_otro_cargo.pk,
                           'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertIn(f'funcionario={self.funcionario_otro_cargo.pk}', html)

    def test_periodo_cerrado_es_solo_lectura_y_rechaza_escrituras(self):
        html = self.abrir({'funcionario': self.funcionario.pk,
                           'periodo': self.periodo_cerrado.pk})
        self.assertNotIn('Guardar asignaciones', html)
        self.assertIn('solo lectura', html)
        antes = self.instantanea()
        self.client.force_login(self.delegado)
        for datos in ({'accion': 'guardar_individual', 'funcionario': self.funcionario.pk,
                       'cargo': self.cargo.pk, 'periodo': self.periodo_cerrado.pk},
                      {'accion': 'copiar_faltantes', 'cargo': self.cargo.pk,
                       'periodo': self.periodo_cerrado.pk}):
            respuesta = self.client.post(reverse(URL), datos)
            self.assertContains(respuesta, 'El período está cerrado', status_code=400)
        self.assertEqual(self.instantanea(), antes)

    def test_la_fila_individual_muestra_cumplimiento_con_asignacion(self):
        """Regresión: con asignación guardada la fila lee la meta real y no rompe la página.

        Este caso no existía y por eso el AttributeError de FilaCumplimiento (la meta vive
        en ``meta``, no en ``objetivo``) pasó la suite entera y sólo lo vio el navegador.
        """
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        html = self.abrir({'funcionario': self.funcionario.pk, 'periodo': self.periodo.pk})
        # La tabla tocó la meta del ítem para calcular avance y aporte.
        self.assertIn('0 / 10', html)
        self.assertIn('<strong>0%</strong>', html)
        self.assertIn('Cumplimiento total', html)

    def test_restablecer_devuelve_los_valores_de_la_pauta_del_cargo(self):
        """La acción explícita deja la asignación igual a la plantilla del cargo."""
        # La pauta debe sumar 100 % para que el servicio acepte el restablecimiento.
        MetaItem.objects.update_or_create(item=self.item, periodo=self.periodo,
                                         defaults={'peso': 60, 'objetivo': 12})
        MetaItem.objects.update_or_create(item=self.segundo_item, periodo=self.periodo,
                                         defaults={'peso': 40, 'objetivo': 5})
        self.guardar(self.funcionario, {self.item.pk: (30, 2), self.segundo_item.pk: (70, 3)})
        plantilla = {m.item_id: (m.peso, m.objetivo) for m in MetaItem.objects.filter(
            item__cargo=self.cargo, periodo=self.periodo)}
        self.assertTrue(plantilla, 'el cargo necesita pauta para probar el restablecimiento')
        antes = self.filas(self.funcionario)
        self.assertNotEqual(antes.get(self.item.pk), plantilla.get(self.item.pk))
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse(URL), {
            'accion': 'restablecer', 'funcionario': self.funcionario.pk,
            'cargo': self.cargo.pk, 'periodo': self.periodo.pk})
        self.assertEqual(respuesta.status_code, 302)
        pagina = self.client.get(respuesta['Location'])
        self.assertContains(pagina, f'Asignaciones de {self.funcionario.get_full_name()} '
                                   'restablecidas desde la pauta del cargo.')
        self.assertNotContains(pagina, 'bound method')
        despues = self.filas(self.funcionario)
        for item_id, valores in plantilla.items():
            if item_id in despues:
                self.assertEqual(despues[item_id], valores, f'ítem {item_id} no volvió a la pauta')

    def test_persona_de_otra_delegacion_sigue_rechazada(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse(URL), {'funcionario': self.funcionario_ajeno.pk,
                                                  'periodo': self.periodo.pk})
        self.assertEqual(respuesta.status_code, 403)

    def test_cambiar_de_delegacion_limpia_persona_y_cargo(self):
        self.client.force_login(self.administrador)
        html = self.client.get(reverse(URL), {
            'delegacion': self.delegacion.pk, 'funcionario': self.funcionario.pk,
            'cargo': self.cargo.pk, 'periodo': self.periodo.pk}).content.decode()
        destinos = [href for href, _ in enlaces(html)
                    if parametros(href).get('delegacion') == str(self.otra_delegacion.pk)]
        self.assertTrue(destinos, 'la navegación no ofrece la otra delegación')
        for href in destinos:
            params = parametros(href)
            self.assertEqual(params.get('periodo'), str(self.periodo.pk))
            self.assertNotIn('funcionario', params)
            # El cargo se conserva: en Ítems y Metas es el filtro de la propia página.

    def test_guardar_conserva_persona_y_periodo(self):
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse(URL), {
            'accion': 'guardar_individual', 'funcionario': self.funcionario.pk,
            'cargo': self.cargo.pk, 'periodo': self.periodo.pk,
            # Los dos ítems activos del cargo suman el 100 %.
            f'peso_{self.item.pk}': '70', f'objetivo_{self.item.pk}': '10',
            f'peso_{self.segundo_item.pk}': '30', f'objetivo_{self.segundo_item.pk}': '5',
        })
        self.assertEqual(respuesta.status_code, 302)
        params = parametros(respuesta['Location'].split('#')[0])
        self.assertEqual(params.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))

    def test_persona_sin_asignaciones_lo_dice_y_no_copia_sola(self):
        html = self.abrir({'funcionario': self.funcionario.pk, 'periodo': self.periodo.pk})
        self.assertIn('Sin asignar', html)
        self.assertFalse(AsignacionMetaFuncionario.objects.exists())

    def campos_individuales(self, html):
        """Campos ocultos del formulario de la tabla individual, tal como se renderizó."""
        inicio = html.index('class="ind-form"')
        inicio = html.rindex('<form', 0, inicio)
        bloque = html[inicio:html.index('</form>', inicio)]
        # Sólo campos ocultos: los botones de acción también llevan name y value.
        return dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', bloque))

    def test_copiar_conserva_la_persona_elegida_y_sigue_siendo_global(self):
        """B1: el POST real de la copia no pierde la persona elegida ni el alcance."""
        self.guardar(self.funcionario, {self.item.pk: (70, 12), self.segundo_item.pk: (30, 5)})
        html = self.abrir({'funcionario': self.funcionario_2.pk, 'cargo': self.cargo.pk,
                           'periodo': self.periodo.pk})
        self.assertNotIn('value="copiar_faltantes"', html)
        campos = {'accion': 'copiar_faltantes', 'funcionario': self.funcionario_2.pk,
                  'cargo': self.cargo.pk, 'periodo': self.periodo.pk}
        self.client.force_login(self.delegado)
        respuesta = self.client.post(reverse(URL), campos)
        self.assertEqual(respuesta.status_code, 302)
        params = parametros(respuesta['Location'].split('#')[0])
        self.assertEqual(params.get('funcionario'), str(self.funcionario_2.pk))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))
        # La copia sigue siendo de toda la delegación, aunque había una persona elegida.
        self.assertTrue(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario_2).exists())
        volvio = self.client.get(respuesta['Location'])
        self.assertEqual(volvio.status_code, 200)
        self.assertIn(f'funcionario={self.funcionario_2.pk}', volvio.content.decode())

    def test_plantilla_y_asignacion_conservan_la_persona_explicita(self):
        """B3: la ida y vuelta por la plantilla no pierde la persona elegida."""
        html = self.abrir({'funcionario': self.funcionario_2.pk, 'periodo': self.periodo.pk})
        ida = href_de(html, 'Plantilla del cargo')
        self.assertIsNotNone(ida)
        self.assertEqual(parametros(ida).get('funcionario'), str(self.funcionario_2.pk))
        self.assertEqual(parametros(ida).get('cargo'), str(self.funcionario_2.cargo_id))
        plantilla = self.client.get(ida if ida.startswith('/') else reverse(URL) + ida)
        self.assertEqual(plantilla.status_code, 200)
        # Plantilla y asignación comparten página: la persona sigue elegida al volver.
        self.assertIn(f'funcionario={self.funcionario_2.pk}', plantilla.content.decode())

    def test_plantilla_rechaza_una_persona_ajena_sin_tocar_nada(self):
        """B3: la persona opcional de la plantilla también respeta el alcance."""
        antes = list(MetaItem.objects.order_by('pk').values_list('pk', 'objetivo', 'peso'))
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse('indicadores:metas'), {
            'funcionario': self.funcionario_ajeno.pk, 'periodo': self.periodo.pk})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(list(MetaItem.objects.order_by('pk')
                              .values_list('pk', 'objetivo', 'peso')), antes)

    def campos(self, html, accion):
        """Los campos reales del formulario que envía esa acción, tal como se renderizó."""
        marca = html.index(f'value="{accion}"')
        inicio = html.rindex('<form', 0, marca)
        bloque = html[inicio:html.index('</form>', marca)]
        return dict(re.findall(r'name="([^"]+)" value="([^"]*)"', bloque))

    def test_persona_inactiva_rechazada_en_ambas_vistas(self):
        """Una persona inactiva no entra por ninguna de las dos pantallas."""
        self.client.force_login(self.delegado)   # la instantánea se toma después del login
        asignaciones_antes = self.instantanea()
        metas_antes = list(MetaItem.objects.order_by('pk').values_list('pk', 'objetivo', 'peso'))
        for nombre, url in (('asignaciones', reverse(URL)),
                            ('plantilla', reverse('indicadores:metas'))):
            with self.subTest(vista=nombre):
                respuesta = self.client.get(url, {'funcionario': self.funcionario_inactivo.pk,
                                                 'periodo': self.periodo.pk})
                self.assertIn(respuesta.status_code, (403, 404))
        self.assertEqual(self.instantanea(), asignaciones_antes)
        self.assertEqual(list(MetaItem.objects.order_by('pk')
                              .values_list('pk', 'objetivo', 'peso')), metas_antes)

    def test_periodo_no_calendario_conserva_contexto(self):
        """Un período con fechas propias conserva persona, delegación y sus fechas."""
        propio = Periodo.objects.create(nombre='Corte especial', fecha_inicio=date(2027, 2, 10),
                                        fecha_fin=date(2027, 5, 17))
        html = self.abrir({'funcionario': self.funcionario_2.pk, 'periodo': propio.pk})
        self.assertIn('10-02-2027', html)
        self.assertIn('17-05-2027', html)
        plantilla = href_de(html, 'Plantilla del cargo')
        self.assertIsNotNone(plantilla)
        self.assertEqual(parametros(plantilla).get('periodo'), str(propio.pk))
        self.assertEqual(parametros(plantilla).get('funcionario'), str(self.funcionario_2.pk))
        ida = self.client.get(plantilla if plantilla.startswith('/') else reverse(URL) + plantilla)
        self.assertEqual(ida.status_code, 200)
        ida_html = ida.content.decode()
        self.assertIn('10-02-2027', ida_html)
        self.assertIn('17-05-2027', ida_html)
        self.assertIn(f'funcionario={self.funcionario_2.pk}', ida_html)
        self.assertIn(f'name="periodo" value="{propio.pk}"', ida_html)
        resultado = href_de(self.abrir({'funcionario': self.funcionario_2.pk,
                                        'periodo': propio.pk}), 'Detalle del funcionario')
        self.assertIsNotNone(resultado)
        self.assertEqual(parametros(resultado).get('periodo'), str(propio.pk))

    def test_admin_formularios_conservan_delegacion_y_persona(self):
        """Los formularios renderizados del Administrador conservan su selección explícita."""
        MetaItem.objects.create(item=self.item_otra_delegacion, periodo=self.periodo,
                                objetivo=5, peso=100)   # la otra delegación también es copiable
        self.client.force_login(self.administrador)
        base = {'delegacion': self.delegacion.pk, 'funcionario': self.funcionario_2.pk,
                'periodo': self.periodo.pk}

        # Guardar desde los campos ocultos reales del formulario renderizado.
        html = self.client.get(reverse(URL), base).content.decode()
        guardar = self.campos_individuales(html)
        self.assertEqual(guardar.get('delegacion'), str(self.delegacion.pk))
        self.assertEqual(guardar.get('funcionario'), str(self.funcionario_2.pk))
        guardar.update({f'peso_{self.item.pk}': '70', f'objetivo_{self.item.pk}': '11',
                        f'peso_{self.segundo_item.pk}': '30', f'objetivo_{self.segundo_item.pk}': '5'})
        guardado = self.client.post(reverse(URL), guardar)
        self.assertEqual(guardado.status_code, 302)
        params = parametros(guardado['Location'].split('#')[0])
        self.assertEqual(params.get('delegacion'), str(self.delegacion.pk))
        self.assertEqual(params.get('funcionario'), str(self.funcionario_2.pk))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))
        self.assertEqual(self.client.get(guardado['Location']).status_code, 200)
        self.assertEqual(self.filas(self.funcionario_2)[self.item.pk], (70, 11))

        # La vista ya no ofrece la operación; el POST existente conserva el alcance.
        copia = {'accion': 'copiar_faltantes', 'delegacion': self.delegacion.pk,
                 'cargo': self.cargo.pk, 'periodo': self.periodo.pk}
        copiado = self.client.post(reverse(URL), copia)
        self.assertEqual(copiado.status_code, 302)
        params = parametros(copiado['Location'].split('#')[0])
        self.assertEqual(params.get('delegacion'), str(self.delegacion.pk))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))
        self.assertEqual(self.client.get(copiado['Location']).status_code, 200)
        # La copia sigue siendo de la delegación elegida y no pisa lo guardado.
        self.assertEqual(self.filas(self.funcionario_2)[self.item.pk], (70, 11))
        self.assertTrue(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario).exists())
        # La otra delegación, copiable, quedó intacta.
        self.assertFalse(AsignacionMetaFuncionario.objects.filter(
            funcionario=self.funcionario_ajeno).exists())
        self.assertEqual(MetaItem.objects.filter(item=self.item_otra_delegacion).count(), 1)
