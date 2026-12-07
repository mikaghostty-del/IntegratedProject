"""Admisión pública con datos y medios aislados."""
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.timezone import localdate as fecha_local_real
from django.test import TransactionTestCase
from django.db import connections
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from actividades import gestion_solicitudes as gestion
from actividades.models import Actividad, Solicitud
from actividades.servicios import asignar_actividad
from .base import HOY, imagen_png
from .test_vistas import BaseVistas, url

MENSAJE = "El funcionario alcanzó el límite de 7 registros por día de carga."


class CupoDiarioHTTP(BaseVistas):
    def setUp(self):
        self.entrar(self.funcionario)
        self.enterContext(patch("django.utils.timezone.now", return_value=datetime(2026, 10, 15, 15, tzinfo=dt_timezone.utc)))

    def enviar(self, futura=False, **cambios):
        datos = self.datos(fecha=(HOY + timedelta(days=1) if futura else HOY).isoformat(), foto="")
        datos.update(cambios)
        return self.client.post(url("registrar"), datos)

    def usados(self):
        from actividades.models import CupoDiario
        return list(CupoDiario.objects.order_by("funcionario_id", "dia").values_list("usados", flat=True))

    def test_inicio_muestra_cupo_propio_del_dia_de_carga(self):
        from django.urls import reverse

        inicio = reverse("cuentas:inicio")
        limite = "Límite diario: 7 registros"
        self.assertContains(self.client.get(inicio), limite)
        self.assertContains(self.client.get(inicio), "Te quedan 7 de 7 registros hoy.")
        self.crear_actividad()  # registro de hoy sin contador inicializado
        self.assertContains(self.client.get(inicio), "Te quedan 6 de 7 registros hoy.")
        self.assertEqual(self.usados(), [])  # consultar el indicador no crea el contador

        for n in range(6):
            self.assertEqual(self.enviar(futura=bool(n % 2)).status_code, 302)
        self.assertContains(self.client.get(inicio), "Te quedan 0 de 7 registros hoy.")
        self.assertContains(self.enviar(), MENSAJE)

        self.entrar(self.companero)
        self.assertContains(self.client.get(inicio), "Te quedan 7 de 7 registros hoy.")
        self.entrar(self.delegado)
        self.assertNotContains(self.client.get(inicio), limite)

    def test_siete_mixtos_y_octavo_sin_archivos(self):
        for n in range(7):
            self.assertEqual(self.enviar(futura=bool(n % 2)).status_code, 302)
        Actividad.objects.update(ingresa_agenda=False)  # ocultar no devuelve cupo
        archivos = set(Path(settings.MEDIA_ROOT).rglob("*"))
        respuesta = self.enviar(foto=imagen_png())
        self.assertContains(respuesta, MENSAJE)
        self.assertEqual(Actividad.objects.count(), 4)
        self.assertEqual(Solicitud.objects.count(), 3)
        self.assertEqual(self.usados(), [7])
        self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*")), archivos)

    def test_delegado_y_propio_comparten_destinatario(self):
        for _ in range(6):
            asignar_actividad(self.delegado, Actividad(funcionario=self.funcionario,
                item=self.item, fecha=HOY, descripcion="Asignada"))
        self.assertEqual(self.enviar().status_code, 302)
        with self.assertRaisesMessage(ValidationError, MENSAJE):
            gestion.registrar(self.delegado, Solicitud(funcionario=self.funcionario,
                item=self.item, fecha_limite=HOY, descripcion="Futura", contacto="Vecino"))
        self.assertEqual(Actividad.objects.count(), 7)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(self.usados(), [7])

    def test_otro_funcionario_independiente(self):
        for _ in range(7):
            self.enviar()
        self.entrar(self.companero)
        self.assertEqual(self.enviar().status_code, 302)
        self.assertEqual(sorted(self.usados()), [1, 7])

    def test_invalido_no_deja_cupo_ni_archivos(self):
        archivos = set(Path(settings.MEDIA_ROOT).rglob("*"))
        respuesta = self.enviar(descripcion="", foto=imagen_png())
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].errors)
        self.assertEqual(self.usados(), [])
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)
        self.assertEqual(set(Path(settings.MEDIA_ROOT).rglob("*")), archivos)

    def test_existentes_hoy_se_respetan(self):
        for _ in range(7):
            self.crear_actividad()
        self.assertContains(self.enviar(), MENSAJE)
        self.assertEqual(Actividad.objects.count(), 7)
        self.assertEqual(self.usados(), [])  # el rechazo revierte también la inicialización

    def test_conversion_evidencia_y_correccion_no_cobran(self):
        self.assertEqual(self.enviar(futura=True, foto=imagen_png()).status_code, 302)
        solicitud = Solicitud.objects.get()
        gestion.revisar(self.delegado, solicitud.pk, solicitud.revision, "aprobar")
        # Una segunda actividad agota el camino de evidencia inicial y corrección.
        self.assertEqual(self.enviar().status_code, 302)
        from actividades.servicios import entregar_evidencia
        evidencia = entregar_evidencia(self.funcionario, Actividad.objects.latest("pk"), imagen_png())
        evidencia.rechazar(self.delegado, "Corregir")
        evidencia.corregir(self.funcionario, imagen_png("corregida.png"))
        self.assertEqual(self.usados(), [2])
        self.assertEqual(Actividad.objects.count(), 2)

    def test_inicializacion_excluye_conversion_preexistente(self):
        from actividades.models import CupoDiario
        actividad = self.crear_actividad()
        Solicitud.objects.create(funcionario=self.funcionario, creador=self.delegado,
            item=self.item, fecha_limite=HOY, descripcion="Original", contacto="Vecino",
            actividad=actividad, estado=Solicitud.Estado.REALIZADO)
        self.assertEqual(self.enviar().status_code, 302)
        self.assertEqual(CupoDiario.objects.get().usados, 2)
        self.assertEqual(Actividad.objects.count(), 2)
        self.assertEqual(Solicitud.objects.count(), 1)

    def test_asignacion_invalida_revierte_reclamacion(self):
        with self.assertRaises(ValidationError):
            asignar_actividad(self.delegado, Actividad(funcionario=self.funcionario,
                item=self.item, fecha=HOY, descripcion=""))
        self.assertEqual(self.usados(), [])
        self.assertEqual(Actividad.objects.count(), 0)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_sabado_domingo_y_medianoche_local(self):
        # UTC domingo 02:59 todavía es sábado en Santiago en octubre.
        with patch("django.utils.timezone.localdate", wraps=fecha_local_real):
            with patch("django.utils.timezone.now", return_value=datetime(2026, 10, 18, 2, 59, tzinfo=dt_timezone.utc)):
                for _ in range(7):
                    self.assertEqual(self.enviar().status_code, 302)
            with patch("django.utils.timezone.now", return_value=datetime(2026, 10, 18, 3, 0, tzinfo=dt_timezone.utc)):
                self.assertEqual(self.enviar().status_code, 302)
        self.assertEqual(sorted(self.usados()), [1, 7])


