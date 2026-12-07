"""Vistas de Actividades: acceso por rol, alcance por delegación y flujo completo."""

from unittest.mock import patch

from django.test import Client
from django.urls import reverse

from actividades.models import Actividad, Evidencia
from cuentas.validadores import Rol

from .base import BaseActividades, crear_usuario, imagen_png


def url(nombre, *args):
    return reverse(f"actividades:{nombre}", args=args)


class BaseVistas(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.funcionario_b = crear_usuario(
            "funcionario.b@example.com", Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)
        cls.companero = crear_usuario(
            "companero@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)

    def entrar(self, usuario):
        self.client.force_login(usuario)

    def evidencia_ajena(self):
        """Evidencia de la otra delegación."""
        actividad = self.crear_actividad(
            funcionario=self.funcionario_b, item=self.item_otra_delegacion)
        return self.crear_evidencia(actividad)

    def rechazada(self):
        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        return evidencia

    def datos(self, **cambios):
        datos = {
            "fecha": "2026-10-15", "item": self.item.pk,
            "descripcion": "Visita a un vecino (ficticio)", "accion": "Se orientó al vecino",
            "contacto": "Vecino Demo", "telefono": "+56912345678", "foto": imagen_png(),
            "tipo_declarado": "ejecucion", "beneficiario_declarado": "otro",
        }
        datos.update(cambios)
        return datos


class Accesos(BaseVistas):
    def rutas(self):
        ev = self.crear_evidencia()
        return {
            "funcionario": [url("mis_actividades"), url("registrar"), url("corregir", ev.pk)],
            "delegado": [url("cola_validacion"), url("validar", ev.pk), url("historial_validaciones")],
            "mixta": [url("archivo_evidencia", ev.pk)],
        }

    def test_anonimo_es_enviado_al_acceso(self):
        for grupo, rutas in self.rutas().items():
            for ruta in rutas:
                with self.subTest(ruta=ruta):
                    respuesta = self.client.get(ruta)
                    self.assertEqual(respuesta.status_code, 302)
                    self.assertIn(reverse("cuentas:login"), respuesta["Location"])

    def test_roles_ajenos_reciben_403(self):
        permitidos = {
            "funcionario": (self.delegado, self.coordinador, self.administrador),
            "delegado": (self.funcionario, self.coordinador, self.administrador),
            "mixta": (self.coordinador, self.administrador),
        }
        rutas = self.rutas()
        for grupo, usuarios in permitidos.items():
            for usuario in usuarios:
                self.client.force_login(usuario)
                for ruta in rutas[grupo]:
                    with self.subTest(usuario=usuario.rol, ruta=ruta):
                        self.assertEqual(self.client.get(ruta).status_code, 403)

    def test_un_rol_ajeno_no_crea_actividades(self):
        self.entrar(self.delegado)
        respuesta = self.client.post(url("registrar"), self.datos())
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Actividad.objects.count(), 0)

    def test_las_escrituras_exigen_csrf(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.funcionario)
        respuesta = cliente.post(url("registrar"), self.datos())
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(Actividad.objects.count(), 0)


class Registrar(BaseVistas):
    def setUp(self):
        from .base import HOY
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.entrar(self.funcionario)

    def test_el_formulario_ofrece_solo_los_items_del_funcionario(self):
        respuesta = self.client.get(url("registrar"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, self.item.nombre)
        self.assertNotContains(respuesta, self.item_otro_cargo.nombre)
        self.assertNotContains(respuesta, self.item_otra_delegacion.nombre)

    def test_registro_valido_crea_actividad_y_evidencia_pendiente(self):
        respuesta = self.client.post(url("registrar"), self.datos())
        self.assertRedirects(
            respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertRegex(actividad.codigo, r"^ACT-2026-\d{6}$")
        self.assertEqual(actividad.evidencia.estado, Evidencia.Estado.PENDIENTE)

    def test_el_funcionario_sale_de_la_sesion_no_del_formulario(self):
        self.client.post(url("registrar"), self.datos(funcionario=self.companero.pk))
        self.assertEqual(Actividad.objects.get().funcionario, self.funcionario)

    def test_un_registro_invalido_no_deja_nada_guardado(self):
        invalidos = {
            "foto gif": {"foto": imagen_png("foto.gif")},
            "item ajeno": {"item": self.item_otro_cargo.pk},
            "fecha demasiado antigua": {"fecha": "2026-10-01"},
            "sin descripcion": {"descripcion": "  "},
        }
        for nombre, cambios in invalidos.items():
            with self.subTest(caso=nombre):
                respuesta = self.client.post(url("registrar"), self.datos(**cambios))
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(Actividad.objects.count(), 0)
                self.assertEqual(Evidencia.objects.count(), 0)


class MisActividades(BaseVistas):
    def test_lista_solo_las_propias_con_su_estado(self):
        propia = self.crear_actividad()
        self.crear_evidencia(propia)
        ajena = self.evidencia_ajena().actividad
        self.entrar(self.funcionario)
        respuesta = self.client.get(url("mis_actividades"))
        self.assertContains(respuesta, propia.codigo)
        self.assertContains(respuesta, "Pendiente")
        self.assertNotContains(respuesta, ajena.codigo)

    def test_una_rechazada_muestra_motivo_y_enlace_para_corregir(self):
        evidencia = self.rechazada()
        self.entrar(self.funcionario)
        respuesta = self.client.get(url("mis_actividades"))
        self.assertContains(respuesta, "Foto borrosa")
        self.assertContains(respuesta, url("corregir", evidencia.pk))

    def test_cada_actividad_con_evidencia_enlaza_a_su_foto(self):
        evidencia = self.crear_evidencia()
        self.entrar(self.funcionario)
        respuesta = self.client.get(url("mis_actividades"))
        self.assertContains(respuesta, url("archivo_evidencia", evidencia.pk))

class Corregir(BaseVistas):
    def test_correccion_que_pierde_la_carrera_responde_conflicto(self):
        evidencia = self.rechazada()
        self.entrar(self.funcionario)
        corregir = Evidencia.corregir

        def competir(instancia, usuario, archivo):
            corregir(evidencia, usuario, imagen_png("ganadora.png"))
            evidencia.aprobar(self.delegado)
            return corregir(instancia, usuario, archivo)

        with patch.object(Evidencia, "corregir", competir):
            respuesta = self.client.post(
                url("corregir", evidencia.pk), {"foto": imagen_png("tardia.png")})
        self.assertContains(
            respuesta, "Solo se puede corregir una evidencia rechazada.", status_code=409)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.APROBADA)
        self.assertTrue(evidencia.archivo.name.endswith("_ganadora.png"))
        self.assertEqual(evidencia.validaciones.count(), 2)

    def test_el_dueno_reenvia_una_evidencia_rechazada(self):
        evidencia = self.rechazada()
        self.entrar(self.funcionario)
        self.assertEqual(self.client.get(url("corregir", evidencia.pk)).status_code, 200)
        respuesta = self.client.post(
            url("corregir", evidencia.pk), {"foto": imagen_png("nueva.png")})
        self.assertRedirects(
            respuesta, url("mis_actividades"), fetch_redirect_response=False)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)

    def test_sin_archivo_no_cambia_nada(self):
        evidencia = self.rechazada()
        self.entrar(self.funcionario)
        respuesta = self.client.post(url("corregir", evidencia.pk), {})
        self.assertEqual(respuesta.status_code, 200)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.RECHAZADA)

    def test_solo_se_corrige_una_rechazada(self):
        pendiente = self.crear_evidencia()
        aprobada = self.crear_evidencia()
        aprobada.aprobar(self.delegado)
        self.entrar(self.funcionario)
        for evidencia in (pendiente, aprobada):
            with self.subTest(estado=evidencia.estado):
                self.assertEqual(self.client.get(url("corregir", evidencia.pk)).status_code, 404)

    def test_otro_funcionario_no_corrige_lo_ajeno(self):
        evidencia = self.rechazada()
        for usuario in (self.companero, self.funcionario_b):
            with self.subTest(usuario=usuario.email):
                self.entrar(usuario)
                respuesta = self.client.post(
                    url("corregir", evidencia.pk), {"foto": imagen_png("x.png")})
                self.assertEqual(respuesta.status_code, 404)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.RECHAZADA)


