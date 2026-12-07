"""Contrato HTTP del flujo compartido, sin promociones ni transferencias."""
from django.contrib.admin.models import LogEntry, ADDITION
from django.contrib.contenttypes.models import ContentType
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from . import test_crud_usuarios as fixtures
from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Delegacion


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GestionAcotadaTests(TestCase):
    crear_cuenta = classmethod(fixtures.PruebasCrudUsuarios.crear_cuenta.__func__)
    datos = fixtures.PruebasCrudUsuarios.datos
    @classmethod
    def setUpTestData(cls):
        fixtures.PruebasCrudUsuarios.setUpTestData.__func__(cls)
        cls.otra = Delegacion.objects.create(nombre="Sur")
        cls.coordinador = cls.crear_cuenta("coordinador", Rol.COORDINADOR)
        cls.delegado = cls.crear_cuenta("delegado", Rol.DELEGADO)
        cls.funcionario = cls.crear_cuenta("funcionario", Rol.FUNCIONARIO)
        cls.ajeno = cls.crear_cuenta("ajeno", Rol.FUNCIONARIO, delegacion=cls.otra)

    def url(self, scope, accion="list", usuario=None):
        return reverse(f"cuentas:{scope}_{accion}", kwargs={"pk": usuario.pk} if usuario else {})

    def payload(self, usuario, scope, **cambios):
        datos = self.datos(usuario)
        for campo in ("rol", "is_active"):
            datos.pop(campo)
        if scope == "funcionarios":
            datos.pop("delegacion")
        datos.update(cambios)
        return datos

    def snapshot(self):
        return list(Usuario.objects.order_by("pk").values())

    def test_ciclo_compartido_crea_edita_desactiva_reactiva_con_historia(self):
        for scope, actor, objetivo in (("delegados", self.coordinador, self.delegado),
                                       ("funcionarios", self.delegado, self.funcionario)):
            with self.subTest(scope=scope):
                self.client.force_login(actor)
                datos = self.payload(objetivo, scope, email=f"nuevo-{scope}@example.com",
                                     contrasena1="Nueva-clave!73982", contrasena2="Nueva-clave!73982")
                respuesta = self.client.post(self.url(scope, "crear"), datos)
                self.assertRedirects(respuesta, self.url(scope), fetch_redirect_response=False)
                nuevo = Usuario.objects.get(email=datos["email"])
                self.assertEqual(nuevo.rol, objetivo.rol)
                self.assertEqual(nuevo.delegacion_id, objetivo.delegacion_id)
                self.assertTrue(nuevo.check_password(datos["contrasena1"]))
                self.assertFalse(nuevo.is_staff or nuevo.is_superuser)
                clave = nuevo.password
                registro = LogEntry.objects.create(user=nuevo, action_flag=ADDITION,
                    content_type=ContentType.objects.get_for_model(Usuario), object_id=str(nuevo.pk),
                    object_repr="Historia")
                sesion = Client()
                sesion.force_login(nuevo)
                respuesta = self.client.post(self.url(scope, "editar", nuevo),
                    self.payload(nuevo, scope, first_name="Editado"))
                self.assertRedirects(respuesta, self.url(scope), fetch_redirect_response=False)
                nuevo.refresh_from_db()
                self.assertEqual(nuevo.first_name, "Editado")
                self.assertEqual(nuevo.password, clave)
                for accion, activo in (("desactivar", False), ("activar", True)):
                    respuesta = self.client.post(self.url(scope, accion, nuevo))
                    self.assertRedirects(respuesta, self.url(scope), fetch_redirect_response=False)
                    nuevo.refresh_from_db()
                    self.assertEqual(nuevo.is_active, activo)
                    self.assertEqual(nuevo.password, clave)
                    self.assertTrue(LogEntry.objects.filter(pk=registro.pk, user=nuevo).exists())
                    pagina = self.client.get(self.url(scope), {"q": nuevo.email})
                    self.assertEqual([u.pk for u in pagina.context["page_obj"]], [nuevo.pk])
                self.assertEqual(sesion.get(reverse("cuentas:mi_cuenta")).status_code, 302)

    def test_limites_http_y_campos_forjados_sin_cambios(self):
        for scope, actor, objetivo, ajenos in (
            ("delegados", self.coordinador, self.delegado, [self.actor, self.funcionario]),
            ("funcionarios", self.delegado, self.funcionario, [self.ajeno, self.delegado])):
            self.client.force_login(actor)
            for ajeno in ajenos:
                for accion in ("editar", "activar", "desactivar"):
                    for metodo in ("get", "post"):
                        antes = self.snapshot()
                        respuesta = getattr(self.client, metodo)(self.url(scope, accion, ajeno))
                        self.assertEqual(respuesta.status_code, 404 if accion == "editar" or metodo == "post" else 405)
                        self.assertEqual(self.snapshot(), antes)
            campos = ["rol", "is_staff", "is_superuser", "groups", "user_permissions", "is_active"]
            if scope == "funcionarios":
                campos.append("delegacion")
            for campo in campos:
                antes = self.snapshot()
                respuesta = self.client.post(self.url(scope, "editar", objetivo),
                    self.payload(objetivo, scope, **{campo: "1"}))
                self.assertEqual(respuesta.status_code, 200)
                self.assertContains(respuesta, "Se enviaron campos no permitidos.")
                self.assertEqual(self.snapshot(), antes)
            for accion in ("activar", "desactivar"):
                antes = self.snapshot()
                self.assertEqual(self.client.get(self.url(scope, accion, objetivo)).status_code, 405)
                self.assertEqual(self.client.post(self.url(scope, accion, objetivo), {"rol": "ADMINISTRADOR"}).status_code, 400)
                self.assertEqual(self.snapshot(), antes)
            cliente = Client(enforce_csrf_checks=True)
            cliente.force_login(actor)
            antes = self.snapshot()
            self.assertEqual(cliente.post(self.url(scope, "desactivar", objetivo)).status_code, 403)
            self.assertEqual(self.snapshot(), antes)

    def test_rol_incorrecto_anonimo_y_listas_acotadas(self):
        for scope, actor, ids in (("delegados", self.coordinador, {self.delegado.pk}),
                                 ("funcionarios", self.delegado, {self.funcionario.pk})):
            self.client.logout()
            self.assertEqual(self.client.get(self.url(scope)).status_code, 302)
            self.client.force_login(self.funcionario)
            antes = self.snapshot()
            self.assertEqual(self.client.get(self.url(scope)).status_code, 403)
            self.assertEqual(self.snapshot(), antes)
            self.client.force_login(actor)
            pagina = self.client.get(self.url(scope))
            self.assertEqual(pagina.status_code, 200)
            self.assertEqual({u.pk for u in pagina.context["page_obj"]}, ids)

    def test_roles_cruzados_metodos_y_rutas_de_borrado_no_escriben(self):
        for scope, actor, objetivo in (("funcionarios", self.coordinador, self.funcionario),
                                       ("delegados", self.delegado, self.delegado)):
            self.client.force_login(actor)
            for accion in ("list", "crear", "editar", "activar", "desactivar"):
                usuario = objetivo if accion in ("editar", "activar", "desactivar") else None
                for metodo in ("get", "post"):
                    antes = self.snapshot()
                    self.assertEqual(getattr(self.client, metodo)(self.url(scope, accion, usuario)).status_code, 403)
                    self.assertEqual(self.snapshot(), antes)
        for scope, actor, objetivo in (("delegados", self.coordinador, self.delegado),
                                       ("funcionarios", self.delegado, self.funcionario)):
            self.client.force_login(actor)
            for accion in ("list", "crear", "editar", "activar", "desactivar"):
                usuario = objetivo if accion in ("editar", "activar", "desactivar") else None
                for metodo in ("put", "patch", "delete"):
                    antes = self.snapshot()
                    self.assertEqual(getattr(self.client, metodo)(self.url(scope, accion, usuario)).status_code, 405)
                    self.assertEqual(self.snapshot(), antes)
            antes = self.snapshot()
            self.assertEqual(self.client.post(f"/cuentas/{scope}/{objetivo.pk}/eliminar/").status_code, 404)
            self.assertEqual(self.snapshot(), antes)

    def test_altas_rechazan_forja_y_clave_debil_sin_crear_cuentas(self):
        for scope, actor, objetivo in (("delegados", self.coordinador, self.delegado),
                                       ("funcionarios", self.delegado, self.funcionario)):
            self.client.force_login(actor)
            datos = self.payload(objetivo, scope, email=f"rechazo-{scope}@example.com",
                                 contrasena1="Clave-nueva!73982", contrasena2="Clave-nueva!73982")
            campos = ["rol", "is_staff", "is_superuser", "groups", "user_permissions", "is_active"]
            if scope == "funcionarios":
                campos.append("delegacion")
            for campo in campos:
                antes = self.snapshot()
                respuesta = self.client.post(self.url(scope, "crear"), dict(datos, **{campo: "1"}))
                self.assertContains(respuesta, "Se enviaron campos no permitidos.")
                self.assertEqual(self.snapshot(), antes)
            antes = self.snapshot()
            respuesta = self.client.post(self.url(scope, "crear"), dict(datos, contrasena1="123", contrasena2="123"))
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn("contrasena1", respuesta.context["form"].errors)
            self.assertEqual(self.snapshot(), antes)

    def test_cargo_inactivo_conserva_vinculo_no_admite_nueva_asignacion(self):
        self.cargo.desactivar()
        self.client.force_login(self.delegado)
        respuesta = self.client.post(self.url("funcionarios", "editar", self.funcionario),
            self.payload(self.funcionario, "funcionarios", first_name="Conservado"))
        self.assertEqual(respuesta.status_code, 302)
        antes = self.snapshot()
        respuesta = self.client.post(self.url("funcionarios", "crear"), self.payload(self.funcionario,
            "funcionarios", email="rechazado@example.com", contrasena1="Nueva-clave!73982", contrasena2="Nueva-clave!73982"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("cargo", respuesta.context["form"].errors)
        self.assertEqual(self.snapshot(), antes)

    def test_busqueda_y_paginacion_solo_del_ambito(self):
        self.client.force_login(self.delegado)
        for numero in range(21):
            self.crear_cuenta(f"equipo{numero:02d}", Rol.FUNCIONARIO, is_active=bool(numero % 2))
        primera = self.client.get(self.url("funcionarios"), {"q": "equipo", "page": 1})
        segunda = self.client.get(self.url("funcionarios"), {"q": "equipo", "page": 2})
        self.assertEqual(primera.context["page_obj"].paginator.count, 21)
        self.assertEqual(len(primera.context["page_obj"]), 20)
        self.assertEqual(len(segunda.context["page_obj"]), 1)
        self.assertContains(primera, "q=equipo")
        self.assertNotContains(primera, self.ajeno.email)

    def test_catalogos_inactivos_conservan_vinculo_no_admiten_asignacion(self):
        self.client.force_login(self.coordinador)
        self.delegacion.desactivar()
        respuesta = self.client.post(self.url("delegados", "editar", self.delegado),
            self.payload(self.delegado, "delegados", first_name="Conservado"))
        self.assertEqual(respuesta.status_code, 302)
        antes = self.snapshot()
        respuesta = self.client.post(self.url("delegados", "crear"), self.payload(self.delegado,
            "delegados", email="rechazado@example.com", contrasena1="Nueva-clave!73982", contrasena2="Nueva-clave!73982"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.snapshot(), antes)
