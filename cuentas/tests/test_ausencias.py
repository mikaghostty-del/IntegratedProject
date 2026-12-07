from datetime import date
from django.test import TestCase
from django.urls import reverse

from cuentas.models import Ausencia, Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion


class AusenciasTestCase(TestCase):
    def setUp(self):
        self.delegacion_a = Delegacion.objects.create(nombre="Delegación Norte", activa=True)
        self.delegacion_b = Delegacion.objects.create(nombre="Delegación Sur", activa=True)

        self.cargo = Cargo.objects.create(nombre="Gestor Social", activo=True)

        self.delegado = Usuario.objects.create_user(
            email="delegado.norte@example.com", password="Ensayo-Ausen_8046!",
            first_name="Carlos", last_name="Delegado",
            rol=Rol.DELEGADO, delegacion=self.delegacion_a,
        )
        self.delegado_sur = Usuario.objects.create_user(
            email="delegado.sur@example.com", password="Ensayo-Ausen_8046!",
            first_name="Diana", last_name="Sur",
            rol=Rol.DELEGADO, delegacion=self.delegacion_b,
        )
        self.funcionario = Usuario.objects.create_user(
            email="funcionario.norte@example.com", password="Ensayo-Ausen_8046!",
            first_name="Ana", last_name="Funcionaria",
            rol=Rol.FUNCIONARIO, delegacion=self.delegacion_a, cargo=self.cargo,
        )
        self.funcionario_sur = Usuario.objects.create_user(
            email="funcionario.sur@example.com", password="Ensayo-Ausen_8046!",
            first_name="Beto", last_name="Sur",
            rol=Rol.FUNCIONARIO, delegacion=self.delegacion_b, cargo=self.cargo,
        )
        self.coordinador = Usuario.objects.create_user(
            email="coordinador@example.com", password="Ensayo-Ausen_8046!",
            first_name="Coord", last_name="General",
            rol=Rol.COORDINADOR,
        )
        self.admin = Usuario.objects.create_superuser(
            email="admin@example.com", password="Ensayo-Ausen_8046!",
            first_name="Admin", last_name="Sistema",
            rol=Rol.ADMINISTRADOR, is_staff=True, is_superuser=True,
        )

    def test_crear_ausencia_valida(self):
        ausencia = Ausencia.objects.create(
            funcionario=self.funcionario,
            motivo=Ausencia.Motivo.VACACIONES,
            fecha_inicio=date(2026, 11, 15),
            dias=5,
            observaciones="Vacaciones programadas",
            registrado_por=self.delegado,
        )
        self.assertEqual(ausencia.motivo, "vacaciones")
        self.assertEqual(ausencia.fecha_fin, date(2026, 11, 19))
        self.assertIn("Ana Funcionaria", str(ausencia))

    def test_delegado_ve_boton_ausencias_en_funcionarios(self):
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        respuesta = self.client.get(reverse("cuentas:funcionarios_list"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, reverse("cuentas:ausencias_list"))
        self.assertContains(respuesta, "Ausencias")

    def test_delegado_registra_ausencia_exitosamente(self):
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        url = reverse("cuentas:ausencia_crear")
        datos = {
            "funcionario": self.funcionario.pk,
            "motivo": "licencia_medica",
            "fecha_inicio": "2026-11-10",
            "dias": 3,
            "observaciones": "Reposo médico",
        }
        respuesta = self.client.post(url, datos, follow=True)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(Ausencia.objects.filter(funcionario=self.funcionario, motivo="licencia_medica").exists())

    def test_delegado_no_puede_registrar_funcionario_de_otra_delegacion(self):
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        url = reverse("cuentas:ausencia_crear")
        datos = {
            "funcionario": self.funcionario_sur.pk,
            "motivo": "vacaciones",
            "fecha_inicio": "2026-11-10",
            "dias": 5,
        }
        respuesta = self.client.post(url, datos)
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Ausencia.objects.filter(funcionario=self.funcionario_sur).exists())
        self.assertEqual(
            [error.code for error in respuesta.context["form"].errors.as_data()["funcionario"]],
            ["invalid_choice"],
        )

    def test_coordinador_y_administrador_pueden_ver_todas_las_ausencias(self):
        Ausencia.objects.create(
            funcionario=self.funcionario, motivo=Ausencia.Motivo.VACACIONES,
            fecha_inicio=date(2026, 11, 1), dias=2, registrado_por=self.delegado,
        )
        Ausencia.objects.create(
            funcionario=self.funcionario_sur, motivo=Ausencia.Motivo.DIA_ADMINISTRATIVO,
            fecha_inicio=date(2026, 11, 2), dias=1, registrado_por=self.delegado_sur,
        )

        # Coordinador
        self.client.login(email="coordinador@example.com", password="Ensayo-Ausen_8046!")
        resp = self.client.get(reverse("cuentas:ausencias_list"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["total_ausencias"], 2)

        # Delegado solo ve la suya
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        resp_del = self.client.get(reverse("cuentas:ausencias_list"))
        self.assertEqual(resp_del.status_code, 200)
        self.assertEqual(resp_del.context["total_ausencias"], 1)

    def test_admin_y_coordinador_no_pueden_registrar_ni_eliminar_ausencias(self):
        ausencia = Ausencia.objects.create(
            funcionario=self.funcionario, motivo=Ausencia.Motivo.VACACIONES,
            fecha_inicio=date(2026, 11, 1), dias=2, registrado_por=self.delegado,
        )

        for correo in ("admin@example.com", "coordinador@example.com"):
            self.client.login(email=correo, password="Ensayo-Ausen_8046!")
            # No pueden entrar a crear
            resp_crear = self.client.get(reverse("cuentas:ausencia_crear"))
            self.assertEqual(resp_crear.status_code, 403)
            # No pueden eliminar
            resp_elim = self.client.post(reverse("cuentas:ausencia_eliminar", args=[ausencia.pk]))
            self.assertEqual(resp_elim.status_code, 403)

    def test_motivo_otro_requiere_observaciones(self):
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        url = reverse("cuentas:ausencia_crear")
        # Sin observaciones con motivo otro -> falla
        datos_sin_obs = {
            "funcionario": self.funcionario.pk,
            "motivo": "otro",
            "fecha_inicio": "2026-11-20",
            "dias": 2,
            "observaciones": "",
        }
        resp = self.client.post(url, datos_sin_obs)
        self.assertEqual(resp.status_code, 200)
        self.assertFormError(resp.context["form"], "observaciones", 'Debe ingresar una descripción u observaciones obligatoriamente cuando el motivo es "Otro...".')

        # Con observaciones con motivo otro -> éxito
        datos_con_obs = dict(datos_sin_obs, observaciones="Permiso especial municipal")
        resp_ok = self.client.post(url, datos_con_obs, follow=True)
        self.assertEqual(resp_ok.status_code, 200)
        self.assertTrue(Ausencia.objects.filter(funcionario=self.funcionario, motivo="otro").exists())

    def test_solapamiento_de_ausencias_rechazado(self):
        Ausencia.objects.create(
            funcionario=self.funcionario, motivo=Ausencia.Motivo.VACACIONES,
            fecha_inicio=date(2026, 11, 10), dias=5, registrado_por=self.delegado,
        )  # Rango: 10 al 14 de noviembre

        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        url = reverse("cuentas:ausencia_crear")

        # Intento de solapamiento: del 12 al 16 (cruza 12, 13, 14)
        datos = {
            "funcionario": self.funcionario.pk,
            "motivo": "dia_libre",
            "fecha_inicio": "2026-11-12",
            "dias": 4,
        }
        resp = self.client.post(url, datos)
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "se solapa")

    def test_delegado_edita_ausencia(self):
        ausencia = Ausencia.objects.create(
            funcionario=self.funcionario, motivo=Ausencia.Motivo.DIA_ADMINISTRATIVO,
            fecha_inicio=date(2026, 11, 25), dias=1, registrado_por=self.delegado,
        )
        self.client.login(email="delegado.norte@example.com", password="Ensayo-Ausen_8046!")
        url = reverse("cuentas:ausencia_editar", args=[ausencia.pk])
        resp_get = self.client.get(url)
        self.assertEqual(resp_get.status_code, 200)

        # Modificamos a 3 días con motivo día libre
        datos = {
            "funcionario": self.funcionario.pk,
            "motivo": "dia_libre",
            "fecha_inicio": "2026-11-25",
            "dias": 3,
            "observaciones": "Ajuste de días",
        }
        resp_post = self.client.post(url, datos, follow=True)
        self.assertEqual(resp_post.status_code, 200)
        ausencia.refresh_from_db()
        self.assertEqual(ausencia.motivo, "dia_libre")
        self.assertEqual(ausencia.dias, 3)

    def test_funcionario_con_ausencia_activa_bloqueado_de_registrar_actividad(self):
        import datetime
        hoy = datetime.date.today()
        # Registramos ausencia activa hoy
        Ausencia.objects.create(
            funcionario=self.funcionario, motivo=Ausencia.Motivo.LICENCIA_MEDICA,
            fecha_inicio=hoy, dias=3, registrado_por=self.delegado,
        )

        self.client.login(email="funcionario.norte@example.com", password="Ensayo-Ausen_8046!")
        # En el inicio aparece el banner de aviso
        resp_home = self.client.get(reverse("cuentas:inicio"))
        self.assertEqual(resp_home.status_code, 200)
        self.assertContains(resp_home, "Ausencia justificada activa")

        # Al intentar entrar a registrar actividad, se le muestra la pantalla bloqueada
        resp_reg = self.client.get(reverse("actividades:registrar"))
        self.assertEqual(resp_reg.status_code, 200)
        self.assertContains(resp_reg, "Registro de actividades no disponible")
        self.assertContains(resp_reg, "Usted se encuentra en período de ausencia justificada")


