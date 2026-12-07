"""Pantalla de asignaciones individuales (T3): una persona a la vez sobre la API pública.

La página muestra y ajusta la cantidad exigida y la ponderación propia de un funcionario,
mantiene los pesos de los ítems inactivos como fijos y ofrece la copia explícita de la
plantilla del período abierto. Las pruebas recorren solo HTTP y la base: afirman lo que el
usuario ve y lo que queda guardado, nunca estructuras internas de la vista.
"""
from html.parser import HTMLParser
from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import reverse

from indicadores.models import AsignacionMetaFuncionario, Periodo
from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from organizacion.tests.test_navegacion import EnlacesNavbar

URL = 'indicadores:metas'


class Campos(HTMLParser):
    """Los ``input`` con nombre del formulario, indexados por nombre, con su valor."""

    def __init__(self, html):
        super().__init__()
        self.campos = {}
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag != 'input':
            return
        datos = dict(attrs)
        if datos.get('name'):
            self.campos[datos['name']] = datos.get('value', '')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PantallaAsignacionesTests(BaseAsignaciones):
    def abrir(self, usuario, datos=None):
        self.client.force_login(usuario)
        return self.client.get(reverse(URL), datos or {})

    def formulario(self, funcionario, *, peso, objetivo, peso2, objetivo2, **extra):
        """Los campos del formulario de la persona, ya listos para un POST."""
        datos = {'accion': 'guardar_individual', 'funcionario': funcionario.pk, 'periodo': self.periodo.pk,
                 'cargo': self.cargo.pk,
                 f'peso_{self.item.pk}': peso, f'objetivo_{self.item.pk}': objetivo,
                 f'peso_{self.segundo_item.pk}': peso2,
                 f'objetivo_{self.segundo_item.pk}': objetivo2}
        datos.update(extra)
        return datos

    def filas(self, funcionario):
        return {a.item_id: (a.peso, a.objetivo) for a in AsignacionMetaFuncionario.objects.filter(
            funcionario=funcionario, periodo=self.periodo)}

    def instantanea(self):
        return list(AsignacionMetaFuncionario.objects.order_by('pk').values_list(
            'pk', 'funcionario_id', 'item_id', 'periodo_id', 'peso', 'objetivo'))

    def test_muestra_cantidades_y_ponderaciones_de_una_sola_persona(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        self.guardar(self.funcionario_2, {self.item.pk: (25, 4), self.segundo_item.pk: (75, 8)})

        pagina = self.abrir(self.delegado, {'funcionario': self.funcionario.pk})
        campos = Campos(pagina.content.decode()).campos
        self.assertEqual(campos['funcionario'], str(self.funcionario.pk))
        self.assertEqual(campos[f'peso_{self.item.pk}'], '60')
        self.assertEqual(campos[f'objetivo_{self.item.pk}'], '10')
        self.assertEqual(campos[f'peso_{self.segundo_item.pk}'], '40')
        self.assertEqual(campos[f'objetivo_{self.segundo_item.pk}'], '5')
        self.assertContains(pagina, self.item.nombre)
        self.assertContains(pagina, self.segundo_item.nombre)

        # Elegir otra persona cambia los valores: la tabla nunca mezcla dos funcionarios.
        campos = Campos(self.abrir(self.delegado, {'funcionario': self.funcionario_2.pk})
                        .content.decode()).campos
        self.assertEqual(campos['funcionario'], str(self.funcionario_2.pk))
        self.assertEqual(campos[f'peso_{self.item.pk}'], '25')
        self.assertEqual(campos[f'objetivo_{self.item.pk}'], '4')
        self.assertEqual(campos[f'peso_{self.segundo_item.pk}'], '75')
        self.assertEqual(campos[f'objetivo_{self.segundo_item.pk}'], '8')

    def test_los_pesos_de_items_inactivos_quedan_fijos_y_sin_campos(self):
        AsignacionMetaFuncionario.objects.create(
            funcionario=self.funcionario, item=self.item_inactivo, periodo=self.periodo,
            objetivo=3, peso=10)
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (30, 5)})

        pagina = self.abrir(self.delegado, {'funcionario': self.funcionario.pk})
        html = pagina.content.decode()
        self.assertIn(self.item_inactivo.nombre, html)
        self.assertIn('10%', html)                                  # ponderación guardada, fija
        self.assertNotIn(f'name="peso_{self.item_inactivo.pk}"', html)
        self.assertNotIn(f'name="objetivo_{self.item_inactivo.pk}"', html)

    def test_guardar_persiste_solo_a_esa_persona_y_dentro_del_alcance(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        self.guardar(self.funcionario_2, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        self.client.force_login(self.delegado)

        respuesta = self.client.post(reverse(URL), self.formulario(
            self.funcionario, peso='70', objetivo='12', peso2='30', objetivo2='5'))
        self.assertEqual(respuesta.status_code, 302)
        pagina = self.client.get(respuesta['Location'])
        self.assertContains(pagina, f'Asignaciones de {self.funcionario.get_full_name()} guardadas correctamente.')
        self.assertNotContains(pagina, 'bound method')
        self.assertEqual(self.filas(self.funcionario),
                         {self.item.pk: (70, 12), self.segundo_item.pk: (30, 5)})
        self.assertEqual(self.filas(self.funcionario_2),
                         {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})

        # Una persona de otra delegación no se puede tocar ni leer desde su alcance.
        antes = self.instantanea()
        respuesta = self.client.post(reverse(URL), self.formulario(
            self.funcionario_ajeno, peso='10', objetivo='1', peso2='90', objetivo2='1'))
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.instantanea(), antes)
        self.assertEqual(self.abrir(self.delegado, {'funcionario': self.funcionario_ajeno.pk})
                         .status_code, 403)

        # El Administrador guarda en la delegación que elige y no en otra.
        self.client.force_login(self.administrador)
        respuesta = self.client.post(reverse(URL), self.formulario(
            self.funcionario, peso='50', objetivo='9', peso2='50', objetivo2='9',
            delegacion=self.delegacion.pk))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.filas(self.funcionario),
                         {self.item.pk: (50, 9), self.segundo_item.pk: (50, 9)})

        antes = self.instantanea()
        respuesta = self.client.post(reverse(URL), self.formulario(
            self.funcionario, peso='10', objetivo='1', peso2='90', objetivo2='1',
            delegacion=self.otra_delegacion.pk))
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(self.instantanea(), antes)

    def test_funcionario_y_coordinador_no_acceden(self):
        self.assertEqual(self.client.get(reverse(URL)).status_code, 302)   # anónimo
        for usuario in (self.funcionario, self.coordinador):
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.abrir(usuario).status_code, 403)
        for usuario in (self.delegado, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.assertEqual(self.abrir(usuario).status_code, 200)

    def test_periodo_cerrado_es_solo_lectura_y_rechaza_escrituras(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        self.client.force_login(self.delegado)
        pagina = self.client.get(reverse(URL), {'funcionario': self.funcionario.pk,
                                                'periodo': self.periodo.pk})
        html = pagina.content.decode()
        self.assertContains(pagina, 'período cerrado: solo lectura')
        self.assertContains(pagina, '60%')                         # el valor guardado sigue visible
        self.assertFalse([nombre for nombre in Campos(html).campos if nombre.startswith('peso_')])
        self.assertNotContains(pagina, 'Guardar asignaciones')

        antes = self.instantanea()
        respuesta = self.client.post(reverse(URL), self.formulario(
            self.funcionario, peso='80', objetivo='12', peso2='20', objetivo2='5'))
        self.assertContains(respuesta, 'El período está cerrado',
                            status_code=400)
        self.assertEqual(self.instantanea(), antes)

    def test_copiar_plantilla_es_aditiva_e_idempotente(self):
        self.client.force_login(self.delegado)
        copiar = {'accion': 'copiar_faltantes', 'periodo': self.periodo.pk, 'funcionario': self.funcionario.pk}

        self.assertEqual(self.client.post(reverse(URL), copiar).status_code, 302)
        plantilla = {self.item.pk: (60, 10), self.segundo_item.pk: (30, 5),
                     self.item_inactivo.pk: (10, 3)}
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 6)   # 3 ítems × 2 personas
        self.assertEqual(self.filas(self.funcionario), plantilla)
        self.assertEqual(self.filas(self.funcionario_2), plantilla)
        self.assertFalse(AsignacionMetaFuncionario.objects.filter(funcionario=self.funcionario_ajeno).exists())

        # Un ajuste propio no se pierde al volver a copiar y no se duplican filas.
        self.guardar(self.funcionario, {self.item.pk: (70, 12), self.segundo_item.pk: (20, 5)})
        self.assertEqual(self.client.post(reverse(URL), copiar).status_code, 302)
        self.assertEqual(AsignacionMetaFuncionario.objects.count(), 6)
        self.assertEqual(self.filas(self.funcionario),
                         {self.item.pk: (70, 12), self.segundo_item.pk: (20, 5),
                          self.item_inactivo.pk: (10, 3)})

        # La copia explícita tampoco escribe en un período cerrado.
        Periodo.objects.filter(pk=self.periodo.pk).update(abierto=False)
        antes = self.instantanea()
        respuesta = self.client.post(reverse(URL), copiar)
        self.assertContains(respuesta, 'El período está cerrado',
                            status_code=400)
        self.assertEqual(self.instantanea(), antes)

    def test_suma_incorrecta_muestra_el_error_sin_cambiar_los_valores(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        self.client.force_login(self.delegado)
        antes = self.instantanea()
        for peso2, total in (('40', 110), ('20', 90)):
            with self.subTest(peso2=peso2):
                respuesta = self.client.post(reverse(URL), self.formulario(
                    self.funcionario, peso='70', objetivo='12', peso2=peso2, objetivo2='5'))
                self.assertContains(
                    respuesta,
                    f'Los ponderadores deben sumar exactamente 100 % (ahora suman {total} %).',
                    status_code=400)
                self.assertContains(respuesta, 'No se guardó', status_code=400)
                self.assertEqual(self.instantanea(), antes)
