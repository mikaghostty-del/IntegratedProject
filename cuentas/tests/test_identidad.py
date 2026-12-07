from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import IntegrityError, connection, models, transaction
from django.db.models.deletion import ProtectedError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from ..validadores import (
    normalizar_correo,
    normalizar_nombre,
    validar_asignaciones,
    validar_booleanos,
)


class EsqueletoPublicoTests(TestCase):
    """Contrato público del acceso básico, sin permisos operativos ni CRUD."""

    def test_nombre_login_resuelve_ruta_publica(self):
        self.assertEqual(reverse("cuentas:login"), "/login/")

    def test_portada_publica_renderiza_enlace_login(self):
        respuesta = self.client.get("/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "landing.html")
        self.assertContains(respuesta, 'href="/login/"')
        self.assertContains(respuesta, "Ingresar al sistema")

    def test_login_renderiza_pagina_y_navegacion_publica(self):
        respuesta = self.client.get("/login/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "cuentas/login.html")
        self.assertTemplateUsed(respuesta, "includes/nav_publico.html")
        self.assertContains(respuesta, 'href="/login/"')

    def test_login_ofrece_formulario_funcional_con_csrf(self):
        respuesta = self.client.get("/login/")
        self.assertContains(respuesta, 'name="csrfmiddlewaretoken"')
        self.assertContains(respuesta, 'name="username"')
        self.assertContains(respuesta, 'name="password"')
        self.assertNotContains(respuesta, "Autenticación no implementada")
        self.assertNotContains(respuesta, "disabled")

    def test_login_rechaza_credenciales_sin_crear_sesion(self):
        respuesta = self.client.post(
            "/login/",
            {"username": "usuario_ficticio", "password": "dato_ficticio"},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("Location", respuesta.headers)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertIsNotNone(respuesta.context)
        self.assertIn("form", respuesta.context)
        self.assertTrue(respuesta.context["form"].errors)


class IdentidadTests(TestCase):
    """Contrato del modelo y del gestor, sin anticipar autenticación HTTP."""

    clave_prueba = "Faro!Bruma-73_Cauce"
    roles = ("Administrador", "Coordinador", "Delegado", "Funcionario")

    def obtener_modelo(self, aplicacion, nombre):
        # Resolver durante la prueba: un modelo ausente debe fallar, no impedir descubrirla.
        try:
            return apps.get_model(aplicacion, nombre)
        except LookupError:
            self.fail(
                f"Falta el modelo {aplicacion}.{nombre} del contrato de identidad."
            )

    def datos_usuario(self, **cambios):
        datos = {
            "email": "ana@example.com",
            "first_name": "Ana",
            "last_name": "Pérez",
            "rol": "Coordinador",
        }
        datos.update(cambios)
        return datos

    def test_modelo_personalizado_es_usuario_de_django(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        self.assertTrue(issubclass(usuario, AbstractUser))
        self.assertIs(get_user_model(), usuario)
        self.assertEqual(usuario.USERNAME_FIELD, "email")
        self.assertTrue({"first_name", "last_name", "rol"}.issubset(usuario.REQUIRED_FIELDS))
        with self.assertRaises(FieldDoesNotExist):
            usuario._meta.get_field("username")

    def test_correo_obligatorio_unico_y_longitud_254(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        campo = usuario._meta.get_field("email")
        self.assertIsInstance(campo, models.EmailField)
        self.assertEqual(campo.max_length, 254)
        self.assertTrue(campo.unique)
        self.assertFalse(campo.blank)
        self.assertFalse(campo.null)

    def test_nombres_y_apellidos_obligatorios(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for nombre in ("first_name", "last_name"):
            with self.subTest(campo=nombre):
                campo = usuario._meta.get_field(nombre)
                self.assertFalse(campo.blank)
                self.assertFalse(campo.null)
                self.assertEqual(campo.max_length, 150)
                for valor in ("", "   "):
                    with self.subTest(valor=valor), self.assertRaises(ValidationError):
                        usuario(**self.datos_usuario(**{nombre: valor})).full_clean()

    def test_rol_unico_obligatorio_sin_valor_predeterminado(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        campo = usuario._meta.get_field("rol")
        self.assertEqual({valor for valor, etiqueta in campo.flatchoices}, set(self.roles))
        self.assertFalse(campo.has_default())
        self.assertFalse(campo.blank)
        self.assertFalse(campo.null)

    def test_relaciones_opcionales_en_esquema_y_protegidas(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for nombre, destino in (("delegacion", "Delegacion"), ("cargo", "Cargo")):
            with self.subTest(campo=nombre):
                campo = usuario._meta.get_field(nombre)
                self.assertIsInstance(campo, models.ForeignKey)
                self.assertTrue(campo.blank)
                self.assertTrue(campo.null)
                self.assertIs(campo.remote_field.on_delete, models.PROTECT)
                self.assertIs(
                    campo.remote_field.model,
                    self.obtener_modelo("organizacion", destino),
                )

    def test_gestor_normaliza_correo_completo_y_guarda_hash(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(
            password=self.clave_prueba,
            **self.datos_usuario(email="  ANA@ÉXAMPLE.COM  "),
        )
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.email, "ana@éxample.com")
        self.assertNotEqual(cuenta.password, self.clave_prueba)
        self.assertTrue(cuenta.check_password(self.clave_prueba))
        self.assertFalse(cuenta.is_staff)
        self.assertFalse(cuenta.is_superuser)
        validate_password(self.clave_prueba, cuenta)

    def test_guardado_directo_normaliza_correo(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario(**self.datos_usuario(email="  ANA@ÉXAMPLE.COM  "))
        cuenta.set_password(self.clave_prueba)
        cuenta.save()
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.email, "ana@éxample.com")
        self.assertTrue(cuenta.check_password(self.clave_prueba))

    def test_actualizacion_correo_con_update_fields_normaliza(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(
            password=self.clave_prueba, **self.datos_usuario()
        )
        cuenta.email = "  NUEVO@EXAMPLE.COM  "
        cuenta.save(update_fields=["email"])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.email, "nuevo@example.com")

    def test_gestor_rechaza_correo_ausente_vacio_o_invalido(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for correo in (None, "", "   ", "sin-arroba", "a" * 243 + "@example.com"):
            with self.subTest(correo=correo), self.assertRaises((ValidationError, ValueError)):
                usuario.objects.create_user(
                    password=self.clave_prueba, **self.datos_usuario(email=correo)
                )
        self.assertEqual(usuario.objects.count(), 0)

    def test_gestor_rechaza_nombres_vacios(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for nombre in ("first_name", "last_name"):
            for valor in ("", "   "):
                with self.subTest(campo=nombre, valor=valor):
                    with self.assertRaises((ValidationError, ValueError)):
                        usuario.objects.create_user(
                            password=self.clave_prueba,
                            **self.datos_usuario(**{nombre: valor}),
                        )
        self.assertEqual(usuario.objects.count(), 0)

    def test_gestor_exige_rol_explicito(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        datos = self.datos_usuario()
        datos.pop("rol")
        with self.assertRaises((ValidationError, ValueError)):
            usuario.objects.create_user(password=self.clave_prueba, **datos)
        self.assertEqual(usuario.objects.count(), 0)

    def test_gestor_rechaza_roles_ajenos_al_contrato(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for rol in (None, "", "   ", "Superadmin", "coordinador", "Delegado,Funcionario"):
            with self.subTest(rol=rol), self.assertRaises((ValidationError, ValueError)):
                usuario.objects.create_user(
                    password=self.clave_prueba, **self.datos_usuario(rol=rol)
                )
        self.assertEqual(usuario.objects.count(), 0)

    def test_roles_globales_admiten_relaciones_ausentes_o_presentes(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = self.obtener_modelo("organizacion", "Cargo").objects.create(nombre="Analista")
        for rol in ("Administrador", "Coordinador"):
            for indice, relaciones in enumerate(({}, {"delegacion": delegacion, "cargo": cargo})):
                with self.subTest(rol=rol, relaciones=indice):
                    cuenta = usuario.objects.create_user(
                        password=self.clave_prueba,
                        **self.datos_usuario(email=f"{rol.lower()}{indice}@example.com", rol=rol),
                        **relaciones,
                    )
                    self.assertEqual(cuenta.rol, rol)
                    self.assertFalse(cuenta.is_staff)
                    self.assertFalse(cuenta.is_superuser)

    def test_delegado_exige_delegacion_y_admite_cargo_opcional(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = self.obtener_modelo("organizacion", "Cargo").objects.create(nombre="Analista")
        with self.assertRaises((ValidationError, ValueError)):
            usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario(rol="Delegado"))
        for indice, cargo_opcional in enumerate((None, cargo)):
            cuenta = usuario.objects.create_user(
                password=self.clave_prueba,
                **self.datos_usuario(email=f"delegado{indice}@example.com", rol="Delegado"),
                delegacion=delegacion,
                cargo=cargo_opcional,
            )
            self.assertEqual(cuenta.delegacion_id, delegacion.pk)
            self.assertEqual(cuenta.cargo_id, cargo_opcional.pk if cargo_opcional else None)

    def test_funcionario_exige_ambas_relaciones(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = self.obtener_modelo("organizacion", "Cargo").objects.create(nombre="Analista")
        for relaciones in ({}, {"delegacion": delegacion}, {"cargo": cargo}):
            with self.subTest(relaciones=relaciones), self.assertRaises((ValidationError, ValueError)):
                usuario.objects.create_user(
                    password=self.clave_prueba,
                    **self.datos_usuario(rol="Funcionario"),
                    **relaciones,
                )
        cuenta = usuario.objects.create_user(
            password=self.clave_prueba,
            **self.datos_usuario(rol="Funcionario"),
            delegacion=delegacion,
            cargo=cargo,
        )
        self.assertEqual(cuenta.delegacion_id, delegacion.pk)
        self.assertEqual(cuenta.cargo_id, cargo.pk)

    def test_clean_valida_rol_y_relaciones_condicionales(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for rol in ("", "Ajeno", "Delegado", "Funcionario"):
            with self.subTest(rol=rol), self.assertRaises(ValidationError):
                usuario(**self.datos_usuario(rol=rol)).clean()

    def test_save_valida_rol_y_relaciones_sin_full_clean_externo(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for rol in ("", "Ajeno", "Delegado", "Funcionario"):
            with self.subTest(rol=rol), self.assertRaises(ValidationError):
                usuario(**self.datos_usuario(rol=rol)).save()
        self.assertEqual(usuario.objects.count(), 0)

    def test_cambio_de_rol_revalida_relaciones_en_save(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        cuenta.rol = "Funcionario"
        with self.assertRaises(ValidationError):
            cuenta.save(update_fields=["rol"])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.rol, "Coordinador")

    def test_create_user_rechaza_banderas_privilegiadas(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for bandera in ("is_staff", "is_superuser"):
            with self.subTest(bandera=bandera), self.assertRaises((ValidationError, ValueError)):
                usuario.objects.create_user(
                    password=self.clave_prueba,
                    **self.datos_usuario(),
                    **{bandera: True},
                )
        self.assertEqual(usuario.objects.count(), 0)

    def test_gestor_rechaza_booleanos_ambiguos(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for bandera in ("is_staff", "is_superuser", "is_active"):
            for valor in ("False", "True", 0, 1, None):
                with self.subTest(bandera=bandera, valor=valor):
                    with self.assertRaises((ValidationError, ValueError)):
                        usuario.objects.create_user(
                            password=self.clave_prueba,
                            **self.datos_usuario(),
                            **{bandera: valor},
                        )
        self.assertEqual(usuario.objects.count(), 0)

    def test_create_user_admite_desactivacion_booleana(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(
            password=self.clave_prueba, **self.datos_usuario(), is_active=False
        )
        cuenta.refresh_from_db()
        self.assertIs(cuenta.is_active, False)

    def test_superusuario_exige_rol_explicito_y_valido(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        datos = self.datos_usuario()
        datos.pop("rol")
        for cambios in ({}, {"rol": "Ajeno"}, {"rol": ""}):
            with self.subTest(cambios=cambios), self.assertRaises((ValidationError, ValueError)):
                usuario.objects.create_superuser(password=self.clave_prueba, **datos, **cambios)
        self.assertEqual(usuario.objects.count(), 0)

    def test_superusuario_no_deriva_rol_de_banderas_tecnicas(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_superuser(
            password=self.clave_prueba, **self.datos_usuario(rol="Coordinador")
        )
        self.assertEqual(cuenta.rol, "Coordinador")
        self.assertTrue(cuenta.is_staff)
        self.assertTrue(cuenta.is_superuser)
        self.assertTrue(cuenta.check_password(self.clave_prueba))

    def test_superusuario_rechaza_banderas_falsas_o_ambiguas(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for bandera in ("is_staff", "is_superuser"):
            for valor in (False, "True", "False", 1, 0, None):
                with self.subTest(bandera=bandera, valor=valor):
                    with self.assertRaises((ValidationError, ValueError)):
                        usuario.objects.create_superuser(
                            password=self.clave_prueba,
                            **self.datos_usuario(),
                            **{bandera: valor},
                        )
        self.assertEqual(usuario.objects.count(), 0)

    def test_correo_duplicado_con_otras_mayusculas_es_rechazado(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        with self.assertRaises((ValidationError, IntegrityError)), transaction.atomic():
            usuario.objects.create_user(
                password=self.clave_prueba,
                **self.datos_usuario(email="  ANA@EXAMPLE.COM  "),
            )
        self.assertEqual(usuario.objects.count(), 1)

    def test_base_rechaza_correo_exactamente_duplicado(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        with self.assertRaises(IntegrityError), transaction.atomic():
            usuario.objects.bulk_create([usuario(**self.datos_usuario())])
        self.assertEqual(usuario.objects.count(), 1)

    def test_base_rechaza_duplicado_ascii_sin_normalizacion_python(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        if not connection.features.supports_expression_indexes:
            self.skipTest("El motor no admite índices funcionales para esta restricción.")
        usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        # SQLite lower no ofrece la misma cobertura Unicode que Python lower.
        with self.assertRaises(IntegrityError), transaction.atomic():
            usuario.objects.bulk_create([usuario(**self.datos_usuario(email="ANA@EXAMPLE.COM"))])
        self.assertEqual(usuario.objects.count(), 1)

    def test_base_rechaza_roles_invalidos_en_escritura_directa(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for rol in ("", "Ajeno", None):
            with self.subTest(rol=rol):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    usuario.objects.bulk_create([usuario(**self.datos_usuario(rol=rol))])
        self.assertEqual(usuario.objects.count(), 0)

    def test_base_rechaza_relaciones_condicionales_ausentes(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = self.obtener_modelo("organizacion", "Cargo").objects.create(nombre="Analista")
        casos = (
            ("Delegado", {}),
            ("Funcionario", {}),
            ("Funcionario", {"delegacion": delegacion}),
            ("Funcionario", {"cargo": cargo}),
        )
        for rol, relaciones in casos:
            with self.subTest(rol=rol, relaciones=relaciones):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    usuario.objects.bulk_create([
                        usuario(**self.datos_usuario(rol=rol), **relaciones)
                    ])
        self.assertEqual(usuario.objects.count(), 0)

    def test_catalogos_se_reutilizan_y_su_borrado_esta_protegido(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cargo = self.obtener_modelo("organizacion", "Cargo").objects.create(nombre="Analista")
        for indice in range(2):
            cuenta = usuario.objects.create_user(
                password=self.clave_prueba,
                **self.datos_usuario(email=f"funcionario{indice}@example.com", rol="Funcionario"),
                delegacion=delegacion,
                cargo=cargo,
            )
            self.assertEqual(cuenta.delegacion_id, delegacion.pk)
            self.assertEqual(cuenta.cargo_id, cargo.pk)
        for catalogo in (delegacion, cargo):
            with self.subTest(catalogo=catalogo._meta.label), self.assertRaises(ProtectedError):
                catalogo.delete()
        self.assertEqual(usuario.objects.count(), 2)
        self.assertTrue(type(delegacion).objects.filter(pk=delegacion.pk).exists())
        self.assertTrue(type(cargo).objects.filter(pk=cargo.pk).exists())

    def test_usuario_sin_referencias_puede_borrarse(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        identificador = cuenta.pk
        cuenta.delete()
        self.assertFalse(usuario.objects.filter(pk=identificador).exists())

    def test_gestores_rechazan_clave_debil_o_ausente_antes_de_persistir(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for metodo in (usuario.objects.create_user, usuario.objects.create_superuser):
            for clave in (None, "", "123", "password", "123456789"):
                with self.subTest(metodo=metodo.__name__, clave=clave):
                    with self.assertRaises(ValidationError):
                        metodo(password=clave, **self.datos_usuario())
        self.assertEqual(usuario.objects.count(), 0)

    def test_full_clean_normaliza_antes_de_validar_correo(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario(**self.datos_usuario(email="  ANA@ÉXAMPLE.COM  "))
        cuenta.set_password(self.clave_prueba)
        cuenta.full_clean()
        self.assertEqual(cuenta.email, "ana@éxample.com")

    def test_guardado_directo_rechaza_correo_y_nombres_invalidos(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for cambios in (
            {"email": "sin-arroba"},
            {"email": "   "},
            {"first_name": "   "},
            {"last_name": "   "},
            {"first_name": "N" * 151},
            {"last_name": "A" * 151},
        ):
            with self.subTest(cambios=cambios), self.assertRaises(ValidationError):
                cuenta = usuario(**self.datos_usuario(**cambios))
                cuenta.set_password(self.clave_prueba)
                cuenta.save()
        self.assertEqual(usuario.objects.count(), 0)

    def test_guardado_parcial_no_usa_delegacion_excluida_para_validar(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cuenta = usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        cuenta.rol = "Delegado"
        cuenta.delegacion = delegacion
        with self.assertRaises(ValidationError):
            cuenta.save(update_fields=["rol"])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.rol, "Coordinador")
        self.assertIsNone(cuenta.delegacion_id)

    def test_guardado_parcial_no_usa_rol_excluido_para_quitar_delegacion(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cuenta = usuario.objects.create_user(
            password=self.clave_prueba,
            **self.datos_usuario(rol="Delegado"),
            delegacion=delegacion,
        )
        cuenta.rol = "Coordinador"
        cuenta.delegacion = None
        with self.assertRaises(ValidationError):
            cuenta.save(update_fields=["delegacion"])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.rol, "Delegado")
        self.assertEqual(cuenta.delegacion_id, delegacion.pk)

    def test_guardado_parcial_admite_cambio_coherente_con_attname_fk(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        delegacion = self.obtener_modelo("organizacion", "Delegacion").objects.create(nombre="Norte")
        cuenta = usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        cuenta.rol = "Delegado"
        cuenta.delegacion_id = delegacion.pk
        cuenta.email = "excluido@example.com"
        cuenta.save(update_fields=["rol", "delegacion_id"])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.rol, "Delegado")
        self.assertEqual(cuenta.delegacion_id, delegacion.pk)
        self.assertEqual(cuenta.email, "ana@example.com")

    def test_guardado_parcial_vacio_no_modifica_la_base(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        cuenta = usuario.objects.create_user(password=self.clave_prueba, **self.datos_usuario())
        cuenta.email = "sin-arroba"
        cuenta.save(update_fields=[])
        cuenta.refresh_from_db()
        self.assertEqual(cuenta.email, "ana@example.com")

    def test_modelo_rechaza_referencias_inexistentes(self):
        usuario = self.obtener_modelo("cuentas", "Usuario")
        for cambios in ({"delegacion_id": 987654}, {"cargo_id": 987654}):
            with self.subTest(cambios=cambios), self.assertRaises(ValidationError):
                cuenta = usuario(**self.datos_usuario(), **cambios)
                cuenta.set_password(self.clave_prueba)
                cuenta.save()
        self.assertEqual(usuario.objects.count(), 0)


class ValidadoresIdentidadTests(SimpleTestCase):
    """Reglas puras: estas pruebas prohíben acceder a la base de datos."""

    def test_correo_normaliza_direccion_completa_y_rechaza_invalidos(self):
        self.assertEqual(normalizar_correo("  ANA@ÉXAMPLE.COM  "), "ana@éxample.com")
        for valor in (None, "", "   ", "sin-arroba", "ána@example.com", "a" * 243 + "@example.com"):
            with self.subTest(valor=valor), self.assertRaises(ValidationError):
                normalizar_correo(valor)

    def test_nombre_recorta_espacios_y_valida_limite(self):
        self.assertEqual(normalizar_nombre("  Ana  "), "Ana")
        self.assertEqual(normalizar_nombre("N" * 150), "N" * 150)
        for valor in (None, "", "\t\n", "N" * 151):
            with self.subTest(valor=valor), self.assertRaises(ValidationError):
                normalizar_nombre(valor)

    def test_roles_globales_no_exigen_relaciones(self):
        for rol in ("Administrador", "Coordinador"):
            for delegacion in (None, 1):
                for cargo in (None, 2):
                    with self.subTest(rol=rol, delegacion=delegacion, cargo=cargo):
                        validar_asignaciones(rol, delegacion, cargo)

    def test_delegado_y_funcionario_exigen_relaciones_correctas(self):
        validar_asignaciones("Delegado", 1, None)
        validar_asignaciones("Delegado", 1, 2)
        validar_asignaciones("Funcionario", 1, 2)
        for rol, delegacion, cargo in (
            ("Delegado", None, None), ("Delegado", None, 2),
            ("Funcionario", None, None), ("Funcionario", 1, None),
            ("Funcionario", None, 2),
        ):
            with self.subTest(rol=rol, delegacion=delegacion, cargo=cargo):
                with self.assertRaises(ValidationError):
                    validar_asignaciones(rol, delegacion, cargo)

    def test_rol_invalido_no_se_sustituye_por_otro(self):
        for rol in (None, "", "   ", "Ajeno", "coordinador", ["Delegado", "Funcionario"]):
            with self.subTest(rol=rol), self.assertRaises(ValidationError):
                validar_asignaciones(rol, 1, 2)

    def test_referencias_multiples_no_cumplen_cardinalidad(self):
        for referencias in ([1, 2], (1, 2), {1, 2}, {"id": 1}):
            with self.subTest(referencias=referencias):
                with self.assertRaises(ValidationError):
                    validar_asignaciones("Coordinador", referencias, None)
                with self.assertRaises(ValidationError):
                    validar_asignaciones("Coordinador", None, referencias)

    def test_booleanos_tecnicos_requieren_tipo_exacto(self):
        for campo in ("is_staff", "is_superuser", "is_active"):
            validar_booleanos({campo: True})
            validar_booleanos({campo: False})
            for valor in (None, "True", "False", 0, 1):
                with self.subTest(campo=campo, valor=valor), self.assertRaises(ValidationError):
                    validar_booleanos({campo: valor})
