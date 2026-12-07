"""Enlaces entre el resultado y la asignación con el contexto exacto (S4).

Desde el detalle personal del Delegado se abre la asignación de esa persona y período, y
desde la asignación se vuelve al resultado: el Delegado a su detalle personal exacto y el
Administrador al resumen nominal autorizado, nunca a una ruta exclusiva del Delegado.
"""
from django.test import override_settings
from django.urls import reverse

from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from indicadores.tests.test_integracion_plantillas import enlaces, href_de, parametros

ASIGNACIONES = 'indicadores:metas'
DETALLE_PERSONAL = 'agenda:funcionario_detalle'
RESUMEN_NOMINAL = 'agenda:delegacion_detalle'
ETIQUETA_RESULTADO = 'Detalle del funcionario'
ETIQUETA_ASIGNACION = 'Metas'  # L26b: el detalle ofrece Metas como única vista de asignaciones y metas
ETIQUETA_METAS = 'Metas'


def absoluto(base, href):
    return href if href.startswith('/') else base + href


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ContextoResultadoTests(BaseAsignaciones):
    def test_detalle_personal_abre_la_asignacion_exacta(self):
        self.client.force_login(self.delegado)
        detalle = self.client.get(reverse(DETALLE_PERSONAL, args=[self.funcionario.pk]),
                                  {'periodo': self.periodo.pk})
        self.assertEqual(detalle.status_code, 200)
        html = detalle.content.decode()
        href = href_de(html, ETIQUETA_ASIGNACION)
        self.assertIsNotNone(href, 'el detalle personal no ofrece las asignaciones')
        params = parametros(href)
        self.assertEqual(params.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))
        # Se sigue el enlace real: la persona y el período llegan elegidos explícitamente.
        destino = self.client.get(absoluto(reverse(ASIGNACIONES), href))
        self.assertEqual(destino.status_code, 200)
        self.assertIn(f'name="funcionario" value="{self.funcionario.pk}"',
                      destino.content.decode())

    def test_asignacion_vuelve_al_resultado_del_delegado(self):
        self.client.force_login(self.delegado)
        html = self.client.get(reverse(ASIGNACIONES), {
            'funcionario': self.funcionario.pk, 'periodo': self.periodo.pk}).content.decode()
        href = href_de(html, ETIQUETA_RESULTADO)
        self.assertIsNotNone(href, 'la asignación no ofrece volver al resultado')
        self.assertTrue(href.startswith(reverse(DETALLE_PERSONAL, args=[self.funcionario.pk])))
        self.assertEqual(parametros(href).get('periodo'), str(self.periodo.pk))
        self.assertEqual(self.client.get(absoluto(reverse(ASIGNACIONES), href)).status_code, 200)

    def test_admin_vuelve_al_resumen_nominal_autorizado(self):
        self.client.force_login(self.administrador)
        html = self.client.get(reverse(ASIGNACIONES), {
            'delegacion': self.delegacion.pk, 'funcionario': self.funcionario.pk,
            'periodo': self.periodo.pk}).content.decode()
        href = href_de(html, 'Detalle de la delegación')
        self.assertIsNotNone(href, 'la asignación no ofrece volver al resultado')
        self.assertTrue(href.startswith(reverse(RESUMEN_NOMINAL, args=[self.delegacion.pk])))
        self.assertNotIn(reverse(DETALLE_PERSONAL, args=[self.funcionario.pk]), href)
        self.assertEqual(parametros(href).get('periodo'), str(self.periodo.pk))
        self.assertEqual(self.client.get(absoluto(reverse(ASIGNACIONES), href)).status_code, 200)

    def test_detalle_personal_lleva_la_persona_a_la_plantilla(self):
        """B2: el acceso a Metas desde el detalle personal conserva persona, cargo y período."""
        self.client.force_login(self.delegado)
        detalle = self.client.get(reverse(DETALLE_PERSONAL, args=[self.funcionario.pk]),
                                  {'periodo': self.periodo.pk})
        self.assertEqual(detalle.status_code, 200)
        href = href_de(detalle.content.decode(), ETIQUETA_METAS)
        self.assertIsNotNone(href, 'el detalle personal no ofrece Metas')
        params = parametros(href)
        self.assertEqual(params.get('funcionario'), str(self.funcionario.pk))
        self.assertEqual(params.get('cargo'), str(self.funcionario.cargo_id))
        self.assertEqual(params.get('periodo'), str(self.periodo.pk))
        plantilla = self.client.get(absoluto(reverse('indicadores:metas'), href))
        self.assertEqual(plantilla.status_code, 200)
        vuelta = href_de(plantilla.content.decode(), 'Metas por funcionario')
        self.assertIsNotNone(vuelta, 'la plantilla no ofreció volver a las asignaciones')
        self.assertEqual(parametros(vuelta).get('funcionario'), str(self.funcionario.pk))
