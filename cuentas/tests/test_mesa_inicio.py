from datetime import date

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from actividades.models import Actividad, CambioActividad, CupoDiario, Evidencia, Validacion, VersionCorreccion
from actividades.servicios import solicitar_correccion, reenviar_correccion
from indicadores.models import Periodo
from actividades.tests.base import BaseActividades, crear_usuario, imagen_png
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MesaInicioTests(BaseActividades):
    def inicio(self, usuario=None):
        self.client.force_login(usuario or self.delegado)
        return self.client.get(reverse('cuentas:inicio'))

    def revision(self):
        return self.client.get(reverse('actividades:cola_validacion'))

    def test_resumen_y_pendientes_reales_sin_otra_delegacion(self):
        propia = self.crear_evidencia()
        ajeno = crear_usuario('ajeno@example.com', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        extranjera = self.crear_evidencia(self.crear_actividad(funcionario=ajeno, item=self.item_otra_delegacion))
        respuesta = self.inicio()
        self.assertContains(respuesta, 'Delegación %s' % self.delegado.delegacion.nombre)
        self.assertContains(respuesta, 'Período actual')
        self.assertNotContains(respuesta, 'Revisiones pendientes')
        self.assertNotContains(respuesta, 'Pendientes y alertas')
        revision = self.revision()
        self.assertContains(revision, 'Revisiones pendientes')
        self.assertContains(revision, propia.actividad.codigo)
        self.assertNotContains(revision, extranjera.actividad.codigo)

    def test_fecha_ultimo_reenvio_y_orden_desempate(self):
        primera = self.crear_evidencia()
        segunda = self.crear_evidencia()
        primera.rechazar(self.delegado, 'Una')
        primera.corregir(self.funcionario, imagen_png('uno.png'))
        primera.rechazar(self.delegado, 'Dos')
        primera.corregir(self.funcionario, imagen_png('dos.png'))
        respuesta = self.inicio()
        tareas = respuesta.context['mesa']['revisiones']
        self.assertEqual([x['id'] for x in tareas], [segunda.actividad_id, primera.actividad_id])
        ultimo = CambioActividad.objects.filter(actividad=primera.actividad, accion=CambioActividad.Accion.EVIDENCIA_CORREGIDA).latest('registrado_en')
        self.assertEqual(tareas[1]['pending_since'], ultimo.registrado_en)

    def test_aprobada_sin_puntaje_aparece_y_get_no_escribe(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        modelos = (Actividad, Evidencia, CambioActividad, Validacion, CupoDiario)
        antes = [list(modelo.objects.order_by('pk').values()) for modelo in modelos]
        self.inicio()
        respuesta = self.revision()
        self.assertContains(respuesta, 'Decidir puntaje')
        self.assertContains(respuesta, evidencia.actividad.codigo)
        self.assertEqual(antes, [list(modelo.objects.order_by('pk').values()) for modelo in modelos])

    def test_periodo_cerrado_no_es_accionable_y_sin_periodo(self):
        evidencia = self.crear_evidencia()
        self.periodo.abierto = False
        self.periodo.save()
        respuesta = self.inicio()
        self.assertContains(respuesta, 'No hay un período abierto.')
        self.assertEqual(respuesta.context['mesa']['revisiones'], [])
        revision = self.revision()
        self.assertContains(revision, evidencia.actividad.codigo)
        self.assertContains(revision, 'Período cerrado')

    def test_correccion_r8_recibida_aprobada_y_resuelta(self):
        evidencia = self.crear_evidencia()
        evidencia.aprobar(self.delegado)
        actividad = evidencia.actividad
        correccion = solicitar_correccion(self.delegado, actividad.pk, revision=actividad.revision_puntaje, motivo='Aclarar foto')
        respuesta = self.inicio()
        self.assertEqual(respuesta.context['mesa']['alertas'][0]['motive'], 'Aclarar foto')
        self.assertEqual(respuesta.context['mesa']['revisiones'], [])
        actividad.refresh_from_db()
        campos = ('descripcion', 'accion', 'contacto', 'telefono', 'tipo_declarado', 'beneficiario_declarado')
        datos = {campo: getattr(actividad, campo) for campo in campos}
        reenviar_correccion(self.funcionario, actividad.pk, revision=actividad.revision_puntaje, datos=datos)
        respuesta = self.inicio()
        tarea = respuesta.context['mesa']['revisiones'][0]
        self.assertEqual(tarea['stage'], 'enviada')
        self.assertGreaterEqual(tarea['pending_since'], VersionCorreccion.objects.get(correccion=correccion).creada_en)
        self.assertEqual(self.client.get(tarea['url']).status_code, 200)
        actividad.refresh_from_db()
        evidencia.refresh_from_db()
        evidencia.rechazar(self.delegado, 'Aún falta claridad', revision=actividad.revision_puntaje)
        actividad.refresh_from_db()
        reenviar_correccion(self.funcionario, actividad.pk, revision=actividad.revision_puntaje, datos=datos)
        tarea = self.inicio().context['mesa']['revisiones'][0]
        version = VersionCorreccion.objects.filter(correccion=correccion).latest('creada_en')
        self.assertEqual(VersionCorreccion.objects.filter(correccion=correccion).count(), 2)
        self.assertGreaterEqual(tarea['pending_since'], version.creada_en)
        actividad.refresh_from_db()
        evidencia.refresh_from_db()
        evidencia.aprobar(self.delegado, revision=actividad.revision_puntaje)
        respuesta = self.inicio()
        self.assertEqual(respuesta.context['mesa']['revisiones'][0]['stage'], 'aprobada')
        self.assertEqual(self.client.get(respuesta.context['mesa']['revisiones'][0]['url']).status_code, 200)
        actividad.refresh_from_db()
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje, tipo='ejecucion', beneficiario='otro', puntuar=True)
        self.assertEqual(self.inicio().context['mesa']['revisiones'], [])

    def test_desempate_y_fecha_historica_desconocida(self):
        primera, segunda, antigua = self.crear_evidencia(), self.crear_evidencia(), self.crear_evidencia()
        fecha = timezone.now()
        Evidencia.objects.filter(pk__in=[primera.pk, segunda.pk]).update(subida_en=fecha)
        CambioActividad.objects.filter(actividad=antigua.actividad, accion=CambioActividad.Accion.EVIDENCIA_ENTREGADA).update(accion=CambioActividad.Accion.MODIFICADA)
        respuesta = self.inicio()
        tareas = respuesta.context['mesa']['revisiones']
        self.assertEqual([t['id'] for t in tareas], [primera.actividad_id, segunda.actividad_id, antigua.actividad_id])
        self.assertContains(self.revision(), 'Fecha histórica de ingreso desconocida')

    def test_periodo_actual_y_pendiente_historico_se_distinguen(self):
        evidencia = self.crear_evidencia()
        self.periodo.abierto = False
        self.periodo.save()
        Periodo.objects.create(nombre='Actual', fecha_inicio=date(2027, 1, 1), fecha_fin=date(2027, 12, 31), abierto=True)
        respuesta = self.inicio()
        self.assertEqual(respuesta.context['conteos']['total'], 0)
        self.assertEqual(respuesta.context['mesa']['revisiones'], [])
        revision = self.revision()
        self.assertContains(revision, evidencia.actividad.codigo)
        self.assertContains(revision, 'Período cerrado')

    def test_asignacion_sin_evidencia_tiene_responsable_y_enlace(self):
        actividad = self.crear_actividad(asignada_por=self.delegado)
        respuesta = self.inicio()
        alerta = respuesta.context['mesa']['alertas'][0]
        self.assertEqual(alerta['stage'], 'sin_evidencia')
        revision = self.revision()
        self.assertContains(revision, actividad.codigo)
        self.assertContains(revision, 'Esperando evidencia del funcionario')
        self.assertEqual(alerta['owner'], self.funcionario.get_full_name())
        self.assertEqual(self.client.get(alerta['url']).status_code, 200)

    def test_identidad_inactiva_no_obtiene_dashboard(self):
        self.client.force_login(self.delegado)
        self.delegado.is_active = False
        self.delegado.save()
        self.assertNotEqual(self.client.get(reverse('cuentas:inicio')).status_code, 200)

    def test_otros_roles_mantienen_su_inicio(self):
        respuesta = self.inicio(self.funcionario)
        self.assertTemplateUsed(respuesta, 'cuentas/home_funcionario.html')
        self.assertNotIn('mesa', respuesta.context)

    def test_inicio_filtra_funcionarios_por_cargo(self):
        from organizacion.models import Cargo
        otro_cargo = Cargo.objects.create(nombre='Otro cargo de prueba')
        otra = crear_usuario('otra.cargo@example.com', Rol.FUNCIONARIO, self.delegacion, otro_cargo)
        respuesta = self.inicio()
        cargos = {str(c['cargo'].pk) for c in respuesta.context['cargos']}
        self.assertEqual(cargos, {str(self.cargo.pk), str(otro_cargo.pk)})
        elegido = respuesta.context['cargo_actual']
        self.assertTrue(all(str(e['funcionario'].cargo_id) == elegido
                            for e in respuesta.context['equipo_cargo']))
        self.client.force_login(self.delegado)
        filtrada = self.client.get(reverse('cuentas:inicio'), {'cargo': otro_cargo.pk})
        self.assertEqual([e['funcionario'].pk for e in filtrada.context['equipo_cargo']], [otra.pk])
        self.assertContains(filtrada, otra.get_full_name())
        self.assertNotContains(filtrada, 'href="%s' % reverse('agenda:funcionario_detalle', args=[self.funcionario.pk]))

    def test_revision_filtra_en_embudo(self):
        propia = self.crear_evidencia()
        otro = crear_usuario('otro.cargo.rev@example.com', Rol.FUNCIONARIO, self.delegacion, self.otro_cargo)
        otro.first_name = 'Bernardita'
        otro.save(update_fields=['first_name'])
        ajena = self.crear_evidencia(self.crear_actividad(funcionario=otro, item=self.item_otro_cargo))
        self.client.force_login(self.delegado)
        url = reverse('actividades:cola_validacion')
        todos = self.revision()
        self.assertNotContains(todos, 'Actividades por revisar y seguir')
        self.assertEqual({c['pk'] for c in todos.context['cargos_filtro']},
                         {str(self.cargo.pk), str(self.otro_cargo.pk)})
        ids = lambda r: {a.pk for a in r.context['pagina']}
        self.assertEqual(ids(todos), {propia.actividad_id, ajena.actividad_id})
        self.assertEqual(ids(self.client.get(url, {'cargo': self.otro_cargo.pk})), {ajena.actividad_id})
        self.assertEqual(ids(self.client.get(url, {'q': otro.first_name})), {ajena.actividad_id})
        self.assertEqual(ids(self.client.get(url, {'q': propia.actividad.codigo})), {propia.actividad_id})
        self.assertEqual(ids(self.client.get(url, {'q': '#%d' % ajena.actividad_id})), {ajena.actividad_id})
        invalida = self.client.get(url, {'cargo': 'x'})
        self.assertEqual(invalida.context['cargo_filtro'], '')
        self.assertEqual(ids(invalida), {propia.actividad_id, ajena.actividad_id})
        elegida = self.client.get(url, {'cargo': self.otro_cargo.pk, 'actividad': ajena.actividad_id})
        self.assertContains(elegida, 'id="revision-detalle"')
        self.assertContains(elegida, 'actividad=%d&amp;estado=&amp;pagina=1&amp;cargo=%d'
                        % (ajena.actividad_id, self.otro_cargo.pk))
