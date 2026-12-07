from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class AsignarUnificadoTests(BaseActividades):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.delegado)

    def test_pantalla_asignar_muestra_navegacion_unificada_y_pestana_periodo_activa(self):
        respuesta = self.client.get(reverse("actividades:asignar"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Actividad del período")
        self.assertContains(respuesta, "Solicitud territorial / El Tubo")
        self.assertContains(respuesta, 'class="ui-segmented-tab is-active" aria-current="page"')
        self.assertContains(respuesta, 'class="ui-panel ui-panel--form"')
        self.assertContains(respuesta, 'class="ui-form-grid"')
        self.assertContains(respuesta, reverse("actividades:asignar"))
        # T1: la pestaña de entrada separada apunta a Nuevo compromiso.
        self.assertContains(respuesta, reverse("actividades:compromiso_nuevo"))

    def test_pantalla_solicitud_nueva_muestra_navegacion_unificada_y_pestana_solicitud_activa(self):
        respuesta = self.client.get(reverse("actividades:solicitud_nueva"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Actividad del período")
        self.assertContains(respuesta, "Solicitud territorial / El Tubo")
        self.assertContains(respuesta, 'class="ui-segmented-tab is-active" aria-current="page"')
        self.assertContains(respuesta, 'class="ui-panel ui-panel--form"')
        self.assertContains(respuesta, 'class="ui-form-grid"')
        self.assertContains(respuesta, reverse("actividades:asignar"))
        # La pantalla legada conserva su enlace y también ofrece la entrada separada.
        self.assertContains(respuesta, reverse("actividades:compromiso_nuevo"))

    def test_compromiso_nuevo_del_delegado_permite_cambiar_de_formulario(self):
        respuesta = self.client.get(reverse("actividades:compromiso_nuevo"))
        self.assertEqual(respuesta.status_code, 200)
        destino = reverse("actividades:compromiso_nuevo")
        self.assertContains(respuesta, f'href="{reverse("actividades:asignar")}" class="ui-segmented-tab"')
        self.assertContains(respuesta, f'href="{destino}" class="ui-segmented-tab is-active" aria-current="page"')
        self.assertContains(respuesta, 'name="funcionario"')

    def test_menu_lateral_mantiene_asignar_activo_en_ambas_pantallas(self):
        for ruta in ("actividades:asignar", "actividades:solicitud_nueva"):
            with self.subTest(ruta=ruta):
                r = self.client.get(reverse(ruta))
                self.assertContains(r, f'href="{reverse("actividades:asignar")}" class="sidebar-item" title="Asignar actividad" aria-current="page"')
