from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Delegacion


@override_settings(DEBUG=False, ALLOWED_HOSTS=['testserver'])
class Pagina404Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        delegacion = Delegacion.objects.create(nombre='Delegación de prueba')
        cls.delegado = Usuario.objects.create_user(
            'delegado@example.com', 'clave-segura', first_name='Prueba',
            last_name='Delegado', rol=Rol.DELEGADO, delegacion=delegacion,
        )

    def comprobar_error(self, destino):
        respuesta = self.client.get('/ruta-inexistente-secreta/')
        self.assertEqual(respuesta.status_code, 404)
        self.assertContains(respuesta, '404', status_code=404)
        self.assertContains(respuesta, 'Página no encontrada', status_code=404)
        self.assertContains(respuesta, 'La página que buscas no existe o ya no está disponible.', status_code=404)
        self.assertContains(respuesta, f'<a href="{destino}" class="error-404__link">Volver al inicio</a>', status_code=404, html=True)
        self.assertNotContains(respuesta, 'ruta-inexistente-secreta', status_code=404)
        self.assertContains(respuesta, 'class="sgr-brand-logo"', status_code=404)

    def test_error_anonimo(self):
        self.comprobar_error(reverse('landing'))

    def test_error_delegado(self):
        self.client.force_login(self.delegado)
        self.comprobar_error(reverse('cuentas:inicio'))

    def test_portada_sigue_disponible(self):
        self.assertEqual(self.client.get(reverse('landing')).status_code, 200)
