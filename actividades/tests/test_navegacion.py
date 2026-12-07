"""Navegación pública de los roles que operan Actividades."""

from html.parser import HTMLParser

from django.test import Client
from django.urls import reverse

from .base import BaseActividades


class Menu(HTMLParser):
    def __init__(self, contenido):
        super().__init__()
        self.enlaces = {}
        self.formularios = []
        self.campos = {}
        self.href = None
        self.feed(contenido)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.href = attrs.get("href")
        elif tag == "form":
            self.formularios.append(attrs)
        elif tag == "input" and attrs.get("name"):
            self.campos[attrs["name"]] = attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "a":
            self.href = None

    def handle_data(self, data):
        if self.href is not None and data.strip():
            self.enlaces[data.strip()] = self.href


class NavegacionActividadesTests(BaseActividades):
    def abrir_inicio(self, usuario):
        self.client.force_login(usuario)
        respuesta = self.client.get("/cuentas/inicio/", follow=True)
        self.assertEqual(respuesta.status_code, 200)
        return Menu(respuesta.content.decode())

    def comprobar_destinos(self, usuario, destinos, pendientes):
        menu = self.abrir_inicio(usuario)
        for texto, nombre in destinos.items():
            with self.subTest(enlace=texto):
                self.assertEqual(menu.enlaces[texto], reverse(nombre))
                self.assertEqual(self.client.get(menu.enlaces[texto]).status_code, 200)
        for texto in pendientes:
            self.assertEqual(menu.enlaces[texto], "#")

    def test_funcionario_accede_a_registro_y_actividades(self):
        self.comprobar_destinos(self.funcionario, {
            "Registrar actividad": "actividades:actividad_realizada",
            "Mis actividades": "actividades:mis_actividades",
            "Agenda colectiva": "agenda:tubo",
            "Historial de cambios": "actividades:cambios",
            "Mi cumplimiento": "agenda:perfil",
        }, [])

    def test_todos_los_ingresos_del_funcionario_tienen_el_mismo_destino(self):
        self.client.force_login(self.funcionario)
        destino = reverse("actividades:actividad_realizada")
        for nombre, texto in (
            ("cuentas:inicio", "Registrar actividad"),
            ("agenda:perfil", "Registrar actividad"),
            ("actividades:mis_actividades", "+ Registrar actividad"),
            ("agenda:tubo", "Registrar actividad realizada"),
        ):
            with self.subTest(pantalla=nombre):
                respuesta = self.client.get(reverse(nombre), follow=True)
                self.assertContains(respuesta, f'href="{destino}">{texto}</a>')
                self.assertNotContains(respuesta, f'href="{reverse("actividades:registrar")}"')
                self.assertNotContains(respuesta, f'href="{reverse("actividades:solicitud_nueva")}"')

    def test_ingreso_actual_y_legacy_marcan_la_navegacion(self) -> None:
        """Ambas entradas conservan el contexto de navegación de su rol."""
        self.client.force_login(self.funcionario)
        destino = reverse("actividades:actividad_realizada")
        for nombre in ("actividades:registrar", "actividades:actividad_realizada"):
            with self.subTest(ruta=nombre):
                self.assertContains(self.client.get(reverse(nombre)),
                                    f'<a class="l on" href="{destino}" aria-current="page">Registrar actividad</a>',
                                    html=True)
        self.client.force_login(self.delegado)
        for nombre in ("actividades:solicitud_nueva", "actividades:compromiso_nuevo"):
            with self.subTest(ruta=nombre):
                respuesta = self.client.get(reverse(nombre))
                self.assertContains(respuesta, 'title="Asignar actividad" aria-current="page"')
                if nombre == "actividades:solicitud_nueva":
                    destino = reverse("actividades:compromiso_nuevo")
                    self.assertContains(respuesta, f'href="{destino}" class="ui-segmented-tab is-active" aria-current="page"')

    def test_delegado_accede_a_validacion_e_historial(self):
        self.comprobar_destinos(self.delegado, {
            "Inicio / Resumen": "cuentas:inicio",
            "Agenda": "agenda:tubo",
            "Revisión": "actividades:cola_validacion",
            "Asignar actividad": "actividades:asignar",
            "Funcionarios": "cuentas:funcionarios_list",
            "Ítems y Metas": "indicadores:metas",
            "Historial de cambios": "actividades:cambios",
        }, [])
        menu = self.abrir_inicio(self.delegado)
        self.assertNotIn("Alertas", menu.enlaces)
        self.assertNotIn("Informes", menu.enlaces)

    def comprobar_cuenta_y_salida(self, usuario):
        self.client = Client(enforce_csrf_checks=True)
        menu = self.abrir_inicio(usuario)
        self.assertEqual(menu.enlaces["Mi perfil"], reverse("cuentas:mi_cuenta"))
        self.assertEqual(self.client.get(menu.enlaces["Mi perfil"]).status_code, 200)
        formulario = next(f for f in menu.formularios
                          if f.get("action") == reverse("cuentas:salir"))
        self.assertEqual(formulario["method"].lower(), "post")
        self.assertTrue(menu.campos["csrfmiddlewaretoken"])
        self.assertEqual(self.client.get(formulario["action"]).status_code, 405)
        self.assertEqual(self.client.post(formulario["action"]).status_code, 403)
        self.assertEqual(self.client.get("/cuentas/inicio/", follow=True).status_code, 200)
        respuesta = self.client.post(formulario["action"], {
            "csrfmiddlewaretoken": menu.campos["csrfmiddlewaretoken"],
        })
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.client.get("/cuentas/inicio/").status_code, 302)

    def test_funcionario_conserva_cuenta_y_salida_post(self):
        self.comprobar_cuenta_y_salida(self.funcionario)

    def test_delegado_conserva_cuenta_y_salida_post(self):
        self.comprobar_cuenta_y_salida(self.delegado)
