"""Datos ficticios y ayudas comunes para las pruebas de Actividades."""

import io
import shutil
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, Item, Periodo
from organizacion.models import Cargo, Delegacion

CLAVE = "Clave-segura-2026!"
HOY = date(2026, 10, 15)


def imagen_png(nombre="foto.png"):
    """Imagen PNG real y mínima, para que Pillow la reconozca."""
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, "PNG")
    return SimpleUploadedFile(nombre, buffer.getvalue(), content_type="image/png")


def crear_usuario(correo, rol, delegacion=None, cargo=None):
    return Usuario.objects.create_user(
        correo, CLAVE, first_name="Prueba", last_name=rol, rol=rol,
        delegacion=delegacion, cargo=cargo,
    )


def crear_asignacion(funcionario, item, periodo=None, objetivo=1, peso=100):
    """Asignación personal válida: la meta propia que habilita el aporte del funcionario.

    Sin ``periodo`` se usa el período abierto del escenario, que es el que cubre las
    fechas de las actividades de prueba. La plantilla por cargo (``MetaItem``) no se
    toca: sigue siendo la referencia compartida de pautas y metas.
    """
    if periodo is None:
        periodo = Periodo.objects.get(abierto=True)
    return AsignacionMetaFuncionario.objects.create(
        funcionario=funcionario, item=item, periodo=periodo,
        objetivo=objetivo, peso=peso,
    )


class BaseActividades(TestCase):
    """Escenario: una delegación con funcionario y delegado, y otra ajena."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        carpeta = tempfile.mkdtemp()
        cls.addClassCleanup(shutil.rmtree, carpeta, ignore_errors=True)
        cls.enterClassContext(override_settings(MEDIA_ROOT=carpeta))

    @classmethod
    def setUpTestData(cls):
        cls.delegacion = Delegacion.objects.create(nombre="Delegación A (demo)")
        cls.otra_delegacion = Delegacion.objects.create(nombre="Delegación B (demo)")
        cls.cargo = Cargo.objects.create(nombre="Cargo demo")
        cls.otro_cargo = Cargo.objects.create(nombre="Otro cargo demo")
        cls.periodo = Periodo.objects.create(
            nombre="Trimestre demo", fecha_inicio=date(2026, 10, 1),
            fecha_fin=date(2026, 12, 31), abierto=True,
        )
        cls.item = Item.objects.create(
            nombre="Visitas a terreno", cargo=cls.cargo, delegacion=cls.delegacion,
        )
        cls.item_otra_delegacion = Item.objects.create(
            nombre="Visitas B", cargo=cls.cargo, delegacion=cls.otra_delegacion,
        )
        cls.item_otro_cargo = Item.objects.create(
            nombre="Informes", cargo=cls.otro_cargo, delegacion=cls.delegacion,
        )
        cls.funcionario = crear_usuario(
            "funcionario@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.delegado = crear_usuario("delegado@example.com", Rol.DELEGADO, cls.delegacion)
        cls.delegado_ajeno = crear_usuario(
            "delegado.b@example.com", Rol.DELEGADO, cls.otra_delegacion)
        cls.coordinador = crear_usuario("coordinador@example.com", Rol.COORDINADOR)
        cls.administrador = crear_usuario("admin@example.com", Rol.ADMINISTRADOR)

    def crear_actividad(self, **cambios):
        from actividades.models import Actividad

        datos = dict(
            funcionario=self.funcionario, item=self.item, fecha=HOY,
            descripcion="Atención a un vecino (dato ficticio)", accion="Derivación a DIDECO",
            contacto="Vecino Demo", telefono="+56912345678",
        )
        datos.update(cambios)
        return Actividad.objects.create(**datos)

    def crear_evidencia(self, actividad=None):
        from actividades.models import Evidencia

        return Evidencia.objects.create(
            actividad=actividad or self.crear_actividad(), archivo=imagen_png())
