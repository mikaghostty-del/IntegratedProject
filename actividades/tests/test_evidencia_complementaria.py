"""Evidencia complementaria privada de la constancia de un cierre (T5, S4).

La constancia que crea el cierre de beneficios (S4) ya se revisa con el flujo
normal de actividades. Este adjunto es **extra y opcional**: no reemplaza la
``Evidencia`` principal, no la aprueba, no la modifica y no habilita el puntaje
por sí solo. Solo existe cuando la actividad es la constancia de un cierre
auténtico —una ``AsignacionCierre`` cerrada que coincide en dueño, ítem y
delegación— y el interruptor ``BENEFICIOS_FLUJO_DELEGACION`` está activo. Las
actividades comunes no tienen esta pantalla y conservan su contrato intacto.

Estas pruebas viven en ``actividades`` porque lo que fijan es el contrato del
dominio compartido: la evidencia principal sigue siendo la única puerta de la
aprobación y del puntaje. El escenario del cierre se reutiliza de
``beneficios.cierres`` sin tocar sus servicios.
"""

from datetime import date
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.storage import default_storage
from django.db import IntegrityError
from django.test import override_settings
from django.urls import reverse

from actividades.historial import CambioActividad
from actividades.models import Actividad, Evidencia, EvidenciaComplementaria
from beneficios import cierres
from beneficios.models import (
    AsignacionCierre, Festividad, Inscripcion, RangoEdad, TramoRSH)
from cuentas.validadores import Rol
from organizacion.models import OrganizacionComunitaria, Persona

from .base import HOY, BaseActividades, crear_asignacion, crear_usuario, imagen_png

#: RUT válidos y distintos para las inscripciones de una misma prueba.
RUTS = ('12345678-5', '11111111-1')

#: Mensajes exactos del contrato de la evidencia complementaria.
SIN_CONSTANCIA = 'Solo la constancia de un cierre de beneficios admite evidencia complementaria.'
SIN_DUENO = 'Solo el dueño Funcionario de la constancia puede adjuntar evidencia complementaria.'
FORMATO = 'Formato no permitido. Use JPG, PNG o WEBP.'
TITULO = 'Evidencia complementaria'


