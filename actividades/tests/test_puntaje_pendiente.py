"""T4/S7: revisión de decisiones históricas desde las pantallas autorizadas."""
from django.urls import reverse

from actividades.models import Actividad, CorreccionActividad, Solicitud

from .base import BaseActividades, HOY, crear_asignacion


class PuntajePendienteTests(BaseActividades):
    def aprobada(self, **datos) -> Actividad:
        """Simula una decisión anterior sin ejecutar la revisión nueva."""
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad).aprobar(self.delegado)
        Actividad.objects.filter(pk=actividad.pk).update(**({'puntuar': True} | datos))
        actividad.refresh_from_db()
        return actividad

    def cola(self, actividad: Actividad) -> str:
        """Abre la cola filtrada con la actividad seleccionada."""
        return f"{reverse('actividades:cola_validacion')}?estado=puntaje&actividad={actividad.pk}"

    def test_historicas_incompletas_en_cola_conteo_y_formulario(self) -> None:
        """Las tres combinaciones incompletas se presentan sin modificar lo guardado."""
        actividades = [self.aprobada(tipo_confirmado=tipo, beneficiario_confirmado=beneficiario)
                       for tipo, beneficiario in [('', ''), ('ejecucion', ''), ('', 'otro')]]
        self.client.force_login(self.delegado)
        for actividad in actividades:
            with self.subTest(actividad=actividad.pk):
                antes = Actividad.objects.filter(pk=actividad.pk).values().get()
                historial = list(actividad.cambios.values())
                respuesta = self.client.get(self.cola(actividad))
                self.assertEqual(respuesta.context['pagina'].paginator.count, 3)
                self.assertContains(respuesta, 'Revisión de puntaje pendiente')
                self.assertContains(respuesta, 'name="tipo"')
                self.assertEqual(Actividad.objects.filter(pk=actividad.pk).values().get(), antes)
                self.assertEqual(list(actividad.cambios.values()), historial)
        mesa = self.client.get(reverse('cuentas:inicio')).context['mesa']
        self.assertEqual(mesa['cantidad'], 3)
        self.assertEqual({fila['id'] for fila in mesa['revisiones']}, {a.pk for a in actividades})

    def test_exclusiones_y_decisiones_completas_no_se_reabren(self) -> None:
        """Una exclusión conocida o un no guardado no parecen confirmaciones faltantes."""
        crear_asignacion(self.funcionario, self.item)
        casos = [({'tipo_confirmado': 'preparacion'}, 'No suma a las metas'),
                 ({'beneficiario_confirmado': 'delegado'}, 'No suma a las metas'),
                 ({'contacto': '\t\u00a0'}, 'No suma a las metas'),
                 ({'telefono': ''}, 'No suma a las metas'),
                 ({'puntuar': False}, 'No suma a las metas'),
                 ({'tipo_confirmado': 'ejecucion', 'beneficiario_confirmado': 'otro'}, 'Ya suma a las metas')]
        for datos, mensaje in casos:
            with self.subTest(datos=datos):
                actividad = self.aprobada(**datos)
                self.client.force_login(self.delegado)
                respuesta = self.client.get(self.cola(actividad))
                self.assertEqual(respuesta.context['pagina'].paginator.count, 0)
                self.assertNotContains(respuesta, 'name="tipo"')
                self.assertNotContains(respuesta, 'Revisión de puntaje pendiente')
                self.assertContains(self.client.get(self.detalle(actividad)), mensaje)
        self.assertEqual(self.client.get(reverse('cuentas:inicio')).context['mesa']['cantidad'], 0)

    def detalle(self, actividad: Actividad) -> str:
        """Vincula una actividad con un compromiso realizado para consultar su avance."""
        solicitud = Solicitud.objects.create(
            creador=self.funcionario, funcionario=self.funcionario, item=self.item,
            actividad=actividad, descripcion='Compromiso de prueba', fecha_limite=HOY,
            estado='realizado')
        return reverse('actividades:solicitud_detalle', args=[solicitud.pk])

    def test_detalle_del_compromiso_y_alcance(self) -> None:
        """El dueño ve la revisión pendiente, pero no un aporte ni un formulario delegado."""
        actividad = self.aprobada()
        detalle = self.detalle(actividad)
        self.client.force_login(self.funcionario)
        respuesta = self.client.get(detalle)
        self.assertContains(respuesta, 'Revisión de puntaje pendiente')
        self.assertNotContains(respuesta, 'Ya suma a las metas')
        self.assertNotContains(respuesta, 'name="tipo"')
        self.assertEqual(self.client.get(self.cola(actividad)).status_code, 403)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(detalle).status_code, 404)
        self.assertEqual(self.client.get(self.cola(actividad)).status_code, 404)
        self.assertEqual(self.client.get(reverse('cuentas:inicio')).context['mesa']['cantidad'], 0)

    def test_periodo_y_correcciones_preceden_al_puntaje(self) -> None:
        """Sin período abierto o con corrección pendiente no hay decisión disponible."""
        actividad = self.aprobada()
        self.client.force_login(self.delegado)
        for estado in ('solicitada', 'enviada'):
            CorreccionActividad.objects.create(actividad=self.aprobada(), actor=self.delegado,
                                               estado=estado, motivo='Revisar evidencia')
        self.assertEqual(self.client.get(self.cola(actividad)).context['pagina'].paginator.count, 1)
        self.assertEqual(self.client.get(reverse('cuentas:inicio')).context['mesa']['cantidad'], 1)
        self.periodo.abierto = False
        self.periodo.save(update_fields=['abierto'])
        respuesta = self.client.get(self.cola(actividad))
        self.assertEqual(respuesta.context['pagina'].paginator.count, 0)
        self.assertContains(respuesta, 'Período cerrado: solo consulta e historial.')
        self.assertNotContains(respuesta, 'name="tipo"')
        self.assertEqual(self.client.get(reverse('cuentas:inicio')).context['mesa']['cantidad'], 0)
