"""S7: las confirmaciones se registran solo al revisar el puntaje."""
from datetime import timedelta
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import resolve, reverse

from indicadores.models import MetaItem

from .base import BaseActividades, HOY, crear_asignacion, imagen_png


class ConfirmacionesDelPuntajeTests(BaseActividades):
    """Puntaje canónico con confirmación explícita y contacto completo."""

    def setUp(self):
        self.meta = MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=1, peso=100)
        self.asignacion = crear_asignacion(self.funcionario, self.item)

    def aprobada(self, **datos):
        actividad = self.crear_actividad(**datos)
        self.crear_evidencia(actividad).aprobar(self.delegado)
        return actividad

    def cuenta(self):
        from actividades.models import Actividad
        return Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).count()

    def revisar(self, actividad, **datos):
        valores = dict(revision=actividad.revision_puntaje, puntuar=True,
                       tipo='ejecucion', beneficiario='otro')
        valores.update(datos)
        actividad.revisar_puntaje(self.delegado, **valores)

    def test_revision_favorable_guarda_confirmaciones_y_puntua(self) -> None:
        """La revisión registra los criterios sin exigir declararlos en el ingreso."""
        actividad = self.aprobada(contacto='  Vecino  ')
        self.revisar(actividad)
        self.assertEqual(self.cuenta(), 1)
        self.assertEqual((actividad.tipo_confirmado, actividad.beneficiario_confirmado),
                         ('ejecucion', 'otro'))

    def test_llamada_antigua_no_puede_puntuar_sin_criterios(self) -> None:
        """Las declaraciones previas no sustituyen una confirmación explícita."""
        actividad = self.aprobada(tipo_declarado='ejecucion', beneficiario_declarado='otro')
        with self.assertRaises(ValidationError):
            actividad.revisar_puntaje(self.delegado, revision=1, puntuar=True)
        actividad.refresh_from_db()
        self.assertIsNone(actividad.puntuar)
        self.assertEqual(actividad.revision_puntaje, 1)

    def test_positivas_historicas_no_aportan_hasta_revisar(self) -> None:
        """Leer no reescribe filas; la revisión directa añade una decisión al historial."""
        for tipo, beneficiario in [('', ''), ('ejecucion', ''), ('', 'otro'),
                                   ('preparacion', 'otro'), ('ejecucion', 'delegado')]:
            with self.subTest(tipo=tipo, beneficiario=beneficiario):
                actividad = self.aprobada()
                fila = type(actividad).objects.filter(pk=actividad.pk)
                fila.update(puntuar=True, tipo_confirmado=tipo, beneficiario_confirmado=beneficiario)
                antes = fila.values().get()
                historial = list(actividad.cambios.values())
                self.assertFalse(type(actividad).puntuables(fila).exists())
                self.assertEqual(fila.values().get(), antes)
                self.assertEqual(actividad.evidencia.estado, 'aprobada')
                self.assertEqual(list(actividad.cambios.values()), historial)
        cliente = Client()
        cliente.force_login(self.delegado)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        self.assertContains(cliente.get(url), 'name="tipo"')
        datos = {'revision': 1, 'puntuar': 'si', 'tipo': 'ejecucion', 'beneficiario': 'otro'}
        self.assertEqual(cliente.post(url, datos).status_code, 302)
        self.assertEqual(self.cuenta(), 1)
        previos = actividad.cambios.filter(pk__in=[c['id'] for c in historial])
        self.assertEqual(list(previos.values()), historial)
        self.assertEqual(actividad.cambios.count(), len(historial) + 1)

    def test_sin_decision_favorable_no_cuenta(self):
        actividad = self.aprobada()
        self.assertEqual(self.cuenta(), 0)  # evidencia aprobada sola no basta
        self.revisar(actividad, puntuar=False)
        self.assertEqual(self.cuenta(), 0)  # decisión negativa no aporta
        self.assertEqual(actividad.puntuar, False)

    def test_sin_asignacion_propia_no_aporta_y_todo_queda_guardado(self):
        from actividades.models import Actividad
        actividad = self.aprobada()
        self.revisar(actividad)
        self.assertEqual(self.cuenta(), 1)  # control previo
        self.asignacion.delete()
        self.assertEqual(self.cuenta(), 0)
        actividad.refresh_from_db()
        self.assertEqual(actividad.puntuar, True)
        self.assertEqual(MetaItem.objects.count(), 1)  # la plantilla no habilita el puntaje

    def test_contacto_incompleto_sigue_excluyendo(self):
        actividad = self.aprobada(telefono='')
        with self.assertRaisesMessage(ValidationError, 'excluida del puntaje'):
            self.revisar(actividad)
        self.assertEqual(self.cuenta(), 0)

    def test_falta_nombre_o_telefono_excluye_independientemente(self):
        """S9: cada dato del contacto excluye por sí solo; sin cambio en la
        exención de la constancia de cierre de beneficios (fuera de alcance)."""
        for faltante in ({'contacto': ''}, {'contacto': '   '}, {'telefono': ''},
                         {'contacto': '', 'telefono': ''}, {'contacto': '\t\u00a0'}):
            with self.subTest(faltante=faltante):
                actividad = self.aprobada(**faltante)
                with self.assertRaisesMessage(ValidationError, 'excluida del puntaje'):
                    self.revisar(actividad)
                self.assertEqual(self.cuenta(), 0)
                type(actividad).objects.filter(pk=actividad.pk).update(
                    puntuar=True, tipo_confirmado='ejecucion', beneficiario_confirmado='otro')
                self.assertEqual(self.cuenta(), 0)

    def test_campos_historicos_declarados_no_se_tocan_al_revisar(self):
        actividad = self.aprobada(tipo_declarado='preparacion', beneficiario_declarado='delegado')
        self.revisar(actividad)
        actividad.refresh_from_db()
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado),
                         ('preparacion', 'delegado'))
        self.assertEqual(self.cuenta(), 1)


