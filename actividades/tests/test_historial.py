"""Historial de cambios de las actividades (RF-036): registro automático, alcance por rol y pantallas."""

from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.urls import reverse

from actividades.historial import CambioActividad
from actividades.models import Actividad
from actividades.servicios import asignar_actividad, entregar_evidencia
from cuentas.validadores import Rol

from .base import BaseActividades, HOY, crear_usuario, imagen_png

Accion = CambioActividad.Accion


def acciones(actividad):
    return list(actividad.cambios.order_by("pk").values_list("accion", flat=True))


class RegistroDeCambiosTests(BaseActividades):
    def test_crear_una_actividad_deja_un_solo_cambio(self):
        actividad = self.crear_actividad()
        self.assertEqual(acciones(actividad), ["registrada"])  # el segundo guardado (código) no suma nada
        cambio = actividad.cambios.get()
        self.assertEqual(cambio.usuario, self.funcionario)
        self.assertEqual(cambio.detalle["item"], self.item.nombre)

    def test_la_evidencia_se_registra_al_entregarla(self):
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad)
        self.assertEqual(acciones(actividad), ["registrada", "evidencia_entregada"])

    def test_aprobar_deja_quien_y_cuando(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        ultimo = evidencia.actividad.cambios.order_by("pk").last()
        self.assertEqual((ultimo.accion, ultimo.usuario), (Accion.APROBADA, self.delegado))
        self.assertIsNotNone(ultimo.registrado_en)

    def test_rechazar_guarda_el_motivo_y_corregir_vuelve_a_registrar(self):
        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        evidencia.corregir(self.funcionario, imagen_png("nueva.png"))
        evidencia.aprobar(self.delegado)
        actividad = evidencia.actividad
        self.assertEqual(acciones(actividad), [
            "registrada", "evidencia_entregada", "rechazada", "evidencia_corregida", "aprobada"])
        rechazo = actividad.cambios.get(accion=Accion.RECHAZADA)
        self.assertEqual(rechazo.detalle["observacion"], "Foto borrosa")
        self.assertIn("Foto borrosa", rechazo.resumen)

    def test_asignar_y_entrega_posterior(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        borrador = Actividad(funcionario=self.funcionario, item=self.item, fecha=HOY, descripcion="Asignada (ficticia)")
        actividad = asignar_actividad(self.delegado, borrador)
        self.assertEqual(acciones(actividad), ["asignada"])
        asignacion = actividad.cambios.get()
        self.assertEqual(asignacion.usuario, self.delegado)
        self.assertEqual(asignacion.detalle["funcionario"], self.funcionario.get_full_name())
        entregar_evidencia(self.funcionario, actividad, imagen_png())
        self.assertEqual(acciones(actividad), ["asignada", "evidencia_entregada"])
        self.assertTrue(actividad.cambios.get(accion=Accion.EVIDENCIA_ENTREGADA).detalle["entrega_posterior"])

    def test_modificar_datos_registra_el_antes_y_el_despues(self):
        actividad = self.crear_actividad()
        actividad.descripcion = "Descripción corregida"
        actividad.ingresa_agenda = True
        actividad.save()
        cambio = actividad.cambios.get(accion=Accion.MODIFICADA)
        self.assertEqual(cambio.detalle["campos"]["Descripción"]["despues"], "Descripción corregida")
        self.assertEqual(cambio.detalle["campos"]["Ingresa a la agenda"], {"antes": "No", "despues": "Sí"})
        self.assertNotIn("Acción tomada", cambio.detalle["campos"])  # solo lo que cambió
        self.assertEqual({c for c, _, _ in cambio.campos_modificados}, {"Descripción", "Ingresa a la agenda"})

    def test_guardar_sin_cambios_no_registra_nada(self):
        actividad = self.crear_actividad()
        actividad.save()
        self.assertEqual(acciones(actividad), ["registrada"])

    def test_el_registro_no_se_edita_ni_se_borra(self):
        cambio = self.crear_actividad().cambios.get()
        cambio.accion = Accion.APROBADA
        with self.assertRaises(ValidationError):
            cambio.save()
        with self.assertRaises(ValidationError):
            cambio.delete()
        self.assertEqual(CambioActividad.objects.get(pk=cambio.pk).accion, Accion.REGISTRADA)


class PantallasDelHistorialTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.companero = crear_usuario("companero@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.funcionario_b = crear_usuario("funcionario.b@example.com", Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)

    def setUp(self):
        self.propia = self.crear_actividad(descripcion="Propia")
        self.de_companero = self.crear_actividad(funcionario=self.companero, descripcion="DeCompanero")
        self.ajena = self.crear_actividad(funcionario=self.funcionario_b, item=self.item_otra_delegacion, descripcion="Ajena")
        evidencia = self.crear_evidencia(self.propia)
        evidencia.rechazar(self.delegado, "Foto borrosa")

    def abrir(self, usuario, nombre, *args, **parametros):
        self.client.force_login(usuario)
        return self.client.get(reverse(f"actividades:{nombre}", args=args), parametros)

    def test_el_funcionario_ve_solo_sus_cambios(self):
        r = self.abrir(self.funcionario, "cambios")
        self.assertContains(r, self.propia.codigo)
        self.assertNotContains(r, self.de_companero.codigo)
        self.assertNotContains(r, self.ajena.codigo)
        self.assertContains(r, "Rechazó la evidencia: Foto borrosa")

    def test_el_delegado_ve_su_delegacion_y_no_la_ajena(self):
        r = self.abrir(self.delegado, "cambios")
        self.assertContains(r, self.propia.codigo)
        self.assertContains(r, self.de_companero.codigo)
        self.assertNotContains(r, self.ajena.codigo)

    def test_filtros_por_codigo_y_por_tipo_de_cambio(self):
        por_codigo = self.abrir(self.delegado, "cambios", codigo=self.propia.codigo.lower())
        self.assertContains(por_codigo, self.propia.codigo)
        self.assertNotContains(por_codigo, self.de_companero.codigo)
        rechazos = self.abrir(self.delegado, "cambios", accion="rechazada")
        self.assertContains(rechazos, "Evidencia rechazada")
        self.assertNotContains(rechazos, self.de_companero.codigo)
        self.assertEqual(self.abrir(self.delegado, "cambios", accion="inventada").status_code, 400)

    def test_coordinador_y_administrador_no_entran(self):
        for usuario in (self.coordinador, self.administrador):
            self.assertEqual(self.abrir(usuario, "cambios").status_code, 403)
            self.assertEqual(self.abrir(usuario, "historial_actividad", self.propia.pk).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("actividades:cambios")).status_code, 302)

    def test_detalle_de_una_actividad_solo_para_su_alcance(self):
        r = self.abrir(self.funcionario, "historial_actividad", self.propia.pk)
        self.assertContains(r, "Registró la actividad")
        self.assertContains(r, "Rechazó la evidencia: Foto borrosa")
        self.assertEqual(self.abrir(self.delegado, "historial_actividad", self.propia.pk).status_code, 200)
        self.assertEqual(self.abrir(self.companero, "historial_actividad", self.propia.pk).status_code, 404)
        self.assertEqual(self.abrir(self.delegado_ajeno, "historial_actividad", self.propia.pk).status_code, 404)
        self.assertEqual(self.abrir(self.funcionario, "historial_actividad", self.ajena.pk).status_code, 404)

    def test_el_historial_no_expone_fotos(self):
        r = self.abrir(self.delegado, "historial_actividad", self.propia.pk)
        self.assertNotContains(r, "/archivo/")
        self.assertNotContains(r, "evidencias/")

    def test_flujo_completo_por_las_pantallas_deja_su_historial(self):
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.client.force_login(self.funcionario)
        r = self.client.post(reverse("actividades:registrar"), {
            "fecha": "2026-10-15", "item": self.item.pk, "descripcion": "Visita por pantalla",
            "accion": "Orientación", "contacto": "Vecino Demo", "telefono": "+56912345678", "foto": imagen_png(),
            "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro",
        })
        self.assertEqual(r.status_code, 302)
        actividad = Actividad.objects.get(descripcion="Visita por pantalla")
        self.assertEqual(acciones(actividad), ["registrada", "evidencia_entregada"])
        self.client.force_login(self.delegado)
        self.client.post(reverse("actividades:validar", args=[actividad.evidencia.pk]), {"accion": "aprobar"})
        self.assertEqual(acciones(actividad)[-1], "aprobada")
        self.assertContains(self.client.get(reverse("actividades:historial_actividad", args=[actividad.pk])), "Aprobó la evidencia")
