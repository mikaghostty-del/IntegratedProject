"""Inicio del Administrador con datos reales y pantalla «Mi cuenta» rediseñada."""
from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class PanelAdministradorTests(BaseActividades):
    def inicio(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(reverse('cuentas:inicio'), follow=True)

    def test_muestra_cifras_reales_en_vez_de_guiones(self):
        Delegacion.objects.create(nombre='Antigua', activa=False)
        Cargo.objects.create(nombre='Antiguo', activo=False)
        r = self.inicio(self.administrador)
        self.assertContains(r, 'Delegaciones activas · de 3')       # 2 activas de la base + 1 inactiva creada aquí
        self.assertContains(r, 'Cargos activos · de 3')
        self.assertContains(r, 'Usuarios activos · de 5')
        self.assertContains(r, self.periodo.nombre)                  # período abierto
        self.assertContains(r, '01-10-2026 al 31-12-2026')
        self.assertNotContains(r, '<div class="n">—</div>')

    def test_sin_periodo_abierto_lo_dice_y_ofrece_abrir_uno(self):
        self.periodo.abierto = False
        self.periodo.save()
        r = self.inicio(self.administrador)
        self.assertContains(r, 'Ninguno')
        self.assertContains(r, reverse('indicadores:periodos'))

    def test_ultimos_cambios_registrados(self):
        self.assertContains(self.inicio(self.administrador), 'Todavía no hay cambios registrados.')
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad).aprobar(self.delegado)
        r = self.inicio(self.administrador)
        self.assertContains(r, actividad.codigo)
        self.assertContains(r, 'Evidencia aprobada')
        self.assertContains(r, 'Aprobó la evidencia')
        self.assertNotContains(r, 'Todavía no hay cambios registrados.')

    def test_accesos_rapidos_a_los_mantenedores(self):
        html = self.inicio(self.administrador).content.decode()
        for nombre in ('cuentas:usuarios_list', 'organizacion:delegacion_list', 'organizacion:cargo_list',
                       'indicadores:metas', 'indicadores:periodos'):
            with self.subTest(destino=nombre):
                self.assertIn(f'class="card act" href="{reverse(nombre)}"', html)

    def test_otros_roles_no_ven_el_resumen_del_administrador(self):
        self.crear_evidencia(self.crear_actividad())
        for usuario in (self.funcionario, self.delegado, self.coordinador):
            with self.subTest(rol=usuario.rol):
                self.assertNotContains(self.inicio(usuario), 'Últimos cambios registrados')


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MiCuentaTests(BaseActividades):
    def abrir(self, usuario):
        self.client.force_login(usuario)
        return self.client.get(reverse('cuentas:mi_cuenta'))

    def test_se_llama_mi_cuenta_y_muestra_los_datos_en_tarjetas(self):
        for usuario in (self.administrador, self.delegado, self.funcionario):
            with self.subTest(rol=usuario.rol):
                r = self.abrir(usuario)
                self.assertContains(r, '<h2>Mi cuenta</h2>', html=True)
                self.assertNotContains(r, '<h2 id="perfil-titulo">Perfil</h2>', html=True)
                self.assertContains(r, usuario.email)
                self.assertContains(r, usuario.get_full_name())
                self.assertContains(r, usuario.get_rol_display())
                self.assertContains(r, 'class="mcu-av"')               # avatar con las iniciales
                self.assertContains(r, 'Estos datos son de consulta.')

    def test_sin_delegacion_ni_cargo_dice_sin_asignar(self):
        self.assertContains(self.abrir(self.administrador), 'Sin asignar')

    def test_el_formulario_de_contrasena_sigue_completo(self):
        r = self.abrir(self.funcionario)
        for campo in ('old_password', 'new_password1', 'new_password2'):
            self.assertContains(r, f'name="{campo}"')
        self.assertContains(r, 'Cambiar contraseña')
