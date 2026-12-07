"""Una sola bandeja pública para revisar y seguir actividades."""
from datetime import date
from html.parser import HTMLParser

from django.urls import reverse

from .base import BaseActividades, crear_usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo


class EnlacesRevision(HTMLParser):
    def __init__(self, contenido):
        super().__init__()
        self.actividades = []
        self.feed(contenido)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'a' and 'revision-item' in attrs.get('class', '').split():
            self.actividades.append(attrs['href'])


class RevisionUnificadaTests(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.url = reverse('actividades:cola_validacion')

    def enlaces(self, respuesta):
        self.assertEqual(respuesta.status_code, 200)
        return EnlacesRevision(respuesta.content.decode()).actividades

    def test_una_entrada_por_actividad_sin_listados_paralelos(self):
        pendiente = self.crear_actividad()
        self.crear_evidencia(pendiente)
        puntaje = self.crear_actividad()
        self.crear_evidencia(puntaje).aprobar(self.delegado)
        respuesta = self.client.get(self.url)
        enlaces = self.enlaces(respuesta)
        self.assertEqual(len(enlaces), 2)
        for actividad in (pendiente, puntaje):
            self.assertEqual(sum(f'actividad={actividad.pk}&' in enlace for enlace in enlaces), 1)
        self.assertNotContains(respuesta, '<h2>Evidencias pendientes</h2>')
        self.assertNotContains(respuesta, 'Se muestran hasta 20.')
        self.assertContains(respuesta, 'Revisar evidencia')
        self.assertContains(respuesta, 'Decidir puntaje')

    def test_filtros_separan_evidencia_puntaje_seguimiento_y_cerrados(self):
        evidencia = self.crear_actividad()
        self.crear_evidencia(evidencia)
        puntaje = self.crear_actividad()
        self.crear_evidencia(puntaje).aprobar(self.delegado)
        seguimiento = self.crear_actividad(asignada_por=self.delegado)
        correccion = self.crear_actividad()
        self.crear_evidencia(correccion).aprobar(self.delegado)
        self.assertEqual(self.client.post(reverse('actividades:solicitar_correccion', args=[correccion.pk]),
            {'revision': 1, 'motivo': 'Aclarar visita'}).status_code, 302)
        periodo_cerrado = Periodo.objects.create(nombre='Cerrado', fecha_inicio=date(2026, 1, 1),
            fecha_fin=date(2026, 3, 31), abierto=True)
        cerrado = self.crear_actividad(fecha=date(2026, 2, 1))
        self.crear_evidencia(cerrado)
        periodo_cerrado.abierto = False
        periodo_cerrado.save()
        otro = crear_usuario('revision.ajena@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        self.crear_evidencia(self.crear_actividad(funcionario=otro, item=self.item_otra_delegacion,
            descripcion='No revelar actividad ajena'))
        for estado, actividades in [('evidencia', [evidencia]), ('puntaje', [puntaje]),
                                      ('seguimiento', [seguimiento, correccion]), ('cerrado', [cerrado])]:
            with self.subTest(estado=estado):
                respuesta = self.client.get(self.url, {'estado': estado})
                enlaces = self.enlaces(respuesta)
                self.assertEqual(len(enlaces), len(actividades))
                for actividad in actividades:
                    self.assertTrue(any(f'actividad={actividad.pk}&' in enlace for enlace in enlaces))
                self.assertNotContains(respuesta, 'No revelar actividad ajena')
        detalle = self.client.get(self.url, {'actividad': cerrado.pk, 'estado': 'cerrado'})
        self.assertContains(detalle, 'Período cerrado: solo consulta')
        self.assertNotContains(detalle, 'name="accion"')
        self.assertNotContains(detalle, 'name="puntuar"')

    def test_todos_los_pendientes_son_accesibles_con_paginacion_y_filtro(self):
        for _ in range(23):
            self.crear_evidencia(self.crear_actividad()).aprobar(self.delegado)
        primera = self.client.get(self.url, {'estado': 'puntaje'})
        segunda = self.client.get(self.url, {'estado': 'puntaje', 'pagina': 2})
        self.assertEqual(len(self.enlaces(primera)), 20)
        self.assertEqual(len(self.enlaces(segunda)), 3)
        self.assertContains(primera, 'estado=puntaje&amp;pagina=2')
        seleccion = self.enlaces(segunda)[0]
        self.assertIn('estado=puntaje', seleccion)
        self.assertIn('pagina=2', seleccion)
        detalle = self.client.get(self.url + seleccion)
        self.assertContains(detalle, 'name="puntuar"', count=2)
        self.assertEqual(self.enlaces(detalle), self.enlaces(segunda))

    def test_conserva_orden_por_antiguedad_de_la_decision_no_fecha_de_actividad(self):
        antigua = self.crear_actividad(fecha=date(2026, 10, 1))
        reciente = self.crear_actividad(fecha=date(2026, 10, 20))
        self.crear_evidencia(reciente).aprobar(self.delegado)
        self.crear_evidencia(antigua).aprobar(self.delegado)
        enlaces = self.enlaces(self.client.get(self.url, {'estado': 'puntaje'}))
        self.assertIn(f'actividad={reciente.pk}&', enlaces[0])
        self.assertIn(f'actividad={antigua.pk}&', enlaces[1])

    def test_menu_usa_revision_y_conserva_destino(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, '<span class="delegado-label">Revisión</span>', html=True)
        self.assertNotContains(respuesta, 'Validación / Evidencias')
        self.assertContains(respuesta, f'href="{self.url}"')