class CupoConcurrente(TransactionTestCase):
    def test_conexiones_reales_limite_y_conflicto_controlado(self):
        from .base import BaseActividades
        from actividades.models import CupoDiario
        BaseActividades.setUpTestData.__func__(self.__class__)
        # Sembrar seis admisiones originales: solo queda una plaza.
        for _ in range(6):
            gestion.registrar(self.delegado, Solicitud(funcionario=self.funcionario,
                item=self.item, fecha_limite=HOY, descripcion="Previa", contacto="Vecino"))
        barrera = Barrier(2)

        def enviar():
            connections.close_all()
            try:
                barrera.wait(timeout=5)
                try:
                    gestion.registrar(self.delegado, Solicitud(funcionario=self.funcionario,
                        item=self.item, fecha_limite=HOY, descripcion="Concurrente", contacto="Vecino"))
                    return "creada"
                except ValidationError as error:
                    return error.messages[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as ejecutor:
            resultados = list(ejecutor.map(lambda _: enviar(), range(2)))
        self.assertLessEqual(resultados.count("creada"), 1)
        self.assertTrue(all(r in ("creada", MENSAJE,
            "El cupo está siendo utilizado. Recargue antes de reintentar.") for r in resultados))
        self.assertEqual(Solicitud.objects.count(), 6 + resultados.count("creada"))
        self.assertEqual(CupoDiario.objects.get().usados, Solicitud.objects.count())
