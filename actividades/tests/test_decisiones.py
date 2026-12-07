"""Regresiones de identidad, fecha y decisiones sobre instancias desactualizadas."""

from pathlib import Path

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from actividades.models import Evidencia
from cuentas.models import Usuario
from cuentas.validadores import Rol

from .base import BaseActividades, imagen_png


class DecisionesDeEvidencia(BaseActividades):
    def test_una_instancia_desactualizada_no_puede_resolver_de_nuevo(self):
        for primera in ("aprobar", "rechazar"):
            for segunda in ("aprobar", "rechazar"):
                with self.subTest(primera=primera, segunda=segunda):
                    evidencia = self.crear_evidencia()
                    desactualizada = Evidencia.objects.get(pk=evidencia.pk)
                    self.decidir(evidencia, primera)
                    evidencia.refresh_from_db()
                    anterior = self.instantanea(evidencia)
                    with self.assertRaisesMessage(
                        ValidationError, "Esta evidencia ya fue resuelta."
                    ):
                        self.decidir(desactualizada, segunda)
                    evidencia.refresh_from_db()
                    self.assertEqual(self.instantanea(evidencia), anterior)
                    registro = evidencia.validaciones.get()
                    self.assertEqual(registro.resultado, evidencia.estado)
                    self.assertEqual(registro.verificador_id, self.delegado.pk)

    def test_el_autor_no_valida_su_evidencia_al_cambiar_a_delegado(self):
        for accion in ("aprobar", "rechazar"):
            with self.subTest(accion=accion):
                # Crear como funcionario; cambiar su rol después de la carga.
                Usuario.objects.filter(pk=self.funcionario.pk).update(rol=Rol.FUNCIONARIO)
                evidencia = self.crear_evidencia()
                autor = Usuario.objects.get(pk=self.funcionario.pk)
                autor.rol = Rol.DELEGADO
                autor.save()
                anterior = self.instantanea(evidencia)
                with self.assertRaises(PermissionDenied):
                    self.decidir(evidencia, accion, autor)
                evidencia.refresh_from_db()
                self.assertEqual(self.instantanea(evidencia), anterior)
                self.assertFalse(evidencia.validaciones.exists())

    def test_el_rechazo_registra_la_fecha_de_decision(self):
        evidencia = self.crear_evidencia()
        inicio = timezone.now()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        fin = timezone.now()
        evidencia.refresh_from_db()
        self.assertIsNotNone(evidencia.validada_en)
        self.assertLessEqual(inicio, evidencia.validada_en)
        self.assertLessEqual(evidencia.validada_en, fin)
        self.assertEqual(evidencia.estado, Evidencia.Estado.RECHAZADA)
        self.assertEqual(evidencia.observacion, "Foto borrosa")
        self.assertEqual(evidencia.validador_id, self.delegado.pk)
        registro = evidencia.validaciones.get()
        self.assertEqual(registro.resultado, Evidencia.Estado.RECHAZADA)
        self.assertEqual(registro.observacion, "Foto borrosa")
        self.assertEqual(registro.verificador_id, self.delegado.pk)

    def test_correccion_desactualizada_no_reemplaza_pendiente_ni_aprobada(self):
        for aprobar in (False, True):
            with self.subTest(aprobar=aprobar):
                evidencia = self.crear_evidencia()
                evidencia.rechazar(self.delegado, "Foto borrosa")
                vieja = Evidencia.objects.get(pk=evidencia.pk)
                evidencia.corregir(self.funcionario, imagen_png("primera.png"))
                if aprobar:
                    evidencia.aprobar(self.delegado)
                anterior = self.estado_completo(evidencia)
                with self.assertRaisesMessage(
                    ValidationError, "Solo se puede corregir una evidencia rechazada."
                ):
                    vieja.corregir(self.funcionario, imagen_png("obsoleta.png"))
                self.assertEqual(self.estado_completo(evidencia), anterior)

    def test_correccion_preserva_validacion_y_propiedad(self):
        evidencia = self.crear_evidencia()
        evidencia.rechazar(self.delegado, "Foto borrosa")
        anterior = self.estado_completo(evidencia)
        with self.assertRaises(PermissionDenied):
            evidencia.corregir(self.delegado, imagen_png("ajena.png"))
        self.assertEqual(self.estado_completo(evidencia), anterior)
        with self.assertRaises(ValidationError):
            evidencia.corregir(self.funcionario, imagen_png("invalida.gif"))
        self.assertEqual(self.estado_completo(evidencia), anterior)
        evidencia.refresh_from_db()
        evidencia.corregir(self.funcionario, imagen_png("valida.png"))
        evidencia.refresh_from_db()
        self.assertEqual(evidencia.estado, Evidencia.Estado.PENDIENTE)
        self.assertEqual(evidencia.observacion, "")
        self.assertIsNone(evidencia.validador_id)
        self.assertIsNone(evidencia.validada_en)
        self.assertEqual(list(evidencia.validaciones.values()), anterior[1])
        self.assertTrue(evidencia.archivo.name.endswith("_valida.png"))
        with evidencia.archivo.open("rb") as archivo:
            self.assertEqual(archivo.read(), imagen_png().read())

    def estado_completo(self, evidencia):
        evidencia.refresh_from_db()
        archivos = {
            str(ruta.relative_to(settings.MEDIA_ROOT)): ruta.read_bytes()
            for ruta in Path(settings.MEDIA_ROOT).rglob("*") if ruta.is_file()
        }
        return (
            {campo.attname: getattr(evidencia, campo.attname)
             for campo in evidencia._meta.concrete_fields},
            list(evidencia.validaciones.values()), archivos,
        )

    def decidir(self, evidencia, accion, usuario=None):
        usuario = usuario or self.delegado
        if accion == "aprobar":
            evidencia.aprobar(usuario)
        else:
            evidencia.rechazar(usuario, "Foto borrosa")

    def instantanea(self, evidencia):
        return (
            evidencia.estado, evidencia.validador_id, evidencia.validada_en,
            evidencia.observacion, evidencia.archivo.name,
            list(evidencia.validaciones.values_list(
                "pk", "resultado", "observacion", "verificador_id", "registrada_en"
            )),
        )
