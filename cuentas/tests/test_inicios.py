"""Inicios de Coordinador, Delegado y Funcionario con cifras reales."""
from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades, crear_asignacion
from indicadores.models import MetaItem
from organizacion.tests.test_navegacion import EnlacesNavbar


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class InicioConDatosTests(BaseActividades):
    def setUp(self):
        MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=4, peso=100)
        crear_asignacion(self.funcionario, self.item, objetivo=4)

    def inicio(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(reverse('cuentas:inicio'), follow=True)

    def test_ningun_inicio_muestra_guiones(self):
        for usuario in (self.funcionario, self.delegado, self.coordinador):
            with self.subTest(rol=usuario.rol):
                self.assertNotContains(self.inicio(usuario), '<div class="n">—</div>')

    def test_todos_comparten_el_mismo_cumplimiento(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        actividad = evidencia.actividad
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo='ejecucion', beneficiario='otro', puntuar=True)  # 1 de 4 = 25 %
        for usuario in (self.funcionario, self.delegado, self.coordinador):
            with self.subTest(rol=usuario.rol):
                self.assertContains(self.inicio(usuario), '<div class="n">25%</div>')

    def test_pendientes_y_rechazadas(self):
        self.crear_evidencia()
        self.crear_evidencia().rechazar(self.delegado, 'Foto borrosa')
        r = self.inicio(self.funcionario)
        self.assertContains(r, '<div class="n">1</div><div class="l">Actividades por validar</div>', html=True)
        self.assertContains(r, '<div class="n">1</div><div class="l">Evidencias a corregir</div>', html=True)
        self.assertContains(self.inicio(self.delegado),
                            '<div class="n">1</div><div class="l">Evidencias por validar</div>', html=True)

    def test_inicio_enlaza_funcionarios_y_lista_delegaciones_e_items(self):
        inicio = self.inicio(self.delegado)
        destino = reverse('cuentas:funcionarios_list')
        self.assertIn((destino, 'Funcionarios'), EnlacesNavbar(inicio.content.decode()).enlaces)
        self.assertContains(self.client.get(destino), self.funcionario.get_full_name())
        self.assertContains(self.inicio(self.coordinador), self.delegacion.nombre)
        self.assertContains(self.inicio(self.funcionario), self.item.nombre)

    def test_sin_periodo_abierto_no_falla(self):
        self.periodo.abierto = False
        self.periodo.save()
        for usuario in (self.funcionario, self.delegado, self.coordinador):
            with self.subTest(rol=usuario.rol):
                r = self.inicio(usuario)
                self.assertEqual(r.status_code, 200)
                self.assertContains(r, 'No hay un período abierto.')
