"""Los grupos fijos restringen, pero nunca amplían, la autoridad del perfil."""
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GruposPerfilTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user(
            email="admin@example.com", password="Clave-fixture!7824",
            first_name="Ana", last_name="Prueba", rol=Rol.ADMINISTRADOR,
        )
        self.client.force_login(self.admin)

    def test_alta_y_cambio_de_rol_conservan_grupos_ajenos(self):
        self.assertTrue(self.admin.groups.filter(name="Perfil: Administrador").exists())
        ajeno = Group.objects.create(name="Grupo ajeno")
        self.admin.groups.add(ajeno)
        self.admin.rol = Rol.COORDINADOR
        self.admin.save()
        self.assertEqual(set(self.admin.groups.values_list("name", flat=True)),
                         {"Grupo ajeno", "Perfil: Coordinador"})

    def test_guardado_parcial_no_sincroniza_rol_no_persistido(self):
        self.admin.rol = Rol.COORDINADOR
        self.admin.first_name = "Nueva"
        self.admin.save(update_fields=["first_name"])
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.rol, Rol.ADMINISTRADOR)
        self.assertTrue(self.admin.groups.filter(name="Perfil: Administrador").exists())
        self.assertFalse(self.admin.groups.filter(name="Perfil: Coordinador").exists())

    def test_falta_membresia_deniega_sin_modificar_usuario(self):
        self.admin.groups.clear()
        antes = list(Usuario.objects.order_by("pk").values())
        respuesta = self.client.post(reverse("cuentas:usuario_crear"), {})
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertFalse(self.admin.groups.exists())

    def test_falta_permiso_deniega_a_superusuario_aun_con_permiso_directo(self):
        grupo = self.admin.groups.get(name="Perfil: Administrador")
        permisos = list(grupo.permissions.all())
        self.assertTrue(permisos)
        self.admin.is_superuser = True
        self.admin.save(update_fields=["is_superuser"])
        self.admin.user_permissions.add(*permisos)
        grupo.permissions.clear()
        antes = Usuario.objects.count()
        self.assertEqual(self.client.post(reverse("cuentas:usuario_crear"), {}).status_code, 403)
        self.assertEqual(Usuario.objects.count(), antes)

    def test_formulario_muestra_estado_efectivo_sin_reparar(self):
        objetivo = Usuario.objects.create_user(
            email="objetivo@example.com", password="Clave-fixture!7824",
            first_name="Ana", last_name="Prueba", rol=Rol.COORDINADOR,
        )
        ruta = reverse("cuentas:usuario_editar", kwargs={"pk": objetivo.pk})
        respuesta = self.client.get(ruta)
        self.assertContains(respuesta, "Grupo efectivo: Perfil: Coordinador")
        self.assertContains(respuesta, "Administrar delegados")
        grupo = objetivo.groups.get(name="Perfil: Coordinador")
        permiso = grupo.permissions.get(codename="perfil_delegados")
        grupo.permissions.remove(permiso)
        respuesta = self.client.get(ruta)
        self.assertContains(respuesta, "Grupo efectivo: Perfil: Coordinador")
        self.assertNotIn("Administrar delegados", respuesta.context["form"].perfil_efectivo[1])
        self.assertFalse(grupo.permissions.filter(pk=permiso.pk).exists())
        objetivo.groups.remove(grupo)
        respuesta = self.client.get(ruta)
        self.assertContains(respuesta, "Sin grupo de perfil efectivo")
        self.assertFalse(objetivo.groups.filter(pk=grupo.pk).exists())

    def test_sincronizacion_fallida_revierte_alta_y_cambio(self):
        from unittest.mock import patch
        antes = list(Usuario.objects.order_by("pk").values())
        grupos = list(self.admin.groups.values_list("pk", flat=True))
        with patch("cuentas.grupos.sincronizar_perfil", side_effect=RuntimeError("fallo")):
            with self.assertRaises(RuntimeError):
                Usuario.objects.create_user(email="nueva@example.com", password="Clave-fixture!7824",
                    first_name="Ana", last_name="Prueba", rol=Rol.COORDINADOR)
            self.admin.rol = Rol.COORDINADOR
            self.admin.is_active = False
            with self.assertRaises(RuntimeError):
                self.admin.save()
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertEqual(list(self.admin.groups.values_list("pk", flat=True)), grupos)

    def test_permiso_revocado_deniega_escritura_sin_cambios(self):
        grupo = self.admin.groups.get(name="Perfil: Administrador")
        permiso = grupo.permissions.get(codename="perfil_usuarios")
        grupo.permissions.remove(permiso)
        antes = list(Usuario.objects.order_by("pk").values())
        respuesta = self.client.post(reverse("cuentas:usuario_crear"), {
            "email": "nueva@example.com", "first_name": "Nueva", "last_name": "Prueba",
            "rol": Rol.COORDINADOR, "is_active": "on",
            "contrasena1": "Clave-fixture!7824", "contrasena2": "Clave-fixture!7824",
        })
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertFalse(grupo.permissions.filter(pk=permiso.pk).exists())

    def test_grupos_y_privilegios_tecnicos_no_elevan_otro_rol(self):
        coordinador = Usuario.objects.create_superuser(
            email="coord@example.com", password="Clave-fixture!7824",
            first_name="Ana", last_name="Prueba", rol=Rol.COORDINADOR,
        )
        grupo = Group.objects.get(name="Perfil: Administrador")
        coordinador.groups.add(grupo)
        coordinador.user_permissions.add(*grupo.permissions.all())
        self.client.force_login(coordinador)
        antes = list(Usuario.objects.order_by("pk").values())
        respuesta = self.client.post(reverse("cuentas:usuario_eliminar", kwargs={"pk": self.admin.pk}))
        self.assertEqual(respuesta.status_code, 403)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_rol_persistido_revocado_despues_de_login_no_conserva_autoridad(self):
        Usuario.objects.filter(pk=self.admin.pk).update(rol=Rol.COORDINADOR)
        antes = list(Usuario.objects.order_by("pk").values())
        self.assertEqual(self.client.post(reverse("cuentas:usuario_eliminar", kwargs={"pk": self.admin.pk})).status_code, 403)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertTrue(self.admin.groups.filter(name="Perfil: Administrador").exists())

    def test_forja_permisos_y_grupos_rechazada_sin_mutacion(self):
        ruta = reverse("cuentas:usuario_editar", kwargs={"pk": self.admin.pk})
        for campo in ("groups", "user_permissions"):
            with self.subTest(campo=campo):
                antes = list(Usuario.objects.order_by("pk").values())
                grupos = list(self.admin.groups.values_list("pk", flat=True))
                permisos = list(self.admin.user_permissions.values_list("pk", flat=True))
                respuesta = self.client.post(ruta, {
                    "email": self.admin.email, "first_name": "Alterado", "last_name": "Prueba",
                    "rol": Rol.ADMINISTRADOR, "is_active": "on", campo: "1",
                })
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context["form"].non_field_errors())
                self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
                self.assertEqual(list(self.admin.groups.values_list("pk", flat=True)), grupos)
                self.assertEqual(list(self.admin.user_permissions.values_list("pk", flat=True)), permisos)

    def test_fallo_despues_de_agregar_grupo_revierte_toda_la_operacion(self):
        from django.db.models.signals import m2m_changed

        antes = list(Usuario.objects.order_by("pk").values())
        grupos = set(self.admin.groups.values_list("pk", flat=True))

        def fallar(sender, instance, action, **kwargs):
            if instance.pk == self.admin.pk and action == "post_add":
                raise RuntimeError("Fallo posterior a la sincronización")

        m2m_changed.connect(fallar, sender=Usuario.groups.through)
        try:
            self.admin.rol = Rol.COORDINADOR
            with self.assertRaisesMessage(RuntimeError, "Fallo posterior a la sincronización"):
                self.admin.save()
        finally:
            m2m_changed.disconnect(fallar, sender=Usuario.groups.through)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertEqual(set(self.admin.groups.values_list("pk", flat=True)), grupos)

    def test_sin_grupo_conserva_cuenta_propia_recuperacion_y_salida(self):
        self.admin.groups.clear()
        for nombre in ("mi_cuenta", "recuperar_contrasena"):
            with self.subTest(nombre=nombre):
                self.assertEqual(self.client.get(reverse("cuentas:" + nombre)).status_code, 200)
        antes = list(Usuario.objects.order_by("pk").values())
        self.assertEqual(self.client.get(reverse("cuentas:inicio")).status_code, 403)
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
        self.assertEqual(self.client.get(reverse("cuentas:cambiar_contrasena")).status_code, 405)
        self.assertEqual(self.client.post(reverse("cuentas:cambiar_contrasena"), {}).status_code, 200)
        self.assertEqual(self.client.post(reverse("cuentas:salir")).status_code, 302)

    def test_formulario_muestra_perfil_y_no_acepta_grupos(self):
        ruta = reverse("cuentas:usuario_editar", kwargs={"pk": self.admin.pk})
        respuesta = self.client.get(ruta)
        self.assertContains(respuesta, "Perfil: Administrador")
        antes = Usuario.objects.get(pk=self.admin.pk).first_name
        respuesta = self.client.post(ruta, {
            "email": self.admin.email, "first_name": "Alterado", "last_name": "Prueba",
            "rol": Rol.ADMINISTRADOR, "is_active": "on", "groups": "1",
        })
        self.assertEqual(respuesta.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.first_name, antes)