class CapturaYRevisionPublicasTests(BaseActividades):
    """La captura normal y la del Tubo ya no piden tipo ni beneficiario."""

    def setUp(self):
        self.meta = MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=1, peso=100)
        self.asignacion = crear_asignacion(self.funcionario, self.item)

    def cuenta(self):
        from actividades.models import Actividad
        return Actividad.aprobadas_de(self.funcionario, self.item, self.periodo).count()

    def test_registro_sin_declaracion_y_revision_con_confirmaciones(self) -> None:
        """El cliente que omite criterios no puede guardar una decisión favorable."""
        cliente = Client()
        cliente.force_login(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            respuesta = cliente.post(reverse('actividades:registrar'), {
                'fecha': HOY.isoformat(), 'item': self.item.pk, 'descripcion': 'Visita',
                'contacto': 'Vecino', 'telefono': '+56912345678', 'accion_guardado': 'guardar'})
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.cuenta(), 0)  # todavía sin decisión favorable
        from actividades.models import Actividad, Evidencia
        actividad = Actividad.objects.get(funcionario=self.funcionario)
        Evidencia.objects.create(actividad=actividad, archivo=imagen_png()).aprobar(self.delegado)
        cliente.force_login(self.delegado)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        respuesta = cliente.get(url)
        self.assertContains(respuesta, 'Decisión de puntaje')
        self.assertContains(respuesta, 'name="tipo"')
        self.assertContains(respuesta, 'name="beneficiario"')
        self.assertEqual(cliente.post(url, {'revision': 1, 'puntuar': 'si'}).status_code, 409)
        actividad.refresh_from_db()
        self.assertIsNone(actividad.puntuar)
        self.assertEqual(actividad.revision_puntaje, 1)
        self.assertEqual(cliente.post(url, {'revision': 1, 'puntuar': 'si',
            'tipo': 'ejecucion', 'beneficiario': 'otro'}).status_code, 302)
        self.assertEqual(self.cuenta(), 1)
        historial = cliente.get(reverse('actividades:historial_actividad', args=[resolve(url).kwargs['pk']]))
        self.assertContains(historial, 'Decidió puntaje')

    def test_entrega_de_actividad_asignada_sin_declaracion(self):
        cliente = Client()
        cliente.force_login(self.funcionario)
        actividad = self.crear_actividad(asignada_por=self.delegado)
        url = reverse('actividades:entregar', args=[actividad.pk])
        # La entrega ya no declara tipo ni beneficiario.
        self.assertEqual(cliente.post(url, {'foto': imagen_png()}).status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))

    def test_solicitud_del_tubo_convertida_sin_declaracion_puntua_tras_revision(self):
        cliente = Client()
        cliente.force_login(self.delegado)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            respuesta = cliente.post(reverse('actividades:solicitud_nueva'), {
                'funcionario': self.funcionario.pk, 'item': self.item.pk,
                'descripcion': 'Gestión asignada', 'contacto': 'Vecino',
                'telefono': '+56912345678', 'fecha_limite': (HOY + timedelta(days=1)).isoformat()})
        self.assertEqual(respuesta.status_code, 302)
        pk = resolve(respuesta.url).kwargs['pk']
        foto = reverse('actividades:solicitud_foto', args=[pk])
        cliente.force_login(self.funcionario)
        # El responsable envía la foto sin declarar criterios.
        self.assertEqual(cliente.post(foto, {'revision': 1, 'foto': imagen_png()}).status_code, 302)
        cliente.force_login(self.delegado)
        self.assertEqual(
            cliente.post(reverse('actividades:solicitud_revisar', args=[pk]),
                         {'revision': 2, 'accion': 'aprobar'}).status_code, 302)
        from actividades import gestion_solicitudes as gestion
        solicitud = gestion.visibles(self.delegado).get(pk=pk)
        actividad = solicitud.actividad
        self.assertEqual(self.cuenta(), 0)  # la conversión no puntúa sola
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        self.assertEqual(cliente.post(url, {'revision': 1, 'puntuar': 'si',
            'tipo': 'ejecucion', 'beneficiario': 'otro'}).status_code, 302)
        self.assertEqual(self.cuenta(), 1)
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))
