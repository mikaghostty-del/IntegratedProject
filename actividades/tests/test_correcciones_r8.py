"""Regresiones públicas de solicitudes de corrección delegadas R8."""
from datetime import date, timedelta
from pathlib import Path
import re
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError
from django.urls import reverse
from .base import BaseActividades, crear_asignacion, crear_usuario, imagen_png
from cuentas.validadores import Rol


class CorreccionesR8Tests(BaseActividades):
    def setUp(self):
        self.actividad = self.crear_actividad(fecha=date(2026, 10, 1))
        self.evidencia = self.crear_evidencia(self.actividad)
        self.evidencia.aprobar(self.delegado)
        self.url = f'/actividades/{self.actividad.pk}/solicitar-correccion/'
        self.historial = reverse('actividades:historial_actividad', args=[self.actividad.pk])
        self.puntaje = reverse('actividades:revisar_puntaje', args=[self.actividad.pk])
        self.decision = {'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro', 'puntuar': 'si'}
        self.client.force_login(self.delegado)

    def solicitar(self, **cambios):
        return self.client.post(self.url, dict({'motivo': 'Corregir datos y foto', 'revision': 1}, **cambios))

    def test_solicitud_suspende_puntaje_y_exige_nueva_revision(self):
        crear_asignacion(self.funcionario, self.item)
        self.assertEqual(self.client.post(self.puntaje, self.decision).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 1)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 11, 15)):
            self.assertEqual(self.solicitar(revision=2).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 0)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=2)).status_code, 409)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=3)).status_code, 409)
        self.assertContains(self.client.get(self.historial), 'Corregir datos y foto', count=1)
        self.actividad.refresh_from_db()
        self.evidencia.refresh_from_db()
        self.assertEqual((self.actividad.puntuar, self.actividad.tipo_confirmado, self.actividad.beneficiario_confirmado), (None, '', ''))
        self.assertEqual(self.evidencia.estado, 'aprobada')
        self.client.force_login(self.funcionario)
        self.assertContains(self.client.get(reverse('actividades:mis_actividades')), 'Corrección solicitada')

    def ids_historial(self):
        return [r.pk for r in self.client.get(self.historial).context['registros']]

    def test_invalidos_sin_cambios(self):
        before = self.ids_historial()
        for cambios, codigo in [({'motivo': '  '}, 400), ({'revision': 99}, 409), ({'revision': 'x'}, 400)]:
            with self.subTest(cambios=cambios):
                self.assertEqual(self.solicitar(**cambios).status_code, codigo)
                self.assertEqual(self.ids_historial(), before)
        self.periodo.abierto = False
        self.periodo.save()
        self.assertEqual(self.solicitar().status_code, 409)
        self.assertEqual(self.ids_historial(), before)
        self.periodo.abierto = True
        self.periodo.save()
        self.evidencia.estado = 'pendiente'
        self.evidencia.save(update_fields=['estado'])
        self.assertEqual(self.solicitar().status_code, 409)
        self.assertEqual(self.ids_historial(), before)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.revision_puntaje, 1)

    def test_duplicada_y_acceso_ajeno(self):
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.solicitar().status_code, 404)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.solicitar().status_code, 403)
        self.client.force_login(self.delegado)
        self.assertEqual(self.solicitar().status_code, 302)
        antes = self.ids_historial()
        self.assertEqual(self.solicitar(revision=2).status_code, 409)
        self.assertEqual(self.ids_historial(), antes)
        self.delegado.is_active = False
        self.delegado.save()
        respuesta = self.solicitar(revision=2)
        self.assertEqual(respuesta.status_code, 403)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.ids_historial(), antes)

    def test_filtro_defiende_puntaje_aun_con_decision_positiva_residual(self):
        crear_asignacion(self.funcionario, self.item)
        self.assertEqual(self.solicitar().status_code, 302)
        # Estado legado simulado: el filtro no debe confiar solo en puntuar.
        self.actividad.__class__.objects.filter(pk=self.actividad.pk).update(
            puntuar=True, tipo_confirmado='ejecucion', beneficiario_confirmado='otro')
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 0)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=2)).status_code, 409)

    def test_solicitud_no_escribe_archivos_ni_crea_actividad(self):
        from actividades.models import Actividad
        anteriores = Actividad.objects.count()
        with patch('django.core.files.storage.filesystem.FileSystemStorage._save') as guardar, \
             patch('django.core.files.storage.filesystem.FileSystemStorage.delete') as borrar:
            self.assertEqual(self.solicitar().status_code, 302)
            guardar.assert_not_called()
            borrar.assert_not_called()
        self.assertEqual(Actividad.objects.count(), anteriores)
        self.actividad.refresh_from_db()
        self.assertEqual(self.actividad.codigo, self.actividad.__class__.objects.get(pk=self.actividad.pk).codigo)

    def datos_envio(self, revision=2, **cambios):
        return dict({'revision': revision, 'descripcion': 'Atención corregida', 'accion': 'Visita',
                     'contacto': 'Vecino', 'telefono': '+56912345678',
                     'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro'}, **cambios)

    def url_envio(self):
        return f'/actividades/{self.actividad.pk}/correccion/'

    def url_revision(self):
        return reverse('actividades:validar', args=[self.evidencia.pk])

    def test_ciclo_completo_y_revision_independiente(self):
        crear_asignacion(self.funcionario, self.item)
        self.assertEqual(self.client.post(self.puntaje, self.decision).status_code, 302)
        self.assertEqual(self.solicitar(revision=2).status_code, 302)
        self.client.force_login(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=date(2026, 11, 15)):
            self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(3, foto=imagen_png('nueva.png'))).status_code, 302)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(3)).status_code, 409)
        self.client.force_login(self.delegado)
        historial_antes = self.ids_historial()
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar'}).status_code, 409)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 3}).status_code, 409)
        self.assertEqual(self.ids_historial(), historial_antes)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 4}).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 0)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=2)).status_code, 409)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=5)).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 1)
        self.assertContains(self.client.get(self.historial), 'Atención corregida')

    def test_entrada_inmutable_periodo_y_acceso(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        for campo in ('fecha', 'item', 'funcionario', 'codigo'):
            self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(**{campo: '1'})).status_code, 400)
        self.periodo.abierto = False
        self.periodo.save()
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio()).status_code, 409)
        self.periodo.abierto = True
        self.periodo.save()
        otro = crear_usuario('otro@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.client.force_login(otro)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio()).status_code, 404)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio()).status_code, 302)
        self.periodo.abierto = False
        self.periodo.save()
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 3}).status_code, 409)
        self.periodo.abierto = True
        self.periodo.save()
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 3}).status_code, 302)
        self.periodo.abierto = False
        self.periodo.save()
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=4)).status_code, 409)

    def test_rechazo_y_fotos_intermedias_protegidas(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(foto=imagen_png('primera.png'))).status_code, 302)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'rechazar', 'revision': 3, 'observacion': 'Cambiar foto'}).status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(reverse('actividades:corregir', args=[self.evidencia.pk]), {'foto': imagen_png()} ).status_code, 409)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(4, foto=imagen_png('segunda.png'))).status_code, 302)
        historia = self.client.get(self.historial)
        self.assertNotContains(historia, 'evidencias/')
        self.assertContains(historia, 'Foto de versión')
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 3}).status_code, 409)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 5}).status_code, 302)

    def test_sin_foto_nueva_y_puntaje_negativo(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(contacto='')).status_code, 302)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'aprobar', 'revision': 3}).status_code, 302)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=4)).status_code, 409)
        self.assertEqual(self.client.post(self.puntaje, dict(self.decision, revision=4, puntuar='no')).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 0)

    def test_exclusiones_de_puntaje_persisten_tras_corregir(self):
        crear_asignacion(self.funcionario, self.item)
        for cambios, decision in [({'contacto': ''}, {}), ({'telefono': ''}, {}),
                                  ({}, {'tipo': 'preparacion'}), ({}, {'beneficiario': 'delegado'})]:
            with self.subTest(cambios=cambios, decision=decision):
                actividad = self.crear_actividad()
                evidencia = self.crear_evidencia(actividad)
                evidencia.aprobar(self.delegado)
                self.client.force_login(self.delegado)
                solicitud = f'/actividades/{actividad.pk}/solicitar-correccion/'
                envio = f'/actividades/{actividad.pk}/correccion/'
                revision = reverse('actividades:validar', args=[evidencia.pk])
                puntaje = reverse('actividades:revisar_puntaje', args=[actividad.pk])
                self.assertEqual(self.client.post(solicitud, {'motivo': 'Corregir', 'revision': 1}).status_code, 302)
                self.client.force_login(self.funcionario)
                self.assertEqual(self.client.post(envio, self.datos_envio(**cambios)).status_code, 302)
                self.client.force_login(self.delegado)
                self.assertEqual(self.client.post(revision, {'accion': 'aprobar', 'revision': 3}).status_code, 302)
                self.assertEqual(self.client.post(puntaje, dict(self.decision, revision=4, **decision)).status_code, 409)
                self.assertEqual(self.client.post(puntaje, dict(self.decision, revision=4, puntuar='no', **decision)).status_code, 302)
        self.assertEqual(self.actividad.__class__.aprobadas_de(self.funcionario, self.item, self.periodo).count(), 0)

    def test_foto_invalida_y_revision_vieja_no_escriben(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        historial_antes = self.ids_historial()
        archivos = sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in Path(settings.MEDIA_ROOT).rglob('*') if p.is_file())
        invalida = SimpleUploadedFile('mala.png', b'no imagen', content_type='image/png')
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(foto=invalida)).status_code, 400)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(1, foto=imagen_png('vieja.png'))).status_code, 409)
        self.assertEqual(self.ids_historial(), historial_antes)
        self.assertEqual(sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in Path(settings.MEDIA_ROOT).rglob('*') if p.is_file()), archivos)

    def test_correccion_no_reembolsa_ni_consumen_cupo(self):
        from actividades.cupos import admitir, LIMITE
        for _ in range(6):
            with admitir(self.funcionario.pk):
                pass
        with self.assertRaisesMessage(ValidationError, LIMITE):
            with admitir(self.funcionario.pk):
                pass
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio()).status_code, 302)
        with self.assertRaisesMessage(ValidationError, LIMITE):
            with admitir(self.funcionario.pk):
                pass

    def test_error_posterior_al_archivo_limpia_solo_la_nueva_foto(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        antes = sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in Path(settings.MEDIA_ROOT).rglob('*') if p.is_file())
        historial = self.ids_historial()
        with patch('actividades.senales.registrar', side_effect=OperationalError('disk I/O error')):
            with self.assertRaisesMessage(OperationalError, 'disk I/O error'):
                self.client.post(self.url_envio(), self.datos_envio(foto=imagen_png('nueva.png')))
        self.assertEqual(self.ids_historial(), historial)
        self.assertEqual(sorted(str(p.relative_to(settings.MEDIA_ROOT)) for p in Path(settings.MEDIA_ROOT).rglob('*') if p.is_file()), antes)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio()).status_code, 302)

    def test_versiones_preservan_acceso_por_rol(self):
        self.assertEqual(self.solicitar().status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(foto=imagen_png('primera.png'))).status_code, 302)
        self.client.force_login(self.delegado)
        self.assertEqual(self.client.post(self.url_revision(), {'accion': 'rechazar', 'revision': 3, 'observacion': 'Otra'}).status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(self.url_envio(), self.datos_envio(4, foto=imagen_png('segunda.png'))).status_code, 302)
        html = self.client.get(self.historial).content.decode()
        urls = re.findall(r'href="([^"]*/correccion/version/\d+/foto/)"', html)
        self.assertEqual(len(urls), 2)
        originales = [b''.join(self.client.get(url).streaming_content) for url in urls]
        self.client.force_login(self.delegado)
        for url, esperado in zip(urls, originales):
            self.assertEqual(b''.join(self.client.get(url).streaming_content), esperado)
        self.client.force_login(self.delegado_ajeno)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404)
        otro = crear_usuario('ajeno-version@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.client.force_login(otro)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 404)

    def test_conversion_futura_conserva_archivo_compartido(self):
        from actividades import gestion_solicitudes as gestion
        from actividades.models import Solicitud
        from .base import HOY
        with patch('django.utils.timezone.localdate', return_value=HOY):
            solicitud = gestion.registrar(self.funcionario, Solicitud(funcionario=self.funcionario,
                item=self.item, descripcion='Futura', contacto='Vecino', telefono='+56912345678',
                fecha_limite=HOY + timedelta(days=1), tipo_declarado='ejecucion', beneficiario_declarado='otro'))
            solicitud = gestion.enviar_foto(self.funcionario, solicitud.pk, solicitud.revision, imagen_png('futura.png'))
            solicitud = gestion.revisar(self.delegado, solicitud.pk, solicitud.revision, 'aprobar')
        original = solicitud.foto.name
        actividad = solicitud.actividad
        self.assertEqual(self.client.post(f'/actividades/{actividad.pk}/solicitar-correccion/', {'motivo': 'Cambiar', 'revision': 1}).status_code, 302)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(f'/actividades/{actividad.pk}/correccion/', self.datos_envio(foto=imagen_png('reemplazo.png'))).status_code, 302)
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.foto.name, original)
        self.assertTrue(solicitud.foto.storage.exists(original))

    def test_snapshot_protegido_y_datos_inmutables(self):
        ruta_foto = reverse('actividades:archivo_evidencia', args=[self.evidencia.pk])
        original = b''.join(self.client.get(ruta_foto).streaming_content)
        self.assertEqual(self.solicitar().status_code, 302)
        historial = self.client.get(self.historial)
        self.assertNotContains(historial, self.evidencia.archivo.name)
        self.assertContains(historial, 'Corregir datos y foto')
        snapshot = self.actividad.correcciones.get()
        self.assertEqual(snapshot.datos_originales['descripcion'], self.actividad.descripcion)
        self.assertEqual(snapshot.actor, self.delegado)
        snapshot.foto_original = 'reemplazo.png'
        with self.assertRaises(ValidationError):
            snapshot.save()
        with self.assertRaises(ValidationError):
            snapshot.delete()
        foto = reverse('actividades:foto_correccion', args=[snapshot.pk])
        self.assertEqual(b''.join(self.client.get(foto).streaming_content), original)
        self.client.force_login(self.funcionario)
        self.assertEqual(b''.join(self.client.get(foto).streaming_content), original)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(foto).status_code, 404)
        self.actividad.refresh_from_db()
        self.assertEqual((self.actividad.fecha, self.actividad.item_id, self.actividad.funcionario_id),
                         (date(2026, 10, 1), self.item.pk, self.funcionario.pk))
