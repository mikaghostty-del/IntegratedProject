"""Estructura pública del registro guiado, sin depender del almacenamiento interno."""
from datetime import timedelta
from html.parser import HTMLParser
from unittest.mock import patch

from ..cupos import resumen_cupo_diario
from .base import HOY
from .test_vistas import BaseVistas, url


class Marcado(HTMLParser):
    def __init__(self, contenido):
        super().__init__()
        self.nodos = []
        self.feed(contenido)

    def handle_starttag(self, tag, attrs):
        self.nodos.append((tag, dict(attrs)))

    def por_id(self, identificador):
        return next(attrs for _, attrs in self.nodos if attrs.get('id') == identificador)


class IngresoDiseno(BaseVistas):
    def setUp(self):
        self.entrar(self.funcionario)
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def test_fecha_servidor_formulario_y_guia_accesible(self):
        otro_hoy = HOY + timedelta(days=1)
        with patch('django.utils.timezone.localdate', return_value=otro_hoy):
            respuesta = self.client.get(url('registrar'))
        html = Marcado(respuesta.content.decode())
        self.assertEqual(html.por_id('ingreso-form')['data-hoy'], otro_hoy.isoformat())
        self.assertEqual(html.por_id('ingreso-form')['enctype'], 'multipart/form-data')
        # S7: la tarjeta de destino se retiró comienzo; solo fecha, botones y pie.
        self.assertTrue(all('ingreso-destino' not in (a.get('id') or '')
                            for _, a in html.nodos),
                        'La tarjeta de destino todavía existe.')
        # S7: calendario nativo previo con el mínimo semanal y la fecha de hoy.
        fecha = html.por_id('id_fecha')
        self.assertEqual(fecha['name'], 'fecha')
        self.assertEqual(fecha['type'], 'date')
        self.assertEqual(fecha['min'], '2026-10-12')
        self.assertEqual(fecha['value'], otro_hoy.isoformat())
        self.assertNotIn('required', html.por_id('id_foto'))
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')
        for texto in ('Obligatorio', 'Opcional', 'JPG, PNG o WEBP, hasta 5 MB',
                      'revisión del delegado', 'Guardar actividad', 'Guardar e ingresar al Tubo'):
            self.assertContains(respuesta, texto)
        acciones = [a['value'] for t, a in html.nodos if t == 'button' and a.get('name') == 'accion_guardado']
        self.assertEqual(acciones, ['guardar', 'tubo'])
        for campo in ('dependencia', 'territorio', 'origen', 'area_persona'):
            self.assertNotIn('disabled', html.por_id('id_' + campo))

    def test_contacto_necesita_nombre_y_telefono_para_puntuar(self):
        """S9: junto a contacto y evidencia queda explícito el requisito doble."""
        respuesta = self.client.get(url('registrar'))
        contenido = respuesta.content.decode()
        self.assertEqual(contenido.count('nombre y el teléfono del contacto'), 2,
                         'El requisito de contacto completo debe estar junto al contacto y a la evidencia.')
        self.assertContains(respuesta, 'excluida del puntaje')
        self.assertContains(respuesta, 'evidencia aprobada puntúa')

    def test_textos_divididos_por_tema_y_sin_repeticion(self):
        """T5, S5: cabecera corta, temas separados y metas explicadas una vez."""
        respuesta = self.client.get(url('registrar'))
        self.assertContains(respuesta, 'Registra una actividad realizada o ingresa una solicitud en')
        self.assertContains(respuesta, 'El Tubo')
        self.assertNotContains(respuesta, 'La fecha define el destino: actividad realizada o solicitud futura')
        self.assertNotContains(respuesta, 'requiere además una decisión de puntaje')
        # Leyendas por tema, sin la junta de vecinos en el selector nuevo (S5).
        self.assertContains(respuesta, 'Fecha, ítem y descripción')
        self.assertContains(respuesta, 'Datos de la solicitud')
        self.assertNotContains(respuesta, 'Fecha, horario y descripción')
        self.assertNotContains(respuesta, 'Vínculo comunal y contacto')
        contenido = respuesta.content.decode()
        self.assertNotContains(respuesta, 'name="junta_vecinos"')
        # S7: ni el título eliminado por el usuario ni la tarjeta de destino.
        self.assertNotContains(respuesta, 'Se registrará con código automático')
        self.assertNotContains(respuesta, 'La fecha define el destino')
        # Cupo restante y cuento de solicitudes; puntaje solo en el resumen.
        self.assertContains(respuesta, 'Cupo diario')
        self.assertContains(respuesta, 'Las solicitudes también')
        self.assertEqual(contenido.count('a las metas'), 1,
                         'La regla de metas debe explicarse una sola vez.')

    def test_error_futuro_conserva_datos_y_enlaza_contacto(self):
        respuesta = self.client.post(url('registrar'), self.datos(
            fecha=(HOY + timedelta(days=1)).isoformat(), foto='', contacto='',
            descripcion='Visita comunitaria pendiente', territorio='Sector ficticio',
            accion_guardado='tubo'))
        self.assertEqual(respuesta.status_code, 200)
        html = Marcado(respuesta.content.decode())
        self.assertEqual(html.por_id('ingreso-form')['data-hoy'], HOY.isoformat())
        self.assertEqual(html.por_id('id_contacto')['aria-invalid'], 'true')
        self.assertContains(respuesta, 'href="#id_contacto"')
        self.assertContains(respuesta, 'Visita comunitaria pendiente')
        self.assertEqual(html.por_id('id_territorio')['value'], 'Sector ficticio')
        self.assertContains(respuesta, 'Obligatorio para una solicitud futura')
        self.assertContains(respuesta, 'id="ingreso-errores"')
        # Las listas públicas siguen vacías tras el rechazo.
        self.assertNotContains(self.client.get(url('mis_actividades')), 'Visita comunitaria pendiente')
        from django.urls import reverse
        self.assertNotContains(self.client.get(reverse('agenda:tubo')),
                               'Visita comunitaria pendiente')

    def test_diseno_stitch_tarjetas_resumen_cupo_e_iconos_locales(self):
        """Diseño Stitch (T4, S4): tres tarjetas, resumen real y cupo en vivo."""
        cupo = resumen_cupo_diario(self.funcionario.pk)
        respuesta = self.client.get(url('registrar'))
        self.assertEqual(respuesta.status_code, 200)
        html = Marcado(respuesta.content.decode())
        # Cabecera: migaja a Mis actividades y píldora del cupo real del día.
        self.assertContains(respuesta, 'aria-current="page"')
        self.assertContains(respuesta, 'ingreso-miga')
        self.assertRegex(respuesta.content.decode(), r'href="[^"]*/actividades/mis/"')
        self.assertContains(respuesta, 'Cupo diario')
        self.assertContains(
            respuesta,
            f"{cupo['restantes']} de {cupo['limite']} disponibles",
            msg_prefix='La píldora no muestra el cálculo real de resumen_cupo_diario: ')
        # Tres tarjetas numeradas con los títulos definidos.
        self.assertContains(respuesta, 'Fecha, ítem y descripción')
        self.assertContains(respuesta, 'Datos de la solicitud')
        self.assertContains(respuesta, 'Evidencia fotográfica')
        tarjetas = [a for t, a in html.nodos if t == 'fieldset' and 'ingreso-tarjeta' in (a.get('class') or '')]
        self.assertEqual(len(tarjetas), 3, 'No son exactamente tres tarjetas.')
        for numero in (1, 2, 3):
            self.assertTrue(any(a.get('data-insignia') == str(numero) for _, a in html.nodos),
                            f'Falta la insignia numerada {numero}.')
        # Fecha e ítem lado a lado; descripción y acción a lo ancho.
        self.assertEqual([t for t, a in html.nodos if a.get('class') == 'ingreso-par'].count('div'), 2,
                         'Debe haber un par lado a lado en las tarjetas 1 y 2.')
        anchos = [a for t, a in html.nodos if 'ingreso-ancho' in (a.get('class') or '')]
        self.assertGreaterEqual(len(anchos), 2, 'Faltan los campos a lo ancho.')
        # Iconos locales en línea; sin imágenes externas ni recursos CDN propios.
        self.assertGreaterEqual(len([1 for t, _ in html.nodos if t == 'svg']), 6,
                                'Faltan iconos SVG en línea.')
        # Resumen real del lado derecho: datos verdaderos, sin valores inventados.
        self.assertTrue(any(a.get('id') == 'ingreso-resumen' for _, a in html.nodos),
                        'Falta el panel de resumen de registro.')
        for clave in ('funcionario', 'delegacion', 'item', 'evidencia'):
            self.assertContains(respuesta, f'data-resumen="{clave}"')
        self.assertContains(respuesta, 'Prueba')
        self.assertContains(respuesta, 'Delegación A (demo)')
        self.assertContains(respuesta, 'Visitas a terreno')
        self.assertContains(respuesta, 'Sin evidencia adjunta')
        self.assertNotContains(respuesta, 'puntos previstos')
        self.assertNotContains(respuesta, '% del objetivo')
        # Indicador del vínculo comunal con estado real (nace oculto).
        self.assertIn('hidden', next(a for t, a in html.nodos if 'data-vinculo-indicador' in a),
                      'El indicador de vínculo no nace oculto.')
        # Pie con acciones previas conservadas (ids del script intactos) e iconos.
        self.assertTrue(any(a.get('id') == 'ingreso-guardar' for _, a in html.nodos))
        self.assertTrue(any(a.get('id') == 'ingreso-tubo' for _, a in html.nodos))
        # El pie conserva las tres acciones: cancelar, guardar y enviar.
        self.assertContains(respuesta, 'Cancelar</a>')