class BaseComplementaria(BaseActividades):
    """Escenario de actividades más una festividad con una asignación cerrada."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.festividad = Festividad.objects.create(
            nombre='Navidad', anio=2026, fecha_evento=date(2026, 12, 24),
            apertura_inscripcion=date(2026, 10, 1),
            cierre_inscripcion=date(2026, 12, 15))
        cls.rango = RangoEdad.objects.create(nombre='6-8', valor=6)
        cls.tramo = TramoRSH.objects.create(nombre='40%', valor=40)
        cls.agrupacion = OrganizacionComunitaria.objects.create(
            nombre='JJ.VV. Demo', delegacion=cls.delegacion)
        cls.companero = crear_usuario(
            'companero.extra@example.com', Rol.FUNCIONARIO, cls.delegacion,
            cls.cargo)
        cls.funcionario_b = crear_usuario(
            'funcionario.extra.b@example.com', Rol.FUNCIONARIO,
            cls.otra_delegacion, cls.cargo)

    def setUp(self):
        super().setUp()
        # La fecha del cierre es la del servidor: se fija para no depender del día.
        self.enterContext(
            patch('django.utils.timezone.localdate', return_value=HOY))

    def crear_cierre(self):
        asignacion = AsignacionCierre.objects.create(
            festividad=self.festividad, delegacion=self.delegacion,
            cargo=self.cargo, funcionario=self.funcionario, item=self.item,
            creada_por=self.delegado)
        for indice, rut in enumerate(RUTS):
            Inscripcion.objects.create(
                festividad=self.festividad, delegacion=self.delegacion,
                persona=Persona.objects.create(rut=rut, nombre=f'Menor {indice}'),
                rango_edad=self.rango, genero=Inscripcion.Genero.MASCULINO,
                folio_rsh=f'RSH-{indice}0000', tramo_rsh=self.tramo,
                agrupacion=self.agrupacion, telefono='912345678',
                correo=f'quien.registra{indice}@example.com',
                creado_por=self.funcionario, asignacion_cierre=asignacion)
        return cierres.cerrar(asignacion, actor=self.delegado)

    def archivos(self):
        """Archivos escritos bajo el MEDIA_ROOT temporal de la prueba."""
        raiz = Path(settings.MEDIA_ROOT)
        return sorted(
            str(ruta.relative_to(raiz)).replace('\\', '/')
            for ruta in raiz.rglob('*') if ruta.is_file())

    def url_pagina(self, actividad):
        return reverse('actividades:evidencia_complementaria', args=[actividad.pk])

    def url_archivo(self, extra):
        return reverse(
            'actividades:archivo_evidencia_complementaria', args=[extra.pk])

    def adjuntar(self, actividad, archivo=None, descripcion='Foto de la entrega'):
        return self.client.post(
            self.url_pagina(actividad),
            {'archivo': archivo or imagen_png('entrega.png'),
             'descripcion': descripcion})


class BaseCierre(BaseComplementaria):
    """Una constancia de cierre auténtica, por prueba."""

    def setUp(self):
        super().setUp()
        self.actividad = self.crear_cierre()


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class DuenoAdjunta(BaseCierre):
    """El dueño Funcionario sube su adjunto privado y nada más cambia."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.funcionario)

    def test_el_dueno_adjunta_un_archivo_privado(self):
        antes_archivos = self.archivos()
        respuesta = self.adjuntar(self.actividad)

        self.assertEqual(respuesta.status_code, 302)
        extra = EvidenciaComplementaria.objects.get()
        self.assertEqual(extra.actividad, self.actividad)
        self.assertEqual(extra.subida_por, self.funcionario)
        self.assertEqual(extra.descripcion, 'Foto de la entrega')
        self.assertTrue(extra.archivo.name.startswith(
            f'evidencias/complementarias/{self.actividad.pk}_'))
        self.assertTrue(default_storage.exists(extra.archivo.name))
        self.assertEqual(len(self.archivos()), len(antes_archivos) + 1)

    def test_la_evidencia_principal_no_se_reemplaza_ni_cambia(self):
        evidencia = Evidencia.objects.get(actividad=self.actividad)
        historial_antes = CambioActividad.objects.filter(
            actividad=self.actividad).count()

        self.adjuntar(self.actividad)

        self.assertEqual(
            Evidencia.objects.filter(actividad=self.actividad).count(), 1)
        guardada = Evidencia.objects.get(pk=evidencia.pk)
        self.assertEqual(guardada.estado, Evidencia.Estado.PENDIENTE)
        self.assertIsNone(guardada.validador)
        self.assertEqual(guardada.archivo.name, evidencia.archivo.name)
        self.actividad.refresh_from_db()
        self.assertIsNone(self.actividad.puntuar)
        self.assertEqual(
            CambioActividad.objects.filter(
                actividad=self.actividad).count(), historial_antes)
        self.assertFalse(Actividad.puntuables(
            Actividad.objects.filter(pk=self.actividad.pk)).exists())

    def test_la_pagina_muestra_lo_adjuntado(self):
        self.adjuntar(self.actividad, descripcion='Comprobante de la entrega')

        respuesta = self.client.get(self.url_pagina(self.actividad))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, TITULO)
        self.assertContains(respuesta, 'Comprobante de la entrega')

    def test_un_archivo_invalido_no_deja_nada(self):
        antes = self.archivos()

        respuesta = self.adjuntar(
            self.actividad, archivo=imagen_png('entrega.gif'))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, FORMATO)
        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_un_fallo_de_la_base_no_deja_el_archivo(self):
        antes = self.archivos()

        with patch.object(
                EvidenciaComplementaria, 'save',
                side_effect=IntegrityError('fallo simulado del cierre')):
            with self.assertRaises(IntegrityError):
                EvidenciaComplementaria.registrar(
                    self.funcionario, self.actividad, imagen_png('entrega.png'),
                    'Comprobante')

        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class ActividadComunNoAdmite(BaseCierre):
    """El adjunto no existe fuera de una constancia de cierre auténtica."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.funcionario)
        self.comun = self.crear_actividad()

    def test_la_actividad_comun_no_tiene_la_pantalla(self):
        antes = self.archivos()

        self.assertEqual(
            self.client.get(self.url_pagina(self.comun)).status_code, 404)
        self.assertEqual(self.adjuntar(self.comun).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_el_modelo_rechaza_una_actividad_comun(self):
        with self.assertRaises(ValidationError) as error:
            EvidenciaComplementaria.registrar(
                self.funcionario, self.comun, imagen_png('entrega.png'))

        self.assertIn(SIN_CONSTANCIA, error.exception.messages)
        self.assertFalse(EvidenciaComplementaria.objects.exists())

    def test_una_actividad_de_origen_beneficio_sin_cierre_no_alcanza(self):
        historica = Actividad.objects.create(
            funcionario=self.funcionario, item=self.item, fecha=HOY,
            descripcion='Constancia histórica sin asignación cerrada',
            origen=Actividad.Origen.BENEFICIO)

        with self.assertRaises(ValidationError):
            EvidenciaComplementaria.registrar(
                self.funcionario, historica, imagen_png('entrega.png'))
        self.assertEqual(
            self.client.get(self.url_pagina(historica)).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())


class SinInterruptor(BaseCierre):
    """Sin ``BENEFICIOS_FLUJO_DELEGACION`` la ruta y la descarga no existen."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.funcionario)

    def test_la_pantalla_no_existe(self):
        antes = self.archivos()

        self.assertEqual(
            self.client.get(self.url_pagina(self.actividad)).status_code, 404)
        self.assertEqual(self.adjuntar(self.actividad).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_la_descarga_no_existe(self):
        extra = EvidenciaComplementaria.registrar(
            self.funcionario, self.actividad, imagen_png('entrega.png'),
            'Comprobante')

        self.assertEqual(
            self.client.get(self.url_archivo(extra)).status_code, 404)

    def test_la_revision_no_muestra_la_seccion(self):
        self.actividad.evidencia.aprobar(self.delegado)
        self.client.force_login(self.delegado)

        respuesta = self.client.get(
            reverse('actividades:revisar_puntaje', args=[self.actividad.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, TITULO)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class SinAutorizacion(BaseCierre):
    """Nadie fuera del dueño escribe; el Delegado de la delegación solo ve."""

    def test_otro_funcionario_no_escribe(self):
        self.client.force_login(self.companero)
        antes = self.archivos()

        self.assertEqual(
            self.client.get(self.url_pagina(self.actividad)).status_code, 404)
        self.assertEqual(self.adjuntar(self.actividad).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_el_delegado_de_otra_delegacion_no_entra(self):
        self.client.force_login(self.delegado_ajeno)
        antes = self.archivos()

        self.assertEqual(
            self.client.get(self.url_pagina(self.actividad)).status_code, 404)
        self.assertEqual(self.adjuntar(self.actividad).status_code, 404)
        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_el_delegado_de_la_delegacion_ve_pero_no_escribe(self):
        EvidenciaComplementaria.registrar(
            self.funcionario, self.actividad, imagen_png('entrega.png'),
            'Comprobante del cierre')
        antes = self.archivos()
        self.client.force_login(self.delegado)

        pagina = self.client.get(self.url_pagina(self.actividad))
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, 'Comprobante del cierre')

        intento = self.adjuntar(self.actividad, descripcion='Intento del Delegado')
        self.assertEqual(intento.status_code, 403)
        self.assertEqual(EvidenciaComplementaria.objects.count(), 1)
        self.assertEqual(self.archivos(), antes)

    def test_el_modelo_exige_el_dueno_activo(self):
        antes = self.archivos()

        for usuario in (self.companero, self.delegado):
            with self.subTest(usuario=usuario.pk):
                with self.assertRaises(PermissionDenied) as error:
                    EvidenciaComplementaria.registrar(
                        usuario, self.actividad, imagen_png('entrega.png'))
                self.assertIn(SIN_DUENO, error.exception.args)

        self.assertFalse(EvidenciaComplementaria.objects.exists())
        self.assertEqual(self.archivos(), antes)

    def test_los_roles_fuera_del_flujo_no_entran(self):
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.client.force_login(usuario)
                self.assertEqual(
                    self.client.get(
                        self.url_pagina(self.actividad)).status_code, 403)

    def test_anonimo_va_al_login(self):
        respuesta = self.client.get(self.url_pagina(self.actividad))

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn('/login/', respuesta['Location'])


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class DescargaPrivada(BaseCierre):
    """El adjunto se descarga para el dueño y para el Delegado de la delegación."""

    def setUp(self):
        super().setUp()
        self.extra = EvidenciaComplementaria.registrar(
            self.funcionario, self.actividad, imagen_png('entrega.png'),
            'Comprobante del cierre')

    def contenido(self, respuesta):
        return b''.join(respuesta.streaming_content)

    def test_el_dueno_lo_descarga(self):
        self.client.force_login(self.funcionario)

        respuesta = self.client.get(self.url_archivo(self.extra))

        self.assertEqual(respuesta.status_code, 200)
        with default_storage.open(self.extra.archivo.name, 'rb') as archivo:
            self.assertEqual(self.contenido(respuesta), archivo.read())

    def test_el_delegado_de_la_delegacion_lo_descarga(self):
        self.client.force_login(self.delegado)

        self.assertEqual(
            self.client.get(self.url_archivo(self.extra)).status_code, 200)

    def test_nadie_mas_lo_descarga(self):
        for usuario in (self.companero, self.funcionario_b, self.delegado_ajeno):
            with self.subTest(usuario=usuario.pk):
                self.client.force_login(usuario)
                self.assertEqual(
                    self.client.get(self.url_archivo(self.extra)).status_code,
                    404)


@override_settings(BENEFICIOS_FLUJO_DELEGACION=True)
class RevisionDelCierre(BaseCierre):
    """La revisión lo consulta; la evidencia principal sigue siendo la puerta."""

    def setUp(self):
        super().setUp()
        EvidenciaComplementaria.registrar(
            self.funcionario, self.actividad, imagen_png('entrega.png'),
            'Comprobante del cierre')
        self.client.force_login(self.delegado)

    def test_sin_evidencia_principal_aprobada_no_hay_revision(self):
        respuesta = self.client.get(
            reverse('actividades:revisar_puntaje', args=[self.actividad.pk]))

        self.assertEqual(respuesta.status_code, 404)
        self.assertEqual(EvidenciaComplementaria.objects.count(), 1)
        self.assertIsNone(self.actividad.puntuar)

    def test_la_revision_ve_y_descarga_el_adjunto(self):
        self.actividad.evidencia.aprobar(self.delegado)

        respuesta = self.client.get(
            reverse('actividades:revisar_puntaje', args=[self.actividad.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, TITULO)
        self.assertContains(respuesta, 'Comprobante del cierre')
        self.assertContains(
            respuesta, self.url_archivo(EvidenciaComplementaria.objects.get()))

    def test_la_decision_de_puntaje_no_cambia(self):
        crear_asignacion(self.funcionario, self.item)
        self.actividad.evidencia.aprobar(self.delegado)
        self.actividad.refresh_from_db()

        respuesta = self.client.post(
            reverse('actividades:revisar_puntaje', args=[self.actividad.pk]),
            {'revision': self.actividad.revision_puntaje, 'tipo': 'ejecucion',
             'beneficiario': 'otro', 'puntuar': 'si'})

        self.assertEqual(respuesta.status_code, 302)
        self.actividad.refresh_from_db()
        self.assertTrue(self.actividad.puntuar)
        self.assertTrue(Actividad.puntuables(
            Actividad.objects.filter(pk=self.actividad.pk)).exists())

    def test_una_actividad_comun_no_muestra_la_seccion(self):
        comun = self.crear_actividad()
        self.crear_evidencia(comun).aprobar(self.delegado)

        respuesta = self.client.get(
            reverse('actividades:revisar_puntaje', args=[comun.pk]))

        self.assertEqual(respuesta.status_code, 200)
        self.assertNotContains(respuesta, TITULO)
