from django.test import override_settings
from django.urls import reverse

from indicadores.tests.asignaciones_fixtures import BaseAsignaciones


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MetasReconocimientosTests(BaseAsignaciones):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.delegado)
        self.url = reverse('indicadores:metas')
        self.datos = {'funcionario': self.funcionario.pk, 'periodo': self.periodo.pk}

    def test_items_aparecen_sin_asignaciones_y_se_guardan_por_persona(self):
        pagina = self.client.get(self.url, self.datos)
        self.assertContains(pagina, 'name="minimo_felicitaciones"')
        self.assertContains(pagina, 'name="maximo_reclamos"')
        self.assertContains(pagina, 'Sin ponderación')
        respuesta = self.client.post(self.url, {**self.datos, 'accion': 'guardar_reconocimientos',
                                               'minimo_felicitaciones': 3, 'maximo_reclamos': 0}, follow=True)
        self.assertEqual(len(respuesta.redirect_chain), 1)
        self.assertContains(respuesta, 'name="minimo_felicitaciones" value="3"')
        self.assertContains(respuesta, 'name="maximo_reclamos" value="0"')
        self.assertContains(respuesta, 'Dentro del máximo')
        otra = self.client.get(self.url, {**self.datos, 'funcionario': self.funcionario_2.pk})
        self.assertNotContains(otra, 'name="minimo_felicitaciones" value="3"')

    def test_no_guarda_objetivos_en_periodo_cerrado(self):
        self.periodo.abierto = False
        self.periodo.save(update_fields=['abierto'])
        datos = {**self.datos, 'accion': 'guardar_reconocimientos',
                 'minimo_felicitaciones': 3, 'maximo_reclamos': 0}
        self.assertContains(self.client.post(self.url, datos), 'solo lectura', status_code=400)
        pagina = self.client.get(self.url, self.datos)
        self.assertNotContains(pagina, 'name="minimo_felicitaciones"')
        self.assertContains(pagina, 'Sin objetivo')