class DisenoActividadSeparada(BaseVistas):
    """T2b: la entrada separada registra sin ninguna publicación en el Tubo."""

    def setUp(self):
        self.entrar(self.funcionario)
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def acciones(self, respuesta):
        html = Marcado(respuesta.content.decode())
        return [a['value'] for t, a in html.nodos
                if t == 'button' and a.get('name') == 'accion_guardado']

    def test_la_entrada_separada_solo_guarda_y_vuelve(self):
        """En la pantalla del registro separado existen dos acciones exactas."""
        respuesta = self.client.get(url('actividad_realizada'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, 'Guardar actividad')
        self.assertContains(respuesta, 'Volver</a>')
        self.assertNotContains(respuesta, 'Guardar e ingresar al Tubo')
        self.assertNotContains(respuesta, 'también visible en el Tubo')
        self.assertEqual(self.acciones(respuesta), ['guardar'])
        # Tampoco queda la casilla condicional de publicación del Tubo.
        self.assertNotContains(respuesta, 'Mostrar la actividad realizada en agenda')

    def test_camino_invalido_sin_control_de_tubo(self):
        """El re-render rechazado tampoco ofrece la publicación del Tubo."""
        respuesta = self.client.post(url('actividad_realizada'), self.datos(
            fecha='', foto='', accion_guardado='tubo'))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.acciones(respuesta), ['guardar'])
        self.assertNotContains(respuesta, 'Guardar e ingresar al Tubo')
