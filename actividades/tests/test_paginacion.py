"""Las listas largas de Actividades se muestran de a 20 por página."""

from django.urls import reverse

from cuentas.validadores import Rol

from .base import BaseActividades, crear_usuario


class PaginacionDeActividadesTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.companero = crear_usuario("companero@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)

    def setUp(self):
        self.actividades = [self.crear_actividad(descripcion=f"Tarea {i:02d}") for i in range(25)]
        for actividad in self.actividades:
            self.crear_evidencia(actividad)

    def abrir(self, usuario, nombre, **parametros):
        self.client.force_login(usuario)
        return self.client.get(reverse(f"actividades:{nombre}"), parametros)

    def test_mis_actividades(self):
        primera = self.abrir(self.funcionario, "mis_actividades")
        self.assertEqual(len(primera.context["actividades"]), 20)
        self.assertContains(primera, "Mostrando 1–20 de 25 actividades")
        self.assertEqual(len(self.abrir(self.funcionario, "mis_actividades", pagina=2).context["actividades"]), 5)
        self.assertEqual(len(self.abrir(self.funcionario, "mis_actividades", pagina="xyz").context["actividades"]), 20)

    def test_cola_de_validacion(self):
        primera = self.abrir(self.delegado, "cola_validacion")
        self.assertEqual(len(primera.context["pagina"]), 20)
        self.assertContains(primera, "de 25 actividades en revisión")
        self.assertEqual(len(self.abrir(self.delegado, "cola_validacion", pagina=2).context["pagina"]), 5)

    def test_historial_de_validaciones(self):
        for actividad in self.actividades:
            actividad.evidencia.aprobar(self.delegado)
        primera = self.abrir(self.delegado, "historial_validaciones")
        self.assertEqual(len(primera.context["registros"]), 20)
        self.assertEqual(len(self.abrir(self.delegado, "historial_validaciones", pagina=2).context["registros"]), 5)

    def test_historial_de_cambios(self):
        primera = self.abrir(self.funcionario, "cambios")
        self.assertEqual(len(primera.context["pagina"]), 20)
        self.assertContains(primera, "de 50 cambios")  # 25 registros + 25 entregas
        self.assertEqual(len(self.abrir(self.funcionario, "cambios", pagina=3).context["pagina"]), 10)
