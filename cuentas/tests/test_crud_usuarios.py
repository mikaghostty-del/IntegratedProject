"""Contrato HTTP y persistencia del CRUD exclusivo de Administrador activo."""

from importlib import import_module
from queue import Queue
from threading import Barrier, Thread
from urllib.parse import urlsplit
from unittest.mock import patch

from django.contrib.admin.models import ADDITION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import OperationalError, close_old_connections, connection, connections
from django.db.models import Model
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import NoReverseMatch, reverse

from organizacion.models import Cargo, Delegacion
from ..models import Usuario
from ..validadores import Rol


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasCrudUsuarios(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre="Delegación de pruebas")
        cls.cargo = Cargo.objects.create(nombre="Cargo de pruebas")
        cls.actor = cls.crear_cuenta("admin", Rol.ADMINISTRADOR)
        cls.objetivo = cls.crear_cuenta("objetivo", Rol.COORDINADOR)

    @classmethod
    def crear_cuenta(cls, nombre, rol=Rol.COORDINADOR, **cambios):
        datos = dict(email=f"{nombre}@example.com", password="Clave-fixture!7824",
                     first_name=nombre, last_name="Pruebas", rol=rol)
        if rol in (Rol.DELEGADO, Rol.FUNCIONARIO):
            datos["delegacion"] = cls.delegacion
        if rol == Rol.FUNCIONARIO:
            datos["cargo"] = cls.cargo
        datos.update(cambios)
        return Usuario.objects.create_user(**datos)

    def ruta(self, operacion, usuario=None):
        nombre = {"lista": "usuarios_list", "crear": "usuario_crear",
                  "editar": "usuario_editar", "eliminar": "usuario_eliminar"}[operacion]
        argumentos = {"pk": (usuario or self.objetivo).pk} if operacion in ("editar", "eliminar") else {}
        try:
            return reverse(f"cuentas:{nombre}", kwargs=argumentos)
        except NoReverseMatch:
            self.fail(f"Falta la ruta cuentas:{nombre} del CRUD autorizado.")

    def datos(self, usuario=None, **cambios):
        usuario = usuario or self.objetivo
        datos = dict(email=usuario.email, first_name=usuario.first_name,
                     last_name=usuario.last_name, rol=usuario.rol,
                     delegacion=usuario.delegacion_id or "", cargo=usuario.cargo_id or "",
                     is_active="on" if usuario.is_active else "",
                     contrasena1="", contrasena2="")
        datos.update(cambios)
        return datos

    def acceder(self, usuario=None):
        self.client.force_login(usuario or self.actor)

    def test_rutas_estables_del_contrato(self):
        for operacion, sufijo in (("lista", ""), ("crear", "nuevo/"),
                                  ("editar", f"{self.objetivo.pk}/editar/"),
                                  ("eliminar", f"{self.objetivo.pk}/eliminar/")):
            with self.subTest(operacion=operacion):
                self.assertEqual(self.ruta(operacion), f"/cuentas/usuarios/{sufijo}")

    def test_anonimo_redirigido_antes_de_buscar_objeto(self):
        for operacion in ("lista", "crear", "editar", "eliminar"):
            for metodo in ("get", "post"):
                with self.subTest(operacion=operacion, metodo=metodo):
                    ruta = self.ruta(operacion).replace(f"/{self.objetivo.pk}/", "/999999/")
                    respuesta = getattr(self.client, metodo)(ruta)
                    self.assertEqual(respuesta.status_code, 302)
                    self.assertEqual(urlsplit(respuesta.url).path, reverse("cuentas:login"))

    def test_otros_roles_reciben_403_incluso_con_objeto_inexistente(self):
        for rol in (Rol.COORDINADOR, Rol.DELEGADO, Rol.FUNCIONARIO):
            usuario = self.crear_cuenta(rol.lower(), rol)
            self.acceder(usuario)
            sesion = self.client.session
            sesion["rol"] = Rol.ADMINISTRADOR
            sesion.save()
            for operacion in ("lista", "crear", "editar", "eliminar"):
                for metodo in ("get", "post"):
                    with self.subTest(rol=rol, operacion=operacion, metodo=metodo):
                        ruta = self.ruta(operacion).replace(f"/{self.objetivo.pk}/", "/999999/")
                        self.assertEqual(getattr(self.client, metodo)(ruta).status_code, 403)

    def test_superusuario_tecnico_sin_rol_de_producto_recibe_403(self):
        tecnico = Usuario.objects.create_superuser(
            email="tecnico@example.com", password="Clave-fixture!7824",
            first_name="Técnico", last_name="Pruebas", rol=Rol.COORDINADOR,
        )
        self.acceder(tecnico)
        self.assertEqual(self.client.get(self.ruta("lista")).status_code, 403)

    def test_administrador_activo_accede_a_todas_las_pantallas(self):
        self.acceder()
        for operacion in ("lista", "crear", "editar", "eliminar"):
            with self.subTest(operacion=operacion):
                self.assertEqual(self.client.get(self.ruta(operacion)).status_code, 200)

    def test_get_no_muta_y_confirmacion_conserva_usuario(self):
        self.acceder()
        antes = list(Usuario.objects.order_by("pk").values())
        for operacion in ("crear", "editar", "eliminar"):
            with self.subTest(operacion=operacion):
                self.assertEqual(self.client.get(self.ruta(operacion), self.datos()).status_code, 200)
                self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_csrf_requerido_en_cada_escritura(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.actor)
        for operacion in ("crear", "editar", "eliminar"):
            with self.subTest(operacion=operacion):
                ruta = self.ruta(operacion)
                antes = list(Usuario.objects.order_by("pk").values())
                self.assertEqual(cliente.post(ruta, self.datos()).status_code, 403)
                self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_alta_con_csrf_valido_normaliza_y_cifra(self):
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.actor)
        ruta = self.ruta("crear")
        self.assertEqual(cliente.get(ruta).status_code, 200)
        self.assertIn("csrftoken", cliente.cookies)
        clave = "  Nueva-clave!73982  "
        datos = self.datos(email=" NUEVA@EXAMPLE.COM ", first_name=" Ana ",
                           contrasena1=clave, contrasena2=clave,
                           csrfmiddlewaretoken=cliente.cookies["csrftoken"].value)
        self.assertEqual(cliente.post(ruta, datos).status_code, 302)
        usuario = Usuario.objects.get(email="nueva@example.com")
        self.assertEqual(usuario.first_name, "Ana")
        self.assertTrue(usuario.check_password(clave))
        self.assertFalse(usuario.check_password(clave.strip()))
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

    def test_edicion_sin_clave_conserva_hash_y_privilegios_tecnicos(self):
        self.objetivo.is_staff = True
        self.objetivo.is_superuser = True
        self.objetivo.save()
        hash_anterior = self.objetivo.password
        self.acceder()
        respuesta = self.client.post(self.ruta("editar"), self.datos(first_name="Modificado"))
        self.assertEqual(respuesta.status_code, 302)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.first_name, "Modificado")
        self.assertEqual(self.objetivo.password, hash_anterior)
        self.assertTrue(self.objetivo.is_staff)
        self.assertTrue(self.objetivo.is_superuser)

    def test_edicion_con_clave_nueva_cifra_y_revoca_sesion(self):
        cliente_objetivo = Client()
        cliente_objetivo.force_login(self.objetivo)
        self.acceder()
        clave = "Clave-renovada!73982"
        self.assertEqual(self.client.post(self.ruta("editar"), self.datos(
            contrasena1=clave, contrasena2=clave)).status_code, 302)
        self.objetivo.refresh_from_db()
        self.assertTrue(self.objetivo.check_password(clave))
        self.assertEqual(cliente_objetivo.get(reverse("cuentas:inicio")).status_code, 302)

    def test_forja_tecnica_http_no_modifica_objetivo(self):
        self.acceder()
        for campo in ("password", "is_staff", "is_superuser", "groups",
                      "user_permissions", "version_sesion", "id"):
            with self.subTest(campo=campo):
                antes = Usuario.objects.filter(pk=self.objetivo.pk).values().get()
                respuesta = self.client.post(self.ruta("editar"), self.datos(**{campo: "1"}))
                self.assertEqual(respuesta.status_code, 200)
                self.assertTrue(respuesta.context["form"].errors)
                self.assertEqual(Usuario.objects.filter(pk=self.objetivo.pk).values().get(), antes)

    def test_alta_correo_duplicado_renderiza_error_sin_escritura(self):
        self.acceder()
        antes = Usuario.objects.count()
        respuesta = self.client.post(self.ruta("crear"), self.datos(
            email=" OBJETIVO@EXAMPLE.COM ", contrasena1="Nueva-clave!72839",
            contrasena2="Nueva-clave!72839"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn("email", respuesta.context["form"].errors)
        self.assertEqual(Usuario.objects.count(), antes)

    def test_baja_propia_rechazada_sin_cambios_parciales(self):
        self.crear_cuenta("segundo", Rol.ADMINISTRADOR)
        self.acceder()
        for operacion in ("editar", "eliminar"):
            with self.subTest(operacion=operacion):
                antes = Usuario.objects.filter(pk=self.actor.pk).values().get()
                respuesta = self.client.post(self.ruta(operacion, self.actor),
                    self.datos(self.actor, is_active="", first_name="No persistir"))
                self.assertIn(respuesta.status_code, (200, 403))
                self.assertEqual(Usuario.objects.filter(pk=self.actor.pk).values().get(), antes)

    def test_ultimo_administrador_no_puede_cambiar_su_rol(self):
        self.acceder()
        antes = Usuario.objects.filter(pk=self.actor.pk).values().get()
        respuesta = self.client.post(self.ruta("editar", self.actor),
            self.datos(self.actor, rol=Rol.COORDINADOR, first_name="No persistir"))
        self.assertIn(respuesta.status_code, (200, 403))
        self.assertEqual(Usuario.objects.filter(pk=self.actor.pk).values().get(), antes)

    def test_administrador_inactivo_no_cuenta_como_reemplazo(self):
        self.crear_cuenta("inactivo", Rol.ADMINISTRADOR, is_active=False)
        self.acceder()
        respuesta = self.client.post(self.ruta("editar", self.actor),
                                    self.datos(self.actor, rol=Rol.COORDINADOR))
        self.assertIn(respuesta.status_code, (200, 403))
        self.actor.refresh_from_db()
        self.assertEqual(self.actor.rol, Rol.ADMINISTRADOR)

    def test_cambio_de_rol_propio_con_reemplazo_redirige_al_inicio(self):
        self.crear_cuenta("segundo", Rol.ADMINISTRADOR)
        self.acceder()
        respuesta = self.client.post(self.ruta("editar", self.actor),
                                    self.datos(self.actor, rol=Rol.COORDINADOR))
        self.assertRedirects(respuesta, reverse("cuentas:inicio"), fetch_redirect_response=False)
        self.actor.refresh_from_db()
        self.assertEqual(self.actor.rol, Rol.COORDINADOR)
        self.assertEqual(self.client.get(self.ruta("lista")).status_code, 403)

    def test_otro_administrador_puede_reducirse_si_queda_actor_activo(self):
        self.acceder()
        for operacion, cambios in (("editar", {"is_active": ""}),
                                    ("editar", {"rol": Rol.COORDINADOR}), ("eliminar", {})):
            with self.subTest(operacion=operacion, cambios=cambios):
                otro = self.crear_cuenta(f"otro{Usuario.objects.count()}", Rol.ADMINISTRADOR)
                self.assertEqual(self.client.post(self.ruta(operacion, otro),
                                                 self.datos(otro, **cambios)).status_code, 302)
                self.assertEqual(Usuario.objects.filter(rol=Rol.ADMINISTRADOR, is_active=True).count(), 1)

    def test_actor_con_rol_revocado_no_escribe_con_sesion_anterior(self):
        self.acceder()
        Usuario.objects.filter(pk=self.actor.pk).update(rol=Rol.COORDINADOR)
        antes = Usuario.objects.filter(pk=self.objetivo.pk).values().get()
        self.assertEqual(self.client.post(self.ruta("editar"),
                                         self.datos(first_name="No persistir")).status_code, 403)
        self.assertEqual(Usuario.objects.filter(pk=self.objetivo.pk).values().get(), antes)

    def test_actor_desactivado_redirigido_sin_escritura(self):
        self.acceder()
        self.actor.is_active = False
        self.actor.save()
        antes = Usuario.objects.filter(pk=self.objetivo.pk).values().get()
        respuesta = self.client.post(self.ruta("editar"), self.datos(first_name="No persistir"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(urlsplit(respuesta.url).path, reverse("cuentas:login"))
        self.assertEqual(Usuario.objects.filter(pk=self.objetivo.pk).values().get(), antes)

    def test_desactivar_y_reactivar_no_recupera_cookie_antigua(self):
        cliente_objetivo = Client()
        cliente_objetivo.force_login(self.objetivo)
        cookies = cliente_objetivo.cookies.copy()
        version = self.objetivo.version_sesion
        self.acceder()
        self.assertEqual(self.client.post(self.ruta("editar"), self.datos(is_active="")).status_code, 302)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.version_sesion, version + 1)
        self.assertEqual(self.client.post(self.ruta("editar"), self.datos(is_active="on")).status_code, 302)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.version_sesion, version + 2)
        cliente_objetivo.cookies = cookies
        self.assertEqual(cliente_objetivo.get(reverse("cuentas:inicio")).status_code, 302)

    def test_eliminacion_fisica_invalida_sesion(self):
        cliente_objetivo = Client()
        cliente_objetivo.force_login(self.objetivo)
        self.acceder()
        self.assertEqual(self.client.post(self.ruta("eliminar")).status_code, 302)
        self.assertFalse(Usuario.objects.filter(pk=self.objetivo.pk).exists())
        self.assertEqual(cliente_objetivo.get(reverse("cuentas:inicio")).status_code, 302)

    def test_relaciones_salientes_no_impiden_eliminar_usuario(self):
        funcionario = self.crear_cuenta("funcionario", Rol.FUNCIONARIO)
        self.acceder()
        self.assertEqual(self.client.post(self.ruta("eliminar", funcionario)).status_code, 302)
        self.assertFalse(Usuario.objects.filter(pk=funcionario.pk).exists())
        self.assertTrue(Delegacion.objects.filter(pk=self.delegacion.pk).exists())
        self.assertTrue(Cargo.objects.filter(pk=self.cargo.pk).exists())

    def test_historial_administrativo_del_autor_impide_borrado_en_cascada(self):
        registro = LogEntry.objects.create(
            user=self.objetivo, content_type=ContentType.objects.get_for_model(Usuario),
            object_id=str(self.actor.pk), object_repr="Cuenta de pruebas", action_flag=ADDITION,
            change_message="Registro histórico de prueba",
        )
        self.acceder()
        respuesta = self.client.post(self.ruta("eliminar"))
        self.assertIn(respuesta.status_code, (200, 403))
        self.assertTrue(Usuario.objects.filter(pk=self.objetivo.pk).exists())
        self.assertTrue(LogEntry.objects.filter(pk=registro.pk).exists())

    def test_protected_error_se_presenta_sin_detalles_sql(self):
        self.acceder()
        with patch.object(Usuario, "delete", side_effect=ProtectedError(
                "SQL interno secreto", {self.objetivo})):
            respuesta = self.client.post(self.ruta("eliminar"))
        self.assertIn(respuesta.status_code, (200, 403))
        self.assertNotContains(respuesta, "SQL interno secreto", status_code=respuesta.status_code)
        self.assertTrue(Usuario.objects.filter(pk=self.objetivo.pk).exists())

    def test_busqueda_y_paginacion_estables_con_query_conservada(self):
        self.acceder()
        for numero in range(25):
            self.crear_cuenta(f"busqueda{numero:02d}")
        primera = self.client.get(self.ruta("lista"), {"q": "busqueda", "page": 1})
        segunda = self.client.get(self.ruta("lista"), {"q": "busqueda", "page": 2})
        self.assertEqual(primera.status_code, 200)
        self.assertEqual(segunda.status_code, 200)
        pagina1, pagina2 = primera.context["page_obj"], segunda.context["page_obj"]
        self.assertEqual(pagina1.paginator.per_page, 20)
        self.assertEqual(pagina1.paginator.count, 25)
        self.assertEqual(len(pagina1), 20)
        self.assertEqual(len(pagina2), 5)
        identificadores = [usuario.pk for usuario in pagina1] + [usuario.pk for usuario in pagina2]
        repetida = self.client.get(self.ruta("lista"), {"q": "busqueda", "page": 1})
        self.assertEqual([usuario.pk for usuario in repetida.context["page_obj"]], identificadores[:20])
        self.assertEqual(len(set(identificadores)), 25)
        self.assertContains(primera, "q=busqueda")

    def test_busqueda_por_correo_nombres_y_apellidos(self):
        self.acceder()
        self.objetivo.first_name = "NombreBuscado"
        self.objetivo.last_name = "ApellidoBuscado"
        self.objetivo.save()
        for consulta in ("objetivo@", "nombrebuscado", "apellidobuscado"):
            with self.subTest(consulta=consulta):
                respuesta = self.client.get(self.ruta("lista"), {"q": consulta})
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual([usuario.pk for usuario in respuesta.context["page_obj"]],
                                 [self.objetivo.pk])

    def test_busqueda_acotada_a_cien_caracteres(self):
        self.acceder()
        respuesta = self.client.get(self.ruta("lista"), {"q": "x" * 101})
        self.assertIn(respuesta.status_code, (200, 400))
        if respuesta.status_code == 200:
            self.assertLessEqual(len(respuesta.context["q"]), 100)

    def test_objeto_inexistente_devuelve_404_a_administrador(self):
        self.acceder()
        for operacion in ("editar", "eliminar"):
            with self.subTest(operacion=operacion):
                ruta = self.ruta(operacion).replace(f"/{self.objetivo.pk}/", "/999999/")
                self.assertEqual(self.client.get(ruta).status_code, 404)

    def test_metodos_no_permitidos_no_mutan(self):
        self.acceder()
        for operacion in ("crear", "editar", "eliminar"):
            for metodo in ("put", "patch", "delete"):
                with self.subTest(operacion=operacion, metodo=metodo):
                    antes = list(Usuario.objects.order_by("pk").values())
                    self.assertEqual(getattr(self.client, metodo)(self.ruta(operacion)).status_code, 405)
                    self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def servicios(self):
        try:
            return import_module("cuentas.servicios")
        except ModuleNotFoundError as error:
            if error.name != "cuentas.servicios":
                raise
            self.fail("Falta el servicio de mutaciones autorizadas de usuarios.")

    def datos_servicio(self, usuario=None, **cambios):
        from ..formularios import FormularioEditarUsuario
        formulario = FormularioEditarUsuario(data=self.datos(usuario, **cambios),
                                             instance=usuario or self.objetivo)
        self.assertTrue(formulario.is_valid(), formulario.errors)
        return formulario.cleaned_data, formulario.estado_original

    def test_servicio_no_confia_en_actor_con_rol_falsificado(self):
        servicios = self.servicios()
        impostor = Usuario.objects.get(pk=self.objetivo.pk)
        impostor.rol = Rol.ADMINISTRADOR
        datos, estado = self.datos_servicio(first_name="No persistir")
        with self.assertRaises(PermissionDenied):
            servicios.editar_usuario(impostor, self.objetivo.pk, datos, estado)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.first_name, "objetivo")

    def test_servicio_revalida_actor_revocado_en_las_tres_mutaciones(self):
        servicios = self.servicios()
        datos, estado = self.datos_servicio()
        datos_alta = dict(datos, email="nueva@example.com", contrasena1="Nueva-clave!89372",
                          contrasena2="Nueva-clave!89372")
        for cambios in ({"rol": Rol.COORDINADOR}, {"is_active": False}):
            with self.subTest(cambios=cambios):
                self.actor.refresh_from_db()
                obsoleto = Usuario.objects.get(pk=self.actor.pk)
                for campo, valor in cambios.items():
                    setattr(self.actor, campo, valor)
                self.actor.save()
                antes = list(Usuario.objects.order_by("pk").values())
                for operacion in (lambda: servicios.crear_usuario(obsoleto, datos_alta),
                                  lambda: servicios.editar_usuario(obsoleto, self.objetivo.pk, datos, estado),
                                  lambda: servicios.eliminar_usuario(obsoleto, self.objetivo.pk)):
                    with self.assertRaises(PermissionDenied):
                        operacion()
                    self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)
                self.actor.rol = Rol.ADMINISTRADOR
                self.actor.is_active = True
                self.actor.save()

    def test_servicio_rechaza_campos_tecnicos_aunque_omita_formulario(self):
        servicios = self.servicios()
        datos, estado = self.datos_servicio()
        for campo in ("is_staff", "is_superuser", "password", "version_sesion"):
            with self.subTest(campo=campo):
                with self.assertRaises(ValidationError):
                    servicios.editar_usuario(self.actor, self.objetivo.pk, dict(datos, **{campo: True}), estado)

    def test_servicio_detecta_estado_original_obsoleto_sin_sobrescribir(self):
        servicios = self.servicios()
        datos, estado = self.datos_servicio(first_name="No persistir")
        Usuario.objects.filter(pk=self.objetivo.pk).update(last_name="Cambio concurrente")
        with self.assertRaises(servicios.ConflictoUsuario):
            servicios.editar_usuario(self.actor, self.objetivo.pk, datos, estado)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.first_name, "objetivo")
        self.assertEqual(self.objetivo.last_name, "Cambio concurrente")

    def test_http_conflicto_entre_validacion_y_servicio_devuelve_409(self):
        servicios = self.servicios()
        self.acceder()

        def cambiar_y_guardar(actor, identificador, datos, estado):
            Usuario.objects.filter(pk=identificador).update(last_name="Cambio concurrente")
            return servicios.editar_usuario(actor, identificador, datos, estado)

        with patch("cuentas.views.editar_usuario", cambiar_y_guardar):
            respuesta = self.client.post(self.ruta("editar"), self.datos(first_name="No persistir"))
        self.assertEqual(respuesta.status_code, 409)
        self.assertContains(respuesta, "Recargue", status_code=409)
        self.objetivo.refresh_from_db()
        self.assertEqual(self.objetivo.first_name, "objetivo")
        self.assertEqual(self.objetivo.last_name, "Cambio concurrente")

    def test_error_de_bloqueo_posterior_al_cas_revierte_estado_y_version(self):
        self.acceder()
        antes = Usuario.objects.filter(pk=self.objetivo.pk).values().get()
        with patch.object(Model, "save", side_effect=OperationalError("database is locked: SQL secreto")):
            respuesta = self.client.post(self.ruta("editar"),
                                         self.datos(is_active="", first_name="No persistir"))
        self.assertEqual(respuesta.status_code, 409)
        self.assertNotContains(respuesta, "SQL secreto", status_code=409)
        self.assertEqual(Usuario.objects.filter(pk=self.objetivo.pk).values().get(), antes)

    def test_error_operativo_ajeno_a_conflicto_no_se_oculta(self):
        self.acceder()
        with patch("cuentas.views.editar_usuario", side_effect=OperationalError("defecto de programación")):
            with self.assertRaises(OperationalError):
                self.client.post(self.ruta("editar"), self.datos())

    def test_duplicado_sql_al_guardar_revierte_alta_y_no_filtra_detalles(self):
        self.acceder()
        antes = list(Usuario.objects.order_by("pk").values())
        original = Usuario.objects.create_user

        def insertar_dos_veces(**datos):
            # Inyección del fallo tras una escritura real: SQLite produce IntegrityError.
            usuario = original(**datos)
            duplicado = Usuario(
                email=usuario.email, password=usuario.password, first_name=usuario.first_name,
                last_name=usuario.last_name, rol=usuario.rol,
            )
            Model.save(duplicado, force_insert=True)

        with patch.object(Usuario.objects, "create_user", insertar_dos_veces):
            respuesta = self.client.post(self.ruta("crear"), self.datos(
                email="duplicado@example.com", contrasena1="Nueva-clave!89372",
                contrasena2="Nueva-clave!89372"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.context["form"].non_field_errors())
        self.assertNotContains(respuesta, "UNIQUE constraint")
        self.assertEqual(list(Usuario.objects.order_by("pk").values()), antes)

    def test_historial_administrativo_del_objetivo_impide_eliminacion(self):
        registro = LogEntry.objects.create(
            user=self.actor, content_type=ContentType.objects.get_for_model(Usuario),
            object_id=str(self.objetivo.pk), object_repr="Cuenta objetivo", action_flag=ADDITION,
        )
        self.acceder()
        respuesta = self.client.post(self.ruta("eliminar"))
        self.assertIn(respuesta.status_code, (200, 403))
        self.assertTrue(Usuario.objects.filter(pk=self.objetivo.pk).exists())
        self.assertTrue(LogEntry.objects.filter(pk=registro.pk).exists())

    def test_editar_administrador_inactivo_no_lo_confunde_con_ultimo_activo(self):
        inactivo = self.crear_cuenta("inactivo", Rol.ADMINISTRADOR, is_active=False)
        self.acceder()
        self.assertEqual(self.client.post(self.ruta("editar", inactivo),
            self.datos(inactivo, rol=Rol.COORDINADOR)).status_code, 302)
        self.assertEqual(self.client.post(self.ruta("eliminar", inactivo)).status_code, 302)
        self.assertEqual(Usuario.objects.filter(is_active=True, rol=Rol.ADMINISTRADOR).count(), 1)

    def test_clave_propia_conserva_cliente_y_revoca_cookie_capturada_y_otras_sesiones(self):
        self.acceder()
        capturada = Client()
        capturada.cookies = self.client.cookies.copy()
        otro = Client()
        otro.force_login(self.actor)
        clave = "Clave-propia-renovada!73892"
        respuesta = self.client.post(self.ruta("editar", self.actor),
            self.datos(self.actor, contrasena1=clave, contrasena2=clave))
        self.assertRedirects(respuesta, reverse("cuentas:inicio"), fetch_redirect_response=False)
        self.assertEqual(self.client.get(self.ruta("lista")).status_code, 200)
        self.assertEqual(capturada.get(reverse("cuentas:inicio")).status_code, 302)
        self.assertEqual(otro.get(reverse("cuentas:inicio")).status_code, 302)

    def test_permiso_se_verifica_antes_de_buscar_en_todos_los_metodos(self):
        self.acceder(self.objetivo)
        with patch("cuentas.views.get_object_or_404", side_effect=AssertionError("Consulta prematura")):
            for operacion in ("editar", "eliminar"):
                for metodo in ("get", "post", "put", "patch", "delete"):
                    with self.subTest(operacion=operacion, metodo=metodo):
                        self.assertEqual(getattr(self.client, metodo)(self.ruta(operacion)).status_code, 403)

    def test_busqueda_escapa_html_y_conserva_parametro_codificado(self):
        self.acceder()
        respuesta = self.client.get(self.ruta("lista"), {"q": '<script>alert("x")</script>'})
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, '<script>alert("x")</script>')
        self.assertContains(respuesta, "&lt;script&gt;")


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class PruebasConcurrenciaAdministrativa(TransactionTestCase):
    def test_reducciones_opuestas_en_conexiones_sqlite_conservan_administrador(self):
        self.assertEqual(connection.vendor, "sqlite", "Esta prueba demuestra solo SQLite.")
        self.assertTrue(connection.is_in_memory_db(), "La prueba no puede usar archivos locales.")
        servicios = import_module("cuentas.servicios")
        from ..formularios import estado_usuario

        actores = [Usuario.objects.create_user(
            email=f"admin{numero}@example.com", password="Clave-fixture!7824",
            first_name="Administrador", last_name="Pruebas", rol=Rol.ADMINISTRADOR,
        ) for numero in range(2)]
        for reduccion in ("desactivar", "cambiar_rol"):
            with self.subTest(reduccion=reduccion):
                for actor in actores:
                    actor.refresh_from_db()
                    actor.rol = Rol.ADMINISTRADOR
                    actor.is_active = True
                    actor.save()
                barrera = Barrier(2, timeout=5)
                resultados = Queue()

                def reducir(indice):
                    close_old_connections()
                    try:
                        actor = Usuario.objects.get(pk=actores[indice].pk)
                        objetivo = Usuario.objects.get(pk=actores[1 - indice].pk)
                        estado = estado_usuario(objetivo)
                        datos = dict(email=objetivo.email, first_name=objetivo.first_name,
                                     last_name=objetivo.last_name, rol=objetivo.rol,
                                     delegacion=None, cargo=None, is_active=True,
                                     contrasena1="", contrasena2="")
                        datos["is_active" if reduccion == "desactivar" else "rol"] = (
                            False if reduccion == "desactivar" else Rol.COORDINADOR
                        )
                        barrera.wait()
                        try:
                            servicios.editar_usuario(actor, objetivo.pk, datos, estado)
                        except (PermissionDenied, ValidationError, servicios.ConflictoUsuario) as error:
                            resultados.put(("rechazada", type(error).__name__))
                        except OperationalError as error:
                            if "locked" not in str(error).lower():
                                raise
                            resultados.put(("conflicto", type(error).__name__))
                        else:
                            resultados.put(("guardada", ""))
                    finally:
                        connections.close_all()

                hilos = [Thread(target=reducir, args=(indice,), daemon=True) for indice in range(2)]
                for hilo in hilos:
                    hilo.start()
                for hilo in hilos:
                    hilo.join(timeout=10)
                self.assertFalse(any(hilo.is_alive() for hilo in hilos), "La carrera excedió el límite.")
                self.assertEqual(resultados.qsize(), 2, "Una conexión falló fuera del conflicto previsto.")
                salidas = [resultados.get_nowait()[0] for _ in range(2)]
                self.assertLessEqual(salidas.count("guardada"), 1)
                self.assertGreaterEqual(Usuario.objects.filter(is_active=True, rol=Rol.ADMINISTRADOR).count(), 1)
