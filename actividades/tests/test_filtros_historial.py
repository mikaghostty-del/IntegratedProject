"""Filtros del historial: decisiones históricas y alcance del Delegado."""
from datetime import date, datetime, timezone
from unittest.mock import patch

from django.test import override_settings

from indicadores.models import Item, Periodo
from organizacion.models import Cargo
from cuentas.validadores import Rol
from .base import crear_usuario, imagen_png
from .test_vistas import BaseVistas, url


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class FiltrosHistorialTests(BaseVistas):
    def setUp(self):
        self.propia = self.crear_actividad()
        self.ev = self.crear_evidencia(self.propia)
        with patch('django.utils.timezone.now', return_value=datetime(2027, 2, 1, tzinfo=timezone.utc)):
            self.ev.rechazar(self.delegado, 'Rechazo histórico')
            self.rechazo = self.ev.validaciones.get()
            self.ev.corregir(self.funcionario, imagen_png('corregida.png'))
            self.ev.aprobar(self.delegado)
        self.aprobacion = self.ev.validaciones.get(resultado='aprobada')
        self.par = self.crear_evidencia(self.crear_actividad(funcionario=self.companero))
        self.par.aprobar(self.delegado)
        self.otro_item = Item.objects.create(nombre='Otro ítem local', cargo=self.cargo,
                                             delegacion=self.delegacion)
        self.otro = self.crear_evidencia(self.crear_actividad(item=self.otro_item))
        self.otro.aprobar(self.delegado)
        self.ajena = self.evidencia_ajena()
        self.ajena.aprobar(self.delegado_ajeno)

    def abrir(self, **params):
        self.entrar(self.delegado)
        return self.client.get(url('historial_validaciones'), params)

    def ids(self, respuesta):
        return {r.pk for r in respuesta.context['registros']}

    def test_periodo_por_actividad_incluye_cerrado_no_por_fecha_decision(self):
        otro = Periodo.objects.create(nombre='Decisiones 2027', fecha_inicio=date(2027, 1, 1),
                                      fecha_fin=date(2027, 3, 31), abierto=False)
        self.periodo.abierto = False
        self.periodo.save()
        todos = self.abrir()
        self.assertEqual(todos.status_code, 200)
        self.assertEqual(todos.context['registros'].paginator.count, 4)
        respuesta = self.abrir(periodo=self.periodo.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.ids(respuesta), self.ids(todos))
        self.assertContains(respuesta, 'Período de actividad')
        self.assertEqual(respuesta.context['filtros']['periodo'].value(), str(self.periodo.pk))
        self.assertEqual(self.abrir(periodo=otro.pk).context['registros'].paginator.count, 0)

    def test_item_filtra_sin_perder_decisiones_del_mismo_codigo(self):
        respuesta = self.abrir(item=self.item.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.ids(respuesta), {self.rechazo.pk, self.aprobacion.pk,
                                              self.par.validaciones.get().pk})
        self.assertEqual(respuesta.context['filtros']['item'].value(), str(self.item.pk))

    def test_funcionario_filtra_y_conserva_busqueda_parcial(self):
        respuesta = self.abrir(funcionario=self.companero.pk, codigo='  act-  ')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.ids(respuesta), {self.par.validaciones.get().pk})
        self.assertContains(respuesta, 'value="ACT-"')
        self.assertEqual(respuesta.context['filtros']['funcionario'].value(), str(self.companero.pk))

    def test_resultado_es_historico_aunque_la_evidencia_este_aprobada(self):
        self.assertEqual(self.ev.estado, 'aprobada')
        respuesta = self.abrir(resultado='rechazada')
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.ids(respuesta), {self.rechazo.pk})
        self.assertContains(respuesta, 'Rechazo histórico')
        self.assertEqual(respuesta.context['filtros']['resultado'].value(), 'rechazada')
        aprobadas = self.abrir(resultado='aprobada')
        self.assertEqual(aprobadas.status_code, 200)
        self.assertEqual(aprobadas.context['registros'].paginator.count, 3)

    def test_combinacion_pagina20_conserva_filtros_y_limpia_todos(self):
        actividad = self.crear_actividad()
        ev = self.crear_evidencia(actividad)
        for n in range(21):
            ev.rechazar(self.delegado, f'Motivo {n}')
            if n < 20:
                ev.corregir(self.funcionario, imagen_png(f'foto{n}.png'))
        params = dict(codigo=actividad.codigo[-6:], periodo=self.periodo.pk,
                      item=self.item.pk, cargo=self.cargo.pk, funcionario=self.funcionario.pk, resultado='rechazada')
        paginas = [self.abrir(**params, pagina=n) for n in (1, 2)]
        for respuesta, cantidad in zip(paginas, (20, 1)):
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.context['registros'].paginator.count, 21)
            self.assertEqual(len(respuesta.context['registros']), cantidad)
            for campo, valor in params.items():
                self.assertContains(respuesta, f'{campo}={valor}')
            self.assertContains(respuesta, f'href="{url("historial_validaciones")}">Limpiar filtros</a>')
        self.assertFalse(self.ids(paginas[0]) & self.ids(paginas[1]))
        self.assertEqual(len(self.ids(paginas[0]) | self.ids(paginas[1])), 21)
        vacia = self.abrir(**(params | {'resultado': 'aprobada'}))
        self.assertEqual(vacia.status_code, 200)
        self.assertEqual(vacia.context['registros'].paginator.count, 0)
        self.assertContains(vacia, 'No hay registros que coincidan con estos filtros.')

    def test_opciones_acotadas_invalidos400_y_no_fallback_ni_cambios(self):
        antes = self.abrir()
        esperados = self.ids(antes)
        html = antes.content.decode()
        for campo, ajeno in (('item', self.item_otra_delegacion.pk),
                              ('funcionario', self.funcionario_b.pk)):
            opciones = html.split(f'name="{campo}"', 1)[1].split('</select>', 1)[0]
            self.assertNotIn(f'value="{ajeno}"', opciones)
        for params in ({'item': self.item_otra_delegacion.pk},
                       {'funcionario': self.funcionario_b.pk}, {'periodo': 'inexistente'},
                       {'item': 'inexistente'}, {'funcionario': 'inexistente'},
                       {'resultado': 'pendiente'}):
            respuesta = self.abrir(**params)
            self.assertEqual(respuesta.status_code, 400)
            self.assertEqual(respuesta.context['registros'].paginator.count, 0)
            self.assertTrue(respuesta.context['filtros'].errors)
            self.assertNotContains(respuesta, self.ajena.actividad.codigo, status_code=400)
            self.assertNotContains(respuesta, 'Visitas B', status_code=400)
        self.assertEqual(self.ids(self.abrir()), esperados)

    def duplicados(self):
        persona = crear_usuario('otro-cargo-local@example.test', Rol.FUNCIONARIO,
                                self.delegacion, self.otro_cargo)
        otro = Item.objects.create(nombre=self.item.nombre, cargo=self.otro_cargo,
                                   delegacion=self.delegacion)
        copia = Item.objects.create(nombre=self.item.nombre, cargo=self.cargo,
                                    delegacion=self.delegacion)
        ev_otro = self.crear_evidencia(self.crear_actividad(funcionario=persona, item=otro))
        ev_copia = self.crear_evidencia(self.crear_actividad(item=copia))
        ev_otro.aprobar(self.delegado)
        ev_copia.aprobar(self.delegado)
        return persona, otro, copia, ev_otro, ev_copia

    def test_items_repetidos_distinguen_cargo_e_id_sin_renombrar_modelo(self):
        _, otro, copia, _, _ = self.duplicados()
        respuesta = self.abrir()
        self.assertEqual(respuesta.status_code, 200)
        for item in (self.item, otro, copia):
            self.assertContains(respuesta, f'{item.nombre} — {item.cargo.nombre} · ID {item.pk}')
        self.assertEqual(str(self.item), self.item.nombre)

    def test_cargo_del_item_no_cargo_actual_combina_y_conserva_seleccion(self):
        persona, otro, _, ev_otro, ev_copia = self.duplicados()
        self.funcionario.cargo = self.otro_cargo
        self.funcionario.save(update_fields=['cargo'])
        respuesta = self.abrir(cargo=self.cargo.pk)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.ids(respuesta), {self.rechazo.pk, self.aprobacion.pk,
                         self.par.validaciones.get().pk, self.otro.validaciones.get().pk,
                         ev_copia.validaciones.get().pk})
        params = dict(cargo=self.otro_cargo.pk, item=otro.pk, funcionario=persona.pk,
                      periodo=self.periodo.pk, resultado='aprobada', codigo=ev_otro.actividad.codigo[-6:])
        filtrada = self.abrir(**params)
        self.assertEqual(filtrada.status_code, 200)
        self.assertEqual(self.ids(filtrada), {ev_otro.validaciones.get().pk})
        self.assertEqual(filtrada.context['filtros']['cargo'].value(), str(self.otro_cargo.pk))
        incompatible = self.abrir(cargo=self.otro_cargo.pk, item=self.item.pk)
        self.assertEqual(incompatible.status_code, 200)
        self.assertEqual(incompatible.context['registros'].paginator.count, 0)

    def test_cargo_solo_opciones_del_historial_local_y_forjados400(self):
        extranjero = Cargo.objects.create(nombre='Cargo ajeno centinela')
        persona = crear_usuario('cargo-ajeno@example.test', Rol.FUNCIONARIO,
                                self.otra_delegacion, extranjero)
        item = Item.objects.create(nombre='Ítem ajeno centinela', cargo=extranjero,
                                   delegacion=self.otra_delegacion)
        self.crear_evidencia(self.crear_actividad(funcionario=persona, item=item)).aprobar(self.delegado_ajeno)
        antes = self.abrir()
        opciones = antes.content.decode().split('name="cargo"', 1)[1].split('</select>', 1)[0]
        self.assertNotIn(f'value="{extranjero.pk}"', opciones)
        self.assertNotContains(antes, 'Cargo ajeno centinela')
        for valor in (extranjero.pk, 'inexistente', '0', '-1'):
            respuesta = self.abrir(cargo=valor)
            self.assertEqual(respuesta.status_code, 400)
            self.assertEqual(respuesta.context['registros'].paginator.count, 0)
            self.assertTrue(respuesta.context['filtros'].errors)
            self.assertNotContains(respuesta, 'Cargo ajeno centinela', status_code=400)
        self.assertEqual(self.ids(self.abrir()), self.ids(antes))
