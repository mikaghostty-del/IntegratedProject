"""Evidencia: estados, quién puede validar, historial y corrección."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from cuentas.validadores import Rol
from cuentas.models import Usuario

from .base import BaseActividades, crear_usuario, imagen_png


class EstadoInicial(BaseActividades):
    def test_nace_pendiente_y_sin_validador(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertIsNone(evidencia.validador)
        self.assertIsNone(evidencia.validada_en)

    def test_una_actividad_tiene_una_sola_evidencia(self):
        from actividades.models import Evidencia

        actividad = self.crear_actividad()
        self.crear_evidencia(actividad)
        with self.assertRaises((IntegrityError, ValidationError)):
            with transaction.atomic():
                Evidencia.objects.create(actividad=actividad, archivo=imagen_png("b.png"))

    def test_rechaza_archivo_con_formato_no_permitido(self):
        from actividades.models import Evidencia

        actividad = self.crear_actividad()
        with self.assertRaises(ValidationError):
            Evidencia.objects.create(actividad=actividad, archivo=imagen_png("foto.gif"))


class Aprobar(BaseActividades):
    def test_el_delegado_de_la_misma_delegacion_aprueba(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.APROBADA)
        self.assertEqual(evidencia.validador, self.delegado)
        self.assertIsNotNone(evidencia.validada_en)

    def test_deja_registro_en_el_historial(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        registro = evidencia.validaciones.get()
        self.assertEqual(registro.verificador, self.delegado)
        self.assertEqual(registro.resultado, "aprobada")


class Rechazar(BaseActividades):
    def test_rechazar_guarda_motivo_y_historial(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "La foto no se ve")
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.RECHAZADA)
        self.assertEqual(evidencia.observacion, "La foto no se ve")
        registro = evidencia.validaciones.get()
        self.assertEqual(registro.resultado, "rechazada")
        self.assertEqual(registro.observacion, "La foto no se ve")

    def test_rechazar_exige_motivo(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        for motivo in ("", "   "):
            with self.subTest(motivo=repr(motivo)):
                with self.assertRaises(ValidationError):
                    evidencia.rechazar(self.delegado, motivo)
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertFalse(evidencia.validaciones.exists())


class QuienPuedeValidar(BaseActividades):
    def assertSinCambios(self, evidencia):
        from actividades.models import Evidencia

        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertFalse(evidencia.validaciones.exists())

    def test_deniega_a_quien_no_es_el_delegado_de_la_delegacion(self):
        evidencia = self.crear_evidencia()
        ajenos = (self.delegado_ajeno, self.funcionario, self.coordinador, self.administrador)
        for usuario in ajenos:
            with self.subTest(usuario=usuario.email):
                with self.assertRaises(PermissionDenied):
                    evidencia.aprobar(usuario)
                with self.assertRaises(PermissionDenied):
                    evidencia.rechazar(usuario, "motivo")
                self.assertSinCambios(evidencia)

    def test_otro_funcionario_tampoco_valida_a_su_companero(self):
        evidencia = self.crear_evidencia()
        companero = crear_usuario(
            "companero@example.com", Rol.FUNCIONARIO, self.delegacion, self.cargo)
        with self.assertRaises(PermissionDenied):
            evidencia.aprobar(companero)
        self.assertSinCambios(evidencia)

    def test_deniega_a_un_delegado_inactivo(self):
        evidencia = self.crear_evidencia()
        inactivo = Usuario.objects.get(pk=self.delegado.pk)
        inactivo.is_active = False
        inactivo.save()
        with self.assertRaises(PermissionDenied):
            evidencia.aprobar(inactivo)
        self.assertSinCambios(evidencia)

    def test_no_confia_en_un_rol_obsoleto_en_memoria(self):
        evidencia = self.crear_evidencia()
        obsoleto = Usuario.objects.get(pk=self.delegado.pk)  # aún dice Delegado
        Usuario.objects.filter(pk=obsoleto.pk).update(rol=Rol.COORDINADOR)
        with self.assertRaises(PermissionDenied):
            evidencia.aprobar(obsoleto)
        self.assertSinCambios(evidencia)

    def test_deniega_a_un_anonimo(self):
        from django.contrib.auth.models import AnonymousUser

        evidencia = self.crear_evidencia()
        with self.assertRaises(PermissionDenied):
            evidencia.aprobar(AnonymousUser())
        self.assertSinCambios(evidencia)


class NoSeResuelveDosVeces(BaseActividades):
    def test_una_evidencia_resuelta_no_se_vuelve_a_aprobar_ni_rechazar(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        with self.assertRaises(ValidationError):
            evidencia.aprobar(self.delegado)
        with self.assertRaises(ValidationError):
            evidencia.rechazar(self.delegado, "Cambio de opinión")
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.APROBADA)
        self.assertEqual(evidencia.validaciones.count(), 1)


class Corregir(BaseActividades):
    def test_el_dueno_reenvia_una_evidencia_rechazada(self):
        from actividades.models import Evidencia

        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        evidencia.corregir(self.funcionario, imagen_png("nueva.png"))
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertIn("nueva", evidencia.archivo.name)
        # El historial conserva el rechazo anterior.
        self.assertEqual(evidencia.validaciones.count(), 1)

    def test_solo_el_dueno_y_solo_si_fue_rechazada(self):
        evidencia = self.crear_evidencia()
        with self.assertRaises(ValidationError):  # pendiente: nada que corregir
            evidencia.corregir(self.funcionario, imagen_png("x.png"))
        evidencia.rechazar(self.delegado, "Foto borrosa")
        for usuario in (self.delegado, self.coordinador, self.administrador):
            with self.subTest(usuario=usuario.email):
                with self.assertRaises(PermissionDenied):
                    evidencia.corregir(usuario, imagen_png("x.png"))

    def test_no_se_corrige_una_aprobada(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        with self.assertRaises(ValidationError):
            evidencia.corregir(self.funcionario, imagen_png("x.png"))


class HistorialInmutable(BaseActividades):
    def test_un_registro_de_validacion_no_se_edita_ni_se_borra(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        registro = evidencia.validaciones.get()
        registro.observacion = "alterado"
        with self.assertRaises(ValidationError):
            registro.save()
        with self.assertRaises(ValidationError):
            registro.delete()
        registro.refresh_from_db()
        self.assertEqual(registro.observacion, "")
