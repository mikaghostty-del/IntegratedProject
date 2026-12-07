"""Pruebas del flujo de contraseña temporal y cambio obligatorio en primer ingreso."""

from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse

from organizacion.models import Cargo, Delegacion
from cuentas.contratos import estado_usuario
from cuentas.gestion_servicios import guardar_usuario
from cuentas.servicios import crear_usuario, editar_usuario
from cuentas.validadores import Rol

Usuario = get_user_model()


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class ContrasenaTemporalTests(TestCase):
    clave_inicial = "Temporal!Clave-1234"
    nueva_clave = "Definitiva#Clave-9876"

    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre="Delegación Norte", activa=True)
        cls.cargo = Cargo.objects.create(nombre="Trabajador Social", activo=True)
        cls.admin = Usuario.objects.create_user(
            email="admin@example.com", password=cls.clave_inicial,
            first_name="Admin", last_name="Sistema", rol=Rol.ADMINISTRADOR,
            contrasena_temporal=False,
        )

    def test_crear_admin_no_marca_temporal(self):
        datos = {
            "email": "nuevo.admin@example.com",
            "first_name": "Admin2",
            "last_name": "Test",
            "rol": Rol.ADMINISTRADOR,
            "delegacion": None,
            "cargo": None,
            "is_active": True,
            "contrasena1": self.clave_inicial,
            "contrasena2": self.clave_inicial,
        }
        usuario = crear_usuario(self.admin, datos)
        self.assertFalse(usuario.contrasena_temporal)

    def test_crear_funcionario_marca_temporal(self):
        datos = {
            "email": "funcionario@example.com",
            "first_name": "Juan",
            "last_name": "Pérez",
            "rol": Rol.FUNCIONARIO,
            "delegacion": self.delegacion,
            "cargo": self.cargo,
            "is_active": True,
            "contrasena1": self.clave_inicial,
            "contrasena2": self.clave_inicial,
        }
        usuario = crear_usuario(self.admin, datos)
        self.assertTrue(usuario.contrasena_temporal)

    def test_editar_usuario_con_nueva_clave_marca_temporal(self):
        usuario = Usuario.objects.create_user(
            email="delegado@example.com", password=self.clave_inicial,
            first_name="Delegado", last_name="Prueba", rol=Rol.DELEGADO,
            delegacion=self.delegacion, contrasena_temporal=False,
        )
        self.assertFalse(usuario.contrasena_temporal)

        datos = {
            "email": usuario.email,
            "first_name": usuario.first_name,
            "last_name": usuario.last_name,
            "rol": usuario.rol,
            "delegacion": usuario.delegacion,
            "cargo": usuario.cargo,
            "is_active": True,
            "contrasena1": "OtraClave!Temporal-55",
            "contrasena2": "OtraClave!Temporal-55",
        }
        actualizado = editar_usuario(self.admin, usuario.pk, datos, estado_usuario(usuario))
        self.assertTrue(actualizado.contrasena_temporal)

    def test_guardar_usuario_en_ambito_funcionarios_marca_temporal(self):
        delegado = Usuario.objects.create_user(
            email="delegado.jefe@example.com", password=self.clave_inicial,
            first_name="Delegado", last_name="Jefe", rol=Rol.DELEGADO,
            delegacion=self.delegacion,
        )
        datos = {
            "email": "funcionario.delegacion@example.com",
            "first_name": "Ana",
            "last_name": "Gómez",
            "cargo": self.cargo,
            "contrasena1": self.clave_inicial,
            "contrasena2": self.clave_inicial,
        }
        nuevo = guardar_usuario(delegado, "funcionarios", datos)
        self.assertTrue(nuevo.contrasena_temporal)

    def test_usuario_con_clave_temporal_es_redirigido_al_formulario_obligatorio(self):
        usuario = Usuario.objects.create_user(
            email="bloqueado@example.com", password=self.clave_inicial,
            first_name="Bloqueado", last_name="Test", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=True,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)

        # Intentar acceder a inicio
        respuesta_inicio = self.client.get(reverse("cuentas:inicio"))
        self.assertRedirects(respuesta_inicio, reverse("cuentas:cambiar_contrasena_temporal"))

        # Acceder a la página obligatoria funciona
        respuesta_cambio = self.client.get(reverse("cuentas:cambiar_contrasena_temporal"))
        self.assertEqual(respuesta_cambio.status_code, 200)
        self.assertContains(respuesta_cambio, "Cambio de contraseña obligatorio")

    def test_cambiar_contrasena_temporal_exitosamente_desbloquea_usuario(self):
        usuario = Usuario.objects.create_user(
            email="flujo.completo@example.com", password=self.clave_inicial,
            first_name="Flujo", last_name="Completo", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=True,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)

        # Enviar cambio de contraseña válido
        datos_post = {
            "old_password": self.clave_inicial,
            "new_password1": self.nueva_clave,
            "new_password2": self.nueva_clave,
        }
        respuesta = self.client.post(reverse("cuentas:cambiar_contrasena_temporal"), datos_post)
        self.assertRedirects(respuesta, reverse("cuentas:inicio"))

        # Verificar que el flag se desactivó en base de datos
        usuario.refresh_from_db()
        self.assertFalse(usuario.contrasena_temporal)

        # Ahora puede navegar normalmente
        resp_inicio = self.client.get(reverse("cuentas:inicio"))
        self.assertEqual(resp_inicio.status_code, 200)

    def test_cambio_obligatorio_exige_clave_distinta_de_la_temporal(self):
        usuario = Usuario.objects.create_user(
            email="misma.clave@example.com", password=self.clave_inicial,
            first_name="Misma", last_name="Clave", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=True,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)

        respuesta = self.client.post(reverse("cuentas:cambiar_contrasena_temporal"), {
            "old_password": self.clave_inicial,
            "new_password1": self.clave_inicial,
            "new_password2": self.clave_inicial,
        })

        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].non_field_errors())
        usuario.refresh_from_db()
        self.assertTrue(usuario.contrasena_temporal)
        self.assertTrue(usuario.check_password(self.clave_inicial))
        self.assertRedirects(
            self.client.get(reverse("cuentas:inicio")),
            reverse("cuentas:cambiar_contrasena_temporal"),
        )

    def test_cambio_obligatorio_escribe_clave_y_bandera_en_una_sola_operacion(self):
        usuario = Usuario.objects.create_user(
            email="atomico@example.com", password=self.clave_inicial,
            first_name="Atomico", last_name="Prueba", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=True,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)
        guardar = Usuario.save

        def fallo(instancia, **kwargs):
            campos = kwargs.get("update_fields") or []
            if "contrasena_temporal" in campos:
                guardar(instancia, **kwargs)
                raise OperationalError("database is locked")
            guardar(instancia, **kwargs)

        with patch.object(Usuario, "save", fallo):
            respuesta = self.client.post(reverse("cuentas:cambiar_contrasena_temporal"), {
                "old_password": self.clave_inicial,
                "new_password1": self.nueva_clave,
                "new_password2": self.nueva_clave,
            })

        self.assertEqual(respuesta.status_code, 409)
        usuario.refresh_from_db()
        self.assertTrue(usuario.contrasena_temporal)
        self.assertTrue(usuario.check_password(self.clave_inicial))
        self.assertFalse(usuario.check_password(self.nueva_clave))

    def test_usuario_sin_clave_temporal_no_puede_entrar_a_vista_de_cambio_temporal(self):
        usuario = Usuario.objects.create_user(
            email="normal@example.com", password=self.clave_inicial,
            first_name="Normal", last_name="Test", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=False,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)

        respuesta = self.client.get(reverse("cuentas:cambiar_contrasena_temporal"))
        self.assertRedirects(respuesta, reverse("cuentas:inicio"))

    def test_usuario_con_clave_temporal_puede_cerrar_sesion(self):
        usuario = Usuario.objects.create_user(
            email="logout@example.com", password=self.clave_inicial,
            first_name="Logout", last_name="Test", rol=Rol.FUNCIONARIO,
            delegacion=self.delegacion, cargo=self.cargo,
            contrasena_temporal=True,
        )
        self.client.login(username=usuario.email, password=self.clave_inicial)

        respuesta = self.client.post(reverse("cuentas:salir"))
        self.assertRedirects(respuesta, reverse("cuentas:login"))

