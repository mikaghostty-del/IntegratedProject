"""Datos y ayudas compartidas por las pruebas de asignaciones por funcionario.

No es un módulo de pruebas: Django solo recolecta archivos ``test*.py``.
El escenario tiene dos funcionarios compatibles, uno de otra delegación, uno de otro
cargo, uno inactivo, plantilla de 100 % en el período abierto y una plantilla histórica
en un período cerrado.
"""
from datetime import date

from django.test import override_settings

from actividades.models import Actividad, CupoDiario, Evidencia
from actividades.tests.base import BaseActividades, crear_usuario
from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import Item, MetaItem, Periodo


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BaseAsignaciones(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.segundo_item = Item.objects.create(
            nombre="Llamadas telefónicas", cargo=cls.cargo, delegacion=cls.delegacion)
        cls.item_inactivo = Item.objects.create(
            nombre="Campaña antigua", cargo=cls.cargo, delegacion=cls.delegacion, activo=False)
        cls.segundo_item_otro_cargo = Item.objects.create(
            nombre="Informes largos", cargo=cls.otro_cargo, delegacion=cls.delegacion)
        cls.funcionario_2 = crear_usuario(
            "funcionario2@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.funcionario_ajeno = crear_usuario(
            "funcionario.b@example.com", Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)
        cls.funcionario_otro_cargo = crear_usuario(
            "funcionario.c@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.otro_cargo)
        cls.funcionario_inactivo = crear_usuario(
            "inactivo@example.com", Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.funcionario_inactivo.is_active = False
        cls.funcionario_inactivo.save(update_fields=["is_active"])
        cls.periodo_cerrado = Periodo.objects.create(
            nombre="Trimestre anterior", fecha_inicio=date(2026, 7, 1), fecha_fin=date(2026, 9, 30))
        cls.plantilla = MetaItem.objects.create(
            item=cls.item, periodo=cls.periodo, objetivo=10, peso=60)
        cls.plantilla_2 = MetaItem.objects.create(
            item=cls.segundo_item, periodo=cls.periodo, objetivo=5, peso=30)
        cls.plantilla_inactiva = MetaItem.objects.create(
            item=cls.item_inactivo, periodo=cls.periodo, objetivo=3, peso=10)
        cls.plantilla_cerrada = MetaItem.objects.create(
            item=cls.item, periodo=cls.periodo_cerrado, objetivo=99, peso=100)

    def guardar(self, funcionario, valores, *, actor=None, periodo=None, delegacion=None):
        """Escribe por la API pública de escritura; se importa aquí para que el módulo de
        datos compartidos no dependa del servicio (las pruebas de modelo y esquema deben
        poder importarse antes de que exista esa unidad)."""
        from indicadores.asignaciones import guardar_asignaciones

        return guardar_asignaciones(actor or self.delegado, funcionario, periodo or self.periodo,
                                    valores, delegacion=delegacion)

    def trasladar(self, funcionario, *, cargo=None, delegacion=None):
        """Cambia el cargo o la delegación vigente sin tocar las filas históricas.

        La instancia recibida queda como lectura anterior, a propósito: las pruebas
        comprueban que el alcance se decide con los datos vigentes de la base.
        """
        vigente = Usuario.objects.get(pk=funcionario.pk)
        if cargo is not None:
            vigente.cargo = cargo
        if delegacion is not None:
            vigente.delegacion = delegacion
        vigente.save(update_fields=["cargo", "delegacion"])
        return vigente

    def instantanea(self):
        """Estado que una escritura rechazada no puede alterar: filas viejas y contadores."""
        return {
            "metas": list(MetaItem.objects.order_by("pk").values_list("pk", "item_id", "objetivo", "peso")),
            "actividades": list(Actividad.objects.order_by("pk").values_list("pk", "item_id", "funcionario_id")),
            "evidencias": list(Evidencia.objects.order_by("pk").values_list("pk", "estado")),
            "cupos": list(CupoDiario.objects.order_by("pk").values_list("pk")),
            "conteos": (MetaItem.objects.count(), Actividad.objects.count(),
                        Evidencia.objects.count(), CupoDiario.objects.count()),
        }
