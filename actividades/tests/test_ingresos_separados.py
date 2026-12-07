"""Contratos públicos del ingreso separado y sus rutas heredadas."""
from datetime import timedelta
from unittest.mock import patch

from django.urls import reverse

from actividades.cupos import resumen_cupo_diario
from actividades.models import Actividad, Solicitud

from .base import HOY, imagen_png
from .test_ingreso_diseno import Marcado
from .test_vistas import BaseVistas, url


class IngresosSeparados(BaseVistas):
    def setUp(self) -> None:
        """Fija el día local para probar el límite de la actividad."""
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))
        self.entrar(self.funcionario)

    def test_tubo_ofrece_dos_entradas(self) -> None:
        """Las entradas visibles tienen destinos y campos distintos."""
        actividad = url("actividad_realizada")
        compromiso = url("compromiso_nuevo")
        respuesta = self.client.get(reverse("agenda:tubo"))
        self.assertContains(respuesta, f'href="{actividad}"')
        self.assertContains(respuesta, f'href="{compromiso}"')
        respuesta = self.client.get(actividad)
        self.assertContains(respuesta, f'max="{HOY.isoformat()}"')
        self.assertNotContains(respuesta, 'name="dependencia"')
        respuesta = self.client.get(compromiso)
        self.assertContains(respuesta, 'name="fecha_limite"')
        self.assertContains(respuesta, 'data-vinculo-comunal')
        self.assertNotContains(respuesta, 'name="funcionario"')

    def test_actividad_rechaza_futuro_y_guarda_sin_publicar(self) -> None:
        """El servidor rechaza el futuro; el POST del botón retirado ya no publica.

        T2b: la entrada separada registró sin destino al Tubo: el POST que aún
        trae ``accion_guardado=tubo`` se guarda como actividad común y queda
        solo en Mis actividades, sin comportamiento antiguo.
        """
        ruta = url("actividad_realizada")
        datos = self.datos(fecha=(HOY + timedelta(days=1)).isoformat(), foto="")
        self.assertContains(self.client.post(ruta, datos), "La actividad realizada no admite fechas futuras.")
        self.assertFalse(Actividad.objects.exists())
        self.assertFalse(Solicitud.objects.exists())
        datos.update(fecha=HOY.isoformat(), accion_guardado="tubo")
        respuesta = self.client.post(ruta, datos)
        self.assertRedirects(respuesta, url("mis_actividades"), fetch_redirect_response=False)
        actividad = Actividad.objects.get()
        self.assertFalse(actividad.ingresa_agenda)
        contenido_tubo = self.client.get(reverse("agenda:tubo")).content.decode()
        self.assertNotIn(actividad.descripcion, contenido_tubo)

    def test_compromiso_propio_con_foto(self) -> None:
        """El compromiso conserva dueño y revisión de foto, sin crear actividad."""
        fecha = self.periodo.fecha_fin + timedelta(days=1)
        datos = self.datos(fecha_limite=fecha.isoformat(), funcionario=self.companero.pk,
                           foto=imagen_png())
        respuesta = self.client.post(url("compromiso_nuevo"), datos)
        solicitud = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk), fetch_redirect_response=False)
        self.assertEqual(solicitud.funcionario, self.funcionario)
        self.assertEqual(solicitud.fecha_limite, fecha)
        self.assertEqual(solicitud.estado, "por_verificar")
        self.assertFalse(Actividad.objects.exists())

    def test_compromiso_rechaza_fecha_vencida(self) -> None:
        """La fecha límite de compromiso exige hoy o una fecha futura.

        Reporte del usuario (T10): el formulario aceptaba una fecha pasada;
        el servidor debe rechazarla y no crear la solicitud.
        """
        vencida = (HOY - timedelta(days=1)).isoformat()
        datos = self.datos(fecha_limite=vencida)
        respuesta = self.client.post(url("compromiso_nuevo"), datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("fecha_limite", respuesta.context["form"].errors)
        self.assertFalse(Solicitud.objects.exists())
        hoy = HOY.isoformat()
        datos = self.datos(fecha_limite=hoy)
        respuesta = self.client.post(url("compromiso_nuevo"), datos)
        self.assertEqual(Solicitud.objects.get().fecha_limite, HOY)

    def test_delegado_no_asigna_fuera_de_su_delegacion(self) -> None:
        """Una asignación manipulada no crea registros; la asignación local sí."""
        self.entrar(self.delegado)
        ruta = url("compromiso_nuevo")
        datos = self.datos(fecha_limite=(HOY + timedelta(days=1)).isoformat(), foto="",
                           funcionario=self.funcionario_b.pk, item=self.item_otra_delegacion.pk)
        respuesta = self.client.post(ruta, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("funcionario", respuesta.context["form"].errors)
        self.assertIn("item", respuesta.context["form"].errors)
        self.assertFalse(Solicitud.objects.exists())
        self.assertFalse(Actividad.objects.exists())
        datos.update(funcionario=self.funcionario.pk, item=self.item.pk)
        respuesta = self.client.post(ruta, datos)
        solicitud = Solicitud.objects.get(funcionario=self.funcionario)
        self.assertRedirects(respuesta, url("solicitud_detalle", solicitud.pk), fetch_redirect_response=False)

    def test_permisos_de_las_entradas(self) -> None:
        """Las rutas no amplían los roles autorizados."""
        self.client.logout()
        for nombre in ("actividad_realizada", "compromiso_nuevo"):
            ruta = url(nombre)
            self.assertRedirects(self.client.get(ruta), f'{reverse("cuentas:login")}?next={ruta}',
                                 fetch_redirect_response=False)
        self.entrar(self.delegado)
        self.assertEqual(self.client.get(url("actividad_realizada")).status_code, 403)
        self.entrar(self.coordinador)
        self.assertEqual(self.client.get(url("compromiso_nuevo")).status_code, 403)

    def test_legacy_iso_sigue_despachando_por_fecha(self) -> None:
        """Las dos rutas previas aceptan los formatos ISO que ya recibían."""
        futura = (HOY + timedelta(days=1)).isoformat()
        respuesta = self.client.post(url("registrar"), self.datos(fecha=futura, foto=""))
        primera = Solicitud.objects.get()
        self.assertRedirects(respuesta, url("solicitud_detalle", primera.pk), fetch_redirect_response=False)
        datos = self.datos(fecha_limite=futura, junta_vecinos="Junta histórica", foto="")
        del datos["fecha"]
        respuesta = self.client.post(url("solicitud_nueva"), datos)
        segunda = Solicitud.objects.get(junta_vecinos="Junta histórica")
        self.assertRedirects(respuesta, url("solicitud_detalle", segunda.pk), fetch_redirect_response=False)
        self.assertFalse(Actividad.objects.exists())


class DisenoCompromisoSeparado(BaseVistas):
    """S5: el compromiso separado usa la misma pantalla guiada de la actividad."""

    def setUp(self) -> None:
        """Fija el día local para que la píldora del cupo sea estable."""
        self.enterContext(patch("django.utils.timezone.localdate", return_value=HOY))

    def tarjetas(self, respuesta):
        """Devuelve los atributos de los fieldsets tarjeta del HTML."""
        html = Marcado(respuesta.content.decode())
        return [a for t, a in html.nodos if t == "fieldset" and "ingreso-tarjeta" in (a.get("class") or "")]

    def test_compromiso_propio_moja_el_ingreso_guiado(self) -> None:
        """El alta propia comparte cabecera, cupo, tarjetas, resumen y botones."""
        self.entrar(self.funcionario)
        cupo = resumen_cupo_diario(self.funcionario.pk)
        respuesta = self.client.get(url("compromiso_nuevo"))
        self.assertEqual(respuesta.status_code, 200)
        # Cabecera con migaja de vuelta a El Tubo y píldora del cupo real.
        self.assertContains(respuesta, "ingreso-miga")
        self.assertContains(respuesta, 'aria-current="page"')
        self.assertContains(respuesta, f'href="{reverse("agenda:tubo")}"')
        self.assertContains(respuesta, "Cupo diario")
        self.assertContains(respuesta, f"{cupo['restantes']} de {cupo['limite']} disponibles",
                            msg_prefix="La píldora no muestra resumen_cupo_diario: ")
        # Tres tarjetas numeradas en el mismo orden de la actividad.
        self.assertEqual(len(self.tarjetas(respuesta)), 3)
        contenido = respuesta.content.decode()
        for numero in (1, 2, 3):
            self.assertIn(f'data-insignia="{numero}"', contenido)
        self.assertContains(respuesta, "Fecha, ítem y descripción")
        self.assertContains(respuesta, "Evidencia fotográfica")
        # Tarjeta de campos reutilizada con el vínculo comunal y su ícono.
        self.assertContains(respuesta, "name=\"fecha_limite\"")
        self.assertContains(respuesta, "data-vinculo-comunal")
        self.assertContains(respuesta, "ingreso-vinculo-icono")
        # Resumen del lado derecho con datos reales.
        self.assertContains(respuesta, "id=\"ingreso-resumen\"")
        for clave in ("funcionario", "delegacion", "item", "evidencia"):
            self.assertContains(respuesta, f'data-resumen="{clave}"')
        self.assertContains(respuesta, "Sin evidencia adjunta")
        # Misma fila de botones, sin dobles destinos ni asignación ajena.
        self.assertContains(respuesta, "Ingresar compromiso")
        self.assertNotContains(respuesta, "name=\"accion_guardado\"")
        self.assertNotContains(respuesta, "name=\"funcionario\"")

    def test_compromiso_delegado_sin_tarjeta_de_evidencia(self) -> None:
        """Sin foto en el alta delegada: dos tarjetas y resumen sin evidencia."""
        self.entrar(self.delegado)
        respuesta = self.client.get(url("compromiso_nuevo"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(self.tarjetas(respuesta)), 2)
        self.assertContains(respuesta, "Cupo diario")
        self.assertContains(respuesta, "name=\"funcionario\"")
        self.assertContains(respuesta, "name=\"junta_vecinos\"")
        self.assertNotContains(respuesta, "Evidencia fotográfica")
        self.assertNotContains(respuesta, "name=\"foto\"")
        self.assertNotContains(respuesta, "data-resumen=\"evidencia\"")

    def test_entrada_asignada_legada_conserva_su_interfaz(self) -> None:
        """El contexto de solicitud accesorio mantiene su pantalla cableada."""
        self.entrar(self.delegado)
        respuesta = self.client.get(url("solicitud_nueva"))
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertContains(respuesta, "ui-panel--form")
        self.assertContains(respuesta, "Asignación")
        self.assertNotIn("ingreso-tarjeta", contenido)
        self.assertNotIn("ingreso-cupo", contenido)
        self.assertContains(respuesta, "name=\"fecha_limite\"")
