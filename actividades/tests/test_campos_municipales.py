"""Campos municipales por los dos ingresos HTTP canónicos."""
from datetime import timedelta

from actividades.models import Solicitud
from .test_vistas import BaseVistas, url
from .base import HOY
from unittest.mock import patch


class CamposMunicipales(BaseVistas):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))

    def enviar(self, delegado=False, **campos):
        self.entrar(self.delegado if delegado else self.funcionario)
        datos = dict(item=self.item.pk, descripcion='Solicitud municipal', contacto='Contacto',
                     funcionario=self.funcionario.pk, tipo_declarado='ejecucion',
                     beneficiario_declarado='otro')
        datos.update(campos)
        if delegado:
            datos['fecha_limite'] = (HOY + timedelta(days=2)).isoformat()
            return self.client.post(url('solicitud_nueva'), datos)
        datos['fecha'] = (HOY + timedelta(days=2)).isoformat()
        return self.client.post(url('registrar'), datos)

    def test_textos_y_origen_roundtrip_ambos_ingresos(self):
        for delegado, origen in ((True, 'interna_municipal'), (False, 'externa_comunidad')):
            respuesta = self.enviar(delegado, territorio='Sector libre', area_persona='Equipo municipal', origen=origen)
            self.assertEqual(respuesta.status_code, 302)
            detalle = self.client.get(respuesta.url)
            self.assertContains(detalle, 'Sector libre')
            self.assertContains(detalle, 'Equipo municipal')
            self.assertContains(detalle, 'Interna municipal' if delegado else 'Externa de la comunidad')

    def test_opcionales_sin_inventar_valores(self):
        for delegado in (True, False):
            respuesta = self.enviar(delegado)
            self.assertEqual(respuesta.status_code, 302)
            self.assertContains(self.client.get(respuesta.url), 'Sin informar', count=3)

    def test_territorio_compartido_persiste_en_actividad_realizada(self):
        """T8, S9: el territorio acompaña a la actividad realizada; origen y área siguen sin existir."""
        from actividades.models import Actividad
        self.entrar(self.funcionario)
        respuesta = self.client.post(url('registrar'), dict(
            fecha=HOY.isoformat(), item=self.item.pk, descripcion='Actividad con territorio',
            territorio='Sector municipal', area_persona='Área futura', origen='inventado',
            tipo_declarado='ejecucion', beneficiario_declarado='otro'))
        self.assertEqual(respuesta.status_code, 302)
        actividad = Actividad.objects.get()
        self.assertEqual(actividad.territorio, 'Sector municipal')
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_actividad_realizada_conserva_contrato_sin_campos_futuros(self):
        from actividades.models import Actividad
        self.entrar(self.funcionario)
        respuesta = self.client.post(url('registrar'), dict(
            fecha=HOY.isoformat(), item=self.item.pk, descripcion='Actividad previa',
            territorio='Dato futuro', area_persona='Área futura', origen='inventado',
            tipo_declarado='ejecucion', beneficiario_declarado='otro'))
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(Actividad.objects.count(), 1)
        self.assertEqual(Solicitud.objects.count(), 0)

    def test_origen_invalido_no_escribe(self):
        from actividades.models import Actividad, Evidencia, Validacion
        from actividades.solicitudes import MovimientoSolicitud
        from actividades.cupos import CupoDiario
        modelos = (Solicitud, Actividad, Evidencia, Validacion, MovimientoSolicitud, CupoDiario)
        antes = [m.objects.count() for m in modelos]
        for delegado in (True, False):
            respuesta = self.enviar(delegado, origen='inventado')
            self.assertEqual(respuesta.status_code, 200)
            self.assertIn('origen', respuesta.context['form'].errors)
            self.assertEqual([m.objects.count() for m in modelos], antes)
