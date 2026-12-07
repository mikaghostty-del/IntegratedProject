from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from actividades.tests.base import BaseActividades
from organizacion.models import AsignacionDirectiva, OrganizacionComunitaria, Persona


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SugerenciasActividadTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.local = OrganizacionComunitaria.objects.create(nombre="Junta Local", delegacion=cls.funcionario.delegacion)
        cls.ajena = OrganizacionComunitaria.objects.create(nombre="Junta Ajena", delegacion=cls.otra_delegacion)
        OrganizacionComunitaria.objects.create(nombre="Junta Inactiva", delegacion=cls.funcionario.delegacion, activa=False)
        hoy = timezone.localdate()
        cls.contacto = Persona.objects.create(rut="12.345.678-5", nombre="Contacto vigente",
                                             telefono="+56912345678", email="interno@example.test")
        AsignacionDirectiva.objects.create(persona=cls.contacto, organizacion=cls.local, fecha_inicio=hoy)
        for rut, nombre, organizacion, inicio, fin in (
            ("12.345.679-3", "Contacto vencido", cls.local, hoy - timedelta(days=2), hoy - timedelta(days=1)),
            ("12.345.680-7", "Contacto futuro", cls.local, hoy + timedelta(days=1), None),
            ("12.345.681-5", "Contacto ajeno", cls.ajena, hoy, None),
        ):
            AsignacionDirectiva.objects.create(persona=Persona.objects.create(rut=rut, nombre=nombre),
                                               organizacion=organizacion, fecha_inicio=inicio, fecha_termino_prevista=fin)

    def test_organizaciones_activas_de_la_delegacion(self):
        self.client.force_login(self.funcionario)
        respuesta = self.client.get(reverse("organizacion:sugerencias_actividad"), {"q": "Junta"})
        self.assertEqual(respuesta.status_code, 200)
        # T8, S9: la respuesta incluye el territorio canónico de la organización
        # (nombre de su delegación) solo en este alcance local, para que la
        # interfaz lo copie al input de territorio al elegir la organización.
        self.assertEqual(respuesta.json(), {"resultados": [
            {"id": self.local.pk, "nombre": self.local.nombre,
             "territorio": self.local.delegacion.nombre}]})

    def test_solo_contactos_autorizados_y_vigentes(self):
        self.client.force_login(self.delegado)
        ruta = reverse("organizacion:contactos_actividad", args=[self.local.pk])
        respuesta = self.client.get(ruta, {"q": "Contacto"})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(respuesta.json(), {"resultados": [
            {"id": self.contacto.pk, "nombre": self.contacto.nombre, "telefono": self.contacto.telefono},
        ]})
        self.assertIn("no-store", respuesta["Cache-Control"])
        ajena = reverse("organizacion:contactos_actividad", args=[self.ajena.pk])
        self.assertEqual(self.client.get(ajena, {"q": "Contacto"}).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(ruta, {"q": "Contacto"}).status_code, 302)