class ColaDeValidacion(BaseVistas):
    def test_el_delegado_ve_solo_pendientes_de_su_delegacion(self):
        pendiente = self.crear_evidencia()
        resuelta = self.crear_evidencia()
        resuelta.aprobar(self.delegado)
        resuelta.actividad.revisar_puntaje(self.delegado, revision=resuelta.actividad.revision_puntaje,
                                           tipo="ejecucion", beneficiario="otro", puntuar=False)
        ajena = self.evidencia_ajena()
        self.entrar(self.delegado)
        respuesta = self.client.get(url("cola_validacion"))
        self.assertContains(respuesta, pendiente.actividad.codigo)
        self.assertNotContains(respuesta, resuelta.actividad.codigo)
        self.assertNotContains(respuesta, ajena.actividad.codigo)


class Validar(BaseVistas):
    def setUp(self):
        self.evidencia = self.crear_evidencia()
        self.entrar(self.delegado)

    def estado(self):
        self.evidencia.refresh_from_db()
        return self.evidencia.estado

    def test_el_detalle_muestra_la_actividad_y_enlaza_la_foto(self):
        respuesta = self.client.get(url("validar", self.evidencia.pk))
        self.assertContains(respuesta, self.evidencia.actividad.codigo)
        self.assertContains(respuesta, url("archivo_evidencia", self.evidencia.pk))
        self.assertEqual(self.estado(), Evidencia.Estado.PENDIENTE)  # GET no cambia nada

    def test_aprobar(self):
        respuesta = self.client.post(
            url("validar", self.evidencia.pk), {"accion": "aprobar"})
        self.assertRedirects(
            respuesta, url("cola_validacion"), fetch_redirect_response=False)
        self.assertEqual(self.estado(), Evidencia.Estado.APROBADA)
        self.assertEqual(self.evidencia.validaciones.count(), 1)

    def test_rechazar_con_motivo(self):
        self.client.post(
            url("validar", self.evidencia.pk),
            {"accion": "rechazar", "observacion": "No se ve el lugar"})
        self.assertEqual(self.estado(), Evidencia.Estado.RECHAZADA)
        self.assertEqual(self.evidencia.observacion, "No se ve el lugar")

    def test_rechazar_sin_motivo_vuelve_al_formulario(self):
        respuesta = self.client.post(
            url("validar", self.evidencia.pk), {"accion": "rechazar", "observacion": " "})
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.estado(), Evidencia.Estado.PENDIENTE)
        self.assertFalse(self.evidencia.validaciones.exists())

    def test_accion_desconocida_es_400(self):
        respuesta = self.client.post(url("validar", self.evidencia.pk), {"accion": "borrar"})
        self.assertEqual(respuesta.status_code, 400)
        self.assertEqual(self.estado(), Evidencia.Estado.PENDIENTE)

    def test_no_se_resuelve_dos_veces(self):
        self.client.post(url("validar", self.evidencia.pk), {"accion": "aprobar"})
        respuesta = self.client.post(
            url("validar", self.evidencia.pk), {"accion": "rechazar", "observacion": "x"})
        self.assertEqual(respuesta.status_code, 409)
        self.assertEqual(self.estado(), Evidencia.Estado.APROBADA)

    def test_un_delegado_de_otra_delegacion_no_ve_ni_valida(self):
        self.entrar(self.delegado_ajeno)
        self.assertEqual(self.client.get(url("validar", self.evidencia.pk)).status_code, 404)
        respuesta = self.client.post(url("validar", self.evidencia.pk), {"accion": "aprobar"})
        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(self.estado(), Evidencia.Estado.PENDIENTE)

    def test_el_detalle_permite_volver_a_la_cola(self):
        respuesta = self.client.get(url("validar", self.evidencia.pk))
        self.assertContains(respuesta, url("cola_validacion"))


