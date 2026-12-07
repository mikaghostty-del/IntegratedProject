"""Complementos de la agenda: Tubo paginado, selector de tema y usuarios de demostración."""

from django.contrib.auth import authenticate
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from actividades.historial import CambioActividad
from actividades.models import Actividad, Evidencia
from actividades.tests.base import BaseActividades
from cuentas.models import Usuario
from cuentas.validadores import Rol


class TuboPaginadoTests(BaseActividades):
    def setUp(self):
        for i in range(25):
            self.crear_actividad(descripcion=f"Marcada {i:02d}", ingresa_agenda=True)

    def abrir(self, **parametros):
        self.client.force_login(self.funcionario)
        return self.client.get("/agenda/tubo/", {'seccion': 'mis', **parametros})

    def test_20_por_pagina_y_conserva_filtros(self):
        primera = self.abrir(estado="sin_evidencia")
        self.assertEqual(len(primera.context["actividades"]), 20)
        self.assertContains(primera, "Mostrando 1–20 de 25 actividades en la agenda")
        self.assertContains(primera, "seccion=mis&amp;estado=sin_evidencia&amp;pagina=2")
        self.assertEqual(len(self.abrir(estado="sin_evidencia", pagina=2).context["actividades"]), 5)

    def test_el_resumen_global_no_se_pagina(self):
        self.client.force_login(self.coordinador)
        respuesta = self.client.get("/agenda/tubo/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertNotIn("pagina", respuesta.context)


class TemaTests(TestCase):
    def test_landing_y_login_ofrecen_el_selector(self):
        for ruta in ("/", reverse("cuentas:login")):
            respuesta = self.client.get(ruta)
            self.assertContains(respuesta, 'data-tema-toggle', count=1)
            self.assertContains(respuesta, 'data-tema-icon="oscuro"')
            self.assertContains(respuesta, "agenda/tema.css")


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class UsuariosDeDemostracionTests(TestCase):
    def setUp(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        self.temporal = TemporaryDirectory(dir=Path(__file__).resolve().parent.parent.parent / ".venv")
        self.addCleanup(self.temporal.cleanup)
        self.media = Path(self.temporal.name)
        ajustes = override_settings(MEDIA_ROOT=self.media)
        ajustes.enable()
        self.addCleanup(ajustes.disable)
        (self.media / "ajeno.txt").write_bytes(b"conservar")
        (self.media / "evidencias").mkdir()
        (self.media / "evidencias" / "demo_evidencia.png").write_bytes(b"imagen ajena")

    def ejecutar(self, **opciones):
        from io import StringIO
        salida, errores = StringIO(), StringIO()
        resultado = call_command("crear_usuarios_demo", por_cargo=opciones.pop("por_cargo", 1),
                                 stdout=salida, stderr=errores, no_color=True, **opciones)
        self.assertIsNone(resultado)
        self.assertEqual(errores.getvalue(), "")
        return salida.getvalue()

    def instantanea(self):
        from django.apps import apps
        from django.db import connection
        filas = {m._meta.label: list(m.objects.order_by("pk").values()) for m in apps.get_models()}
        with connection.cursor() as cursor:
            cursor.execute("SELECT * FROM sqlite_sequence ORDER BY name")
            secuencias = cursor.fetchall()
        archivos = {str(p.relative_to(self.media)): p.read_bytes()
                    for p in self.media.rglob("*") if p.is_file()}
        return filas, secuencias, archivos

    def rechazar(self, mensaje, **opciones):
        from io import StringIO
        from django.core.management.base import CommandError
        antes = self.instantanea()
        salida, errores = StringIO(), StringIO()
        with self.assertRaisesMessage(CommandError, mensaje) as capturada:
            call_command("crear_usuarios_demo", por_cargo=opciones.pop("por_cargo", 1),
                         stdout=salida, stderr=errores, **opciones)
        self.assertEqual(str(capturada.exception), mensaje)
        self.assertEqual(capturada.exception.returncode, 1)
        self.assertEqual((salida.getvalue(), errores.getvalue()), ("", ""))
        self.assertEqual(antes, self.instantanea())

    def test_rechaza_cantidades_no_positivas_antes_de_limpiar(self):
        self.ejecutar()
        for cantidad in (0, -1):
            for forzar in (False, True):
                with self.subTest(cantidad=cantidad, forzar=forzar):
                    self.rechazar("--por-cargo debe ser un entero mayor que cero.",
                                  por_cargo=cantidad, limpiar=True, forzar=forzar)

    def test_exige_desarrollo_incluso_con_forzar(self):
        for forzar in (False, True):
            with self.subTest(forzar=forzar), override_settings(DEBUG=False):
                self.rechazar("Solo se permite crear datos de demostración con DEBUG=True.",
                              limpiar=True, forzar=forzar)

    def test_base_canonica_no_admite_forzar(self):
        from unittest.mock import patch
        from django.conf import settings
        for forzar in (False, True):
            with self.subTest(forzar=forzar), patch.dict(settings.DATABASES["default"], NAME="db_equipo_demo.sqlite3"):
                self.rechazar("Esta es la base canónica del equipo (db_equipo_demo.sqlite3). "
                              "Use una base propia: defina DJANGO_DB_NAME con otro nombre.",
                              limpiar=True, forzar=forzar)

    def test_alias_canonico_no_admite_limpiar_ni_forzar(self):
        from pathlib import Path
        from unittest.mock import patch
        from django.conf import settings
        self.ejecutar()
        canonica = self.media / "db_equipo_demo.sqlite3"
        canonica.write_bytes(b"base canonica sintetica; no abrir como SQLite")
        alias = self.media / "demo-alias.sqlite3"
        alias.hardlink_to(canonica)
        self.assertTrue(alias.samefile(canonica))
        for tipo in (str, Path):
            for relativa in (False, True):
                nombre = tipo(alias.name if relativa else alias)
                for forzar in (False, True):
                    with self.subTest(tipo=tipo, relativa=relativa, forzar=forzar), \
                            override_settings(BASE_DIR=self.media), \
                            patch.dict(settings.DATABASES["default"], NAME=nombre):
                        self.rechazar("Esta es la base canónica del equipo (db_equipo_demo.sqlite3). "
                                      "Use una base propia: defina DJANGO_DB_NAME con otro nombre.",
                                      limpiar=True, forzar=forzar)

    def test_siembra_una_asignacion_propia_por_funcionario(self):
        """S1-S3: la demo deja a cada Funcionario su propia copia de la pauta del cargo."""
        from indicadores.models import AsignacionMetaFuncionario, Periodo
        self.ejecutar()
        abierto = Periodo.objects.get(abierto=True)
        personas = list(Usuario.objects.filter(rol=Rol.FUNCIONARIO))
        self.assertEqual(len(personas), 54)
        for persona in personas:
            filas = list(AsignacionMetaFuncionario.objects.filter(funcionario=persona))
            self.assertEqual(len(filas), 6, persona.email)
            self.assertEqual(sum(fila.peso for fila in filas), 100)
            for fila in filas:
                self.assertEqual(fila.periodo_id, abierto.pk)
                self.assertEqual(fila.item.cargo_id, persona.cargo_id)
                self.assertEqual(fila.item.delegacion_id, persona.delegacion_id)
                self.assertGreaterEqual(fila.objetivo, 1)

    def test_cantidad_personal_sigue_la_pauta_y_no_el_total_del_cargo(self):
        """S2 y S7: la copia no reparte la cantidad del cargo entre sus funcionarios."""
        from agenda.management.commands.crear_usuarios_demo import ITEMS, PAUTAS
        from indicadores.models import AsignacionMetaFuncionario, MetaItem
        self.ejecutar(limpiar=Usuario.objects.exists(), por_cargo=2)
        persona = Usuario.objects.filter(rol=Rol.FUNCIONARIO, cargo__nombre='Rural').first()
        fila = AsignacionMetaFuncionario.objects.get(funcionario=persona, item__nombre=ITEMS[0])
        self.assertEqual((fila.peso, fila.objetivo), tuple(PAUTAS['Rural'][0]))
        # La planilla del cargo conserva su total (30 × 2) sin copiarse a cada persona.
        self.assertEqual(MetaItem.objects.get(item=fila.item, periodo=fila.periodo).objetivo, 60)

    def test_rechaza_asignaciones_personales_ajenas_a_la_demo(self):
        from datetime import date, timedelta
        from indicadores.models import AsignacionMetaFuncionario, MetaItem, Periodo
        self.ejecutar()
        abierto = Periodo.objects.get(abierto=True)
        cierre = abierto.fecha_inicio - timedelta(days=1)
        trimestre = (cierre.month - 1) // 3 + 1
        # Trimestre calendario anterior ya cerrado y con pauta demo: así la única fila
        # fuera de lo que crea el comando es la asignación personal ajena.
        anterior = Periodo.objects.create(
            nombre=f"Q{trimestre} {cierre.year}",
            fecha_inicio=date(cierre.year, trimestre * 3 - 2, 1), fecha_fin=cierre)
        item = Actividad.objects.first().item
        MetaItem.objects.create(item=item, periodo=anterior, objetivo=1, peso=100)
        persona = Usuario.objects.filter(rol=Rol.FUNCIONARIO).first()
        AsignacionMetaFuncionario.objects.create(
            funcionario=persona, item=item, periodo=anterior, objetivo=1, peso=100)
        for limpiar in (False, True):
            for forzar in (False, True):
                with self.subTest(limpiar=limpiar, forzar=forzar):
                    self.rechazar("La base contiene datos ajenos a la demostración. "
                                  "Use una base vacía exclusiva.", limpiar=limpiar, forzar=forzar)

    def test_rechaza_catalogos_ajenos_sin_usuarios(self):
        from datetime import date
        from django.db import transaction
        from indicadores.models import Periodo, Item
        from organizacion.models import Delegacion, Cargo
        casos = [lambda: Delegacion.objects.create(nombre="Centro"),
                 lambda: Delegacion.objects.create(nombre="Ajena"),
                 lambda: Cargo.objects.create(nombre="Ajeno"),
                 lambda: Periodo.objects.create(nombre="Ajeno", fecha_inicio=date(2020, 1, 1),
                                                fecha_fin=date(2020, 3, 31)),
                 lambda: Item.objects.create(nombre="Ajeno", delegacion=Delegacion.objects.create(nombre="Centro"),
                                             cargo=Cargo.objects.create(nombre="Rural"))]
        for i, crear in enumerate(casos):
            with self.subTest(caso=i), transaction.atomic():
                crear()
                for forzar in (False, True):
                    self.rechazar("La base contiene datos ajenos a la demostración. Use una base vacía exclusiva.",
                                  limpiar=True, forzar=forzar)
                transaction.set_rollback(True)

    def test_rechaza_datos_mixtos_sin_tocar_actividad_ni_media(self):
        from organizacion.models import Delegacion
        self.ejecutar()
        Delegacion.objects.create(nombre="Municipal real")
        for limpiar in (False, True):
            for forzar in (False, True):
                self.rechazar("La base contiene datos ajenos a la demostración. Use una base vacía exclusiva.",
                              limpiar=limpiar, forzar=forzar)

    def test_rechaza_usuario_y_actividad_ajenos_en_demo(self):
        self.ejecutar()
        original = Actividad.objects.first()
        usuario = Usuario(email="persona@example.test", first_name="Persona", last_name="Sintética",
                          rol=Rol.FUNCIONARIO, delegacion=original.funcionario.delegacion,
                          cargo=original.funcionario.cargo)
        usuario.set_unusable_password()
        usuario.save()
        Actividad.objects.create(funcionario=usuario, item=original.item, fecha=original.fecha,
                                 descripcion="Actividad ajena sintética")
        for forzar in (False, True):
            self.rechazar("La base contiene datos ajenos a la demostración. Use una base vacía exclusiva.",
                          limpiar=True, forzar=forzar)

    def test_repeticion_avisa_y_reset_conserva_contratos(self):
        from django.core.management import load_command_class
        primera = self.ejecutar(forzar=True)
        self.assertTrue(primera.endswith("(ver Usuarios).\n"))
        self.assertFalse("/admin/" in primera)
        antes = self.instantanea()
        self.assertEqual(self.ejecutar(), "Ya hay datos de demostración. Use --limpiar para reiniciarlos.\n")
        self.assertEqual(antes, self.instantanea())
        segunda = self.ejecutar(limpiar=True, forzar=True)
        self.assertIn("Datos de demostración anteriores eliminados.\nListo:", segunda)
        self.assertNotEqual(primera.split("CONTRASEÑA")[1], segunda.split("CONTRASEÑA")[1])
        self.assertEqual(Usuario.objects.count(), 62)
        self.assertEqual((self.media / "ajeno.txt").read_bytes(), b"conservar")
        self.assertEqual((self.media / "evidencias" / "demo_evidencia.png").read_bytes(), b"imagen ajena")
        comando = load_command_class("agenda", "crear_usuarios_demo")
        ayuda = comando.create_parser("manage.py", "crear_usuarios_demo").format_help()
        for opcion in ("--limpiar", "--por-cargo", "--forzar"):
            self.assertIn(opcion, ayuda)
        self.assertIn("no omite", ayuda)

    def test_crea_un_usuario_por_rol_con_actividades_e_historial(self):
        from pathlib import Path
        for tipo in (str, Path):
            with self.subTest(tipo=tipo), override_settings(MEDIA_ROOT=tipo(self.media)):
                salida = self.ejecutar(limpiar=Usuario.objects.exists())
                clave = salida.split("CONTRASEÑA DE TODAS LAS CUENTAS: ")[1].splitlines()[0]
                self.assertGreaterEqual(len(clave), 32)
                admin = Usuario.objects.get(email="administrador@sgr.demo")
                self.assertFalse(admin.is_staff)
                self.assertFalse(admin.is_superuser)
        self.assertEqual(Usuario.objects.filter(rol=Rol.ADMINISTRADOR).count(), 1)
        self.assertEqual(Usuario.objects.filter(rol=Rol.COORDINADOR).count(), 1)
        self.assertEqual(Usuario.objects.filter(rol=Rol.DELEGADO).count(), 6)
        self.assertEqual(Usuario.objects.filter(rol=Rol.FUNCIONARIO).count(), 54)
        for correo in ("administrador@sgr.demo", "coordinador@sgr.demo", "delegado.centro@sgr.demo",
                       "funcionario.centro@sgr.demo"):
            self.assertIsNotNone(authenticate(username=correo, password=clave), correo)
        self.assertTrue(Actividad.objects.exists())
        self.assertTrue(Actividad.objects.filter(codigo__regex=r"^ACT-\d{4}-\d{6}$").count() == Actividad.objects.count())
        self.assertTrue(CambioActividad.objects.exists())
        self.assertTrue(Evidencia.objects.filter(estado="aprobada").exists())
