"""Reglas de Actividad: validez, código único e inmutable, y conteo para el avance."""

from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction

from cuentas.validadores import Rol
from indicadores.models import Periodo

from .base import HOY, BaseActividades, crear_asignacion, crear_usuario


class CrearActividad(BaseActividades):
    def test_guarda_actividad_valida_con_los_datos_del_registro(self):
        actividad = self.crear_actividad()
        actividad.refresh_from_db()
        self.assertEqual(actividad.funcionario, self.funcionario)
        self.assertEqual(actividad.item, self.item)
        self.assertEqual(actividad.fecha, HOY)
        self.assertFalse(actividad.ingresa_agenda)

    def test_rechaza_a_quien_no_es_funcionario(self):
        for usuario in (self.delegado, self.coordinador, self.administrador):
            with self.subTest(rol=usuario.rol):
                with self.assertRaises(ValidationError) as ctx:
                    self.crear_actividad(funcionario=usuario)
                self.assertIn("funcionario", ctx.exception.message_dict)

    def test_rechaza_item_de_otro_cargo_o_de_otra_delegacion(self):
        for item in (self.item_otro_cargo, self.item_otra_delegacion):
            with self.subTest(item=item.nombre):
                with self.assertRaises(ValidationError) as ctx:
                    self.crear_actividad(item=item)
                self.assertIn("item", ctx.exception.message_dict)

    def test_rechaza_item_inactivo(self):
        self.item.activo = False
        self.item.save()
        with self.assertRaises(ValidationError) as ctx:
            self.crear_actividad()
        self.assertIn("item", ctx.exception.message_dict)

    def test_rechaza_fecha_fuera_del_periodo_abierto(self):
        with self.assertRaises(ValidationError) as ctx:
            self.crear_actividad(fecha=date(2027, 3, 1))
        self.assertIn("fecha", ctx.exception.message_dict)

    def test_rechaza_si_no_hay_periodo_abierto(self):
        Periodo.objects.update(abierto=False)
        with self.assertRaises(ValidationError) as ctx:
            self.crear_actividad()
        self.assertIn("fecha", ctx.exception.message_dict)

    def test_rechaza_descripcion_vacia_y_telefono_invalido(self):
        casos = {"descripcion": "   ", "telefono": "abc"}
        for campo, valor in casos.items():
            with self.subTest(campo=campo):
                with self.assertRaises(ValidationError) as ctx:
                    self.crear_actividad(**{campo: valor})
                self.assertIn(campo, ctx.exception.message_dict)


class CodigoDeActividad(BaseActividades):
    def test_codigo_tiene_formato_y_es_unico(self):
        a, b = self.crear_actividad(), self.crear_actividad()
        self.assertRegex(a.codigo, r"^ACT-2026-\d{6}$")
        self.assertRegex(b.codigo, r"^ACT-2026-\d{6}$")
        self.assertNotEqual(a.codigo, b.codigo)

    def test_codigo_es_inmutable(self):
        actividad = self.crear_actividad()
        original = actividad.codigo
        actividad.codigo = "ACT-2026-999999"
        with self.assertRaises(ValidationError):
            actividad.save()
        actividad.refresh_from_db()
        self.assertEqual(actividad.codigo, original)

    def test_editar_otros_campos_conserva_el_codigo(self):
        actividad = self.crear_actividad()
        original = actividad.codigo
        actividad.accion = "Acción corregida"
        actividad.save()
        actividad.refresh_from_db()
        self.assertEqual(actividad.codigo, original)


class PuedeEditar(BaseActividades):
    def test_dueno_edita_si_no_hay_evidencia_o_fue_rechazada(self):
        actividad = self.crear_actividad()
        self.assertTrue(actividad.puede_editar(self.funcionario))
        evidencia = self.crear_evidencia(actividad)
        self.assertFalse(actividad.puede_editar(self.funcionario))  # pendiente
        evidencia.rechazar(self.delegado, "Foto borrosa")
        actividad.refresh_from_db()
        self.assertTrue(actividad.puede_editar(self.funcionario))

    def test_nadie_mas_edita_ni_siquiera_el_delegado(self):
        actividad = self.crear_actividad()
        otro = crear_usuario(
            "otro@example.com", Rol.FUNCIONARIO, self.delegacion, self.cargo)
        for usuario in (otro, self.delegado, self.coordinador, self.administrador):
            with self.subTest(usuario=usuario.email):
                self.assertFalse(actividad.puede_editar(usuario))

    def test_no_edita_una_actividad_aprobada(self):
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad).aprobar(self.delegado)
        actividad.refresh_from_db()
        self.assertFalse(actividad.puede_editar(self.funcionario))


class AvanceDesdeActividades(BaseActividades):
    """Contrato con indicadores: solo cuenta lo aprobado, una vez por actividad."""

    def setUp(self):
        crear_asignacion(self.funcionario, self.item, objetivo=1, peso=100)

    def decidir(self, evidencia):
        actividad = evidencia.actividad
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo="ejecucion", beneficiario="otro", puntuar=True)

    def aprobadas(self, periodo=None):
        from actividades.models import Actividad

        return Actividad.aprobadas_de(self.funcionario, self.item, periodo or self.periodo)

    def test_solo_las_aprobadas_suman(self):
        aprobada = self.crear_evidencia()
        rechazada = self.crear_evidencia()
        self.crear_evidencia()  # queda pendiente
        aprobada.aprobar(self.delegado)
        self.decidir(aprobada)
        rechazada.rechazar(self.delegado, "No corresponde")
        self.assertEqual(self.aprobadas().count(), 1)
        self.assertEqual(self.aprobadas().get().pk, aprobada.actividad.pk)

    def test_actividad_sin_evidencia_no_suma(self):
        self.crear_actividad()
        self.assertEqual(self.aprobadas().count(), 0)

    def test_no_cuenta_fuera_del_periodo_consultado(self):
        self.crear_evidencia().aprobar(self.delegado)
        otro = Periodo.objects.create(
            nombre="Otro", fecha_inicio=date(2026, 1, 1),
            fecha_fin=date(2026, 3, 31), abierto=False)
        self.assertEqual(self.aprobadas(otro).count(), 0)

    def test_aprobar_tras_correccion_cuenta_una_sola_vez(self):
        from .base import imagen_png

        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        self.assertEqual(self.aprobadas().count(), 0)
        evidencia.corregir(self.funcionario, imagen_png("nueva.png"))
        evidencia.aprobar(self.delegado)
        self.decidir(evidencia)
        self.assertEqual(self.aprobadas().count(), 1)