class HistorialDeValidaciones(BaseVistas):
    def test_el_delegado_ve_solo_las_decisiones_de_su_delegacion(self):
        propia = self.crear_evidencia()
        propia.aprobar(self.delegado)
        ajena = self.evidencia_ajena()
        ajena.aprobar(self.delegado_ajeno)
        self.entrar(self.delegado)
        respuesta = self.client.get(url("historial_validaciones"))
        self.assertContains(respuesta, propia.actividad.codigo)
        self.assertNotContains(respuesta, ajena.actividad.codigo)
    def test_cada_decision_enlaza_al_detalle_de_su_evidencia(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        self.entrar(self.delegado)
        respuesta = self.client.get(url("historial_validaciones"))
        self.assertContains(respuesta, url("validar", evidencia.pk))
        


class ArchivoDeEvidencia(BaseVistas):
    def contenido(self, respuesta):
        return b"".join(respuesta.streaming_content)

    def test_dueno_y_delegado_de_la_delegacion_reciben_la_imagen(self):
        evidencia = self.crear_evidencia()
        for usuario in (self.funcionario, self.delegado):
            with self.subTest(usuario=usuario.rol):
                self.entrar(usuario)
                respuesta = self.client.get(url("archivo_evidencia", evidencia.pk))
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta["Content-Type"], "image/png")
                self.assertTrue(self.contenido(respuesta).startswith(b"\x89PNG"))

    def test_los_demas_no_acceden(self):
        evidencia = self.crear_evidencia()
        for usuario in (self.companero, self.funcionario_b, self.delegado_ajeno):
            with self.subTest(usuario=usuario.email):
                self.entrar(usuario)
                respuesta = self.client.get(url("archivo_evidencia", evidencia.pk))
                self.assertEqual(respuesta.status_code, 404)
