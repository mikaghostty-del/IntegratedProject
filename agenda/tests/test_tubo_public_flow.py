"""Flujo público de El Tubo unificado: ingreso de solicitud, etiquetas, agregado global,
foto protegida y salida con CSRF, ejercitados por las rutas HTTP reales."""
from django.test import Client, override_settings
from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, imagen_png


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class TuboPublicFlowTests(BaseActividades):
    """Recorrido independiente de extremo a extremo sobre datos ficticios del escenario base."""

    def test_flujo_publico_de_solicitud_tubo_y_salida(self):
        self.client.force_login(self.funcionario)
        datos = dict(
            item=self.item.pk,
            descripcion="Cruce ficticio independiente",
            contacto="Contacto ficticio independiente",
            telefono="+56912345678",
            junta_vecinos="Junta ficticia",
            fecha_limite="2027-02-10",
            dependencia="Consulta ficticia",
            tipo_declarado="ejecucion",
            beneficiario_declarado="otro",
        )
        respuesta = self.client.post(reverse("actividades:solicitud_nueva"), datos)
        self.assertEqual(respuesta.status_code, 302)
        solicitud = Solicitud.objects.get(descripcion=datos["descripcion"])

        self.client.force_login(self.delegado)
        tubo = self.client.get(reverse("agenda:tubo"), {"periodo": self.periodo.pk})
        for texto in (
            "Trimestre demo",
            "Gestión territorial · Delegado · " + self.delegacion.nombre,
            # T2b: la entrada delegada de alta cambió a «Nuevo compromiso»; el
            # acceso delegado a solicitudes futuras vive en Asignar.
            "Nuevo compromiso",
            "Mostrando 1–1 de 1 solicitudes Tubo",
            solicitud.descripcion,
            "tubo-ficha-" + str(solicitud.pk),
            'aria-controls="tubo-ficha"',
            "Gestionar solicitud",
            "Registrar avance",
        ):
            self.assertContains(tubo, texto)
        for texto in (
            "Los avances y la evidencia se consultan en el detalle autorizado.",
            "Regla de alerta",
        ):
            self.assertNotContains(tubo, texto)

        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            agregado = self.client.get(reverse("agenda:tubo"))
            self.assertContains(
                agregado, "Consulta agregada, sin identidades, contactos ni imágenes.")
            for privado in (
                solicitud.descripcion,
                solicitud.contacto,
                solicitud.codigo,
                reverse("actividades:solicitud_detalle", args=[solicitud.pk]),
                reverse("actividades:solicitud_foto", args=[solicitud.pk]),
            ):
                self.assertNotContains(agregado, privado)

        solicitud.foto = imagen_png()
        solicitud.save(update_fields=["foto"])
        self.client.force_login(self.delegado_ajeno)
        foto_ajena = self.client.get(
            reverse("actividades:solicitud_foto", args=[solicitud.pk]))
        self.assertEqual(foto_ajena.status_code, 404)

        self.client.force_login(self.delegado)
        inicio = self.client.get(reverse("cuentas:inicio"))
        for texto in (
            "Trimestre demo",
            "delegado-menu-btn",
            reverse("cuentas:mi_cuenta"),
            reverse("cuentas:salir"),
            "csrfmiddlewaretoken",
        ):
            self.assertContains(inicio, texto)

        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.delegado)
        self.assertEqual(csrf.post(reverse("cuentas:salir")).status_code, 403)
        self.assertEqual(csrf.get(reverse("cuentas:inicio")).status_code, 200)
        token = csrf.cookies["csrftoken"].value
        self.assertEqual(
            csrf.post(reverse("cuentas:salir"), {"csrfmiddlewaretoken": token}).status_code, 302)
        # Check the unchanged request through the public table after rejected access/logout.
        conservada = self.client.get(reverse("agenda:tubo"), {"periodo": self.periodo.pk})
        self.assertContains(conservada, "Mostrando 1–1 de 1 solicitudes Tubo")
        self.assertContains(conservada, datos["descripcion"])
