"""Altas y cierre simultáneos en MySQL, con una instantánea previa al bloqueo."""

from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Event
from unittest import skipUnless
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase, override_settings

from beneficios.cierre_cobertura import cerrar
from beneficios.cupos import bloquear_festividad
from beneficios.models import COBERTURA_CERRADA, CierreCobertura, Inscripcion

from .base import HOY
from .test_cierre_cobertura import BaseCierreCobertura, rut


@skipUnless(connection.vendor == 'mysql', 'Requiere un servidor MySQL aislado.')
class ConcurrenciaCoberturaMysqlTests(TransactionTestCase):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        media = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(MEDIA_ROOT=media))
        BaseCierreCobertura.setUpTestData()
        self.datos = BaseCierreCobertura()

    def _en_paralelo(self, primero, segundo):
        """Fija una instantánea en la segunda conexión antes del primer commit."""
        vista_fijada = Event()
        fixture = self.datos

        def ejecutar_segundo():
            try:
                with connections['default'].cursor() as cursor:
                    cursor.execute('SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ')
                    cursor.execute('SET SESSION innodb_lock_wait_timeout = 8')
                with transaction.atomic():
                    Inscripcion.objects.filter(cobertura_id=fixture.cobertura.pk).count()
                    vista_fijada.set()
                    return segundo()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as ejecutor:
            with transaction.atomic():
                bloquear_festividad(fixture.festividad.pk)
                resultado = ejecutor.submit(ejecutar_segundo)
                self.assertTrue(vista_fijada.wait(timeout=8))
                primero()
            return resultado.result(timeout=15)

    def _alta(self, cuerpo):
        f = self.datos
        return f.crear_inscripcion(
            cobertura=f.cobertura, creado_por=f.funcionario,
            persona=f.crear_persona(rut=rut(cuerpo)))

    def _cerrar(self, items):
        f = self.datos
        return cerrar(f.cobertura, actor=f.delegado, items=items)

    def test_cierre_incluye_el_alta_confirmada_antes_del_bloqueo(self):
        f = self.datos
        self._en_paralelo(lambda: self._alta(17020001),
                          lambda: self._cerrar({f.cargo.pk: f.item}))
        cierre = CierreCobertura.objects.get(cobertura=f.cobertura)
        self.assertEqual(list(cierre.funcionarios.values_list('funcionario_id', flat=True)),
                         [f.funcionario.pk])
        self.assertEqual(Inscripcion.objects.filter(cobertura=f.cobertura).count(), 1)

    def test_alta_rechaza_el_cierre_confirmado_antes_del_bloqueo(self):
        f = self.datos
        with self.assertRaisesMessage(ValidationError, COBERTURA_CERRADA):
            self._en_paralelo(lambda: self._cerrar({}), lambda: self._alta(17020002))
        self.assertTrue(CierreCobertura.objects.filter(cobertura=f.cobertura).exists())
        self.assertFalse(Inscripcion.objects.filter(cobertura=f.cobertura).exists())

    def test_dos_altas_compiten_por_el_ultimo_cupo_global(self):
        f = self.datos
        f.festividad.cupo = 1
        f.festividad.save()
        with self.assertRaisesMessage(ValidationError, 'alcanzó su cupo'):
            self._en_paralelo(lambda: self._alta(17020003), lambda: self._alta(17020004))
        self.assertEqual(Inscripcion.objects.filter(festividad=f.festividad).count(), 1)
