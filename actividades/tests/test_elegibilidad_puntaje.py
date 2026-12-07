"""Regresiones públicas de elegibilidad para el puntaje."""
from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from threading import Barrier, Event
from unittest.mock import patch

from django.db import OperationalError, connection, connections
from django.test import Client, TransactionTestCase, override_settings

from django.core.exceptions import PermissionDenied, ValidationError
from django.urls import reverse

from agenda.selectores import avances_aprobados, avances_cargo, conteos
from cuentas.validadores import Rol
from indicadores.models import AsignacionMetaFuncionario, MetaItem, Periodo
from indicadores.ponderaciones import avances_por_item
from .base import BaseActividades, HOY, crear_asignacion, crear_usuario, imagen_png


class ElegibilidadTests(BaseActividades):
    def setUp(self):
        # La plantilla del cargo se conserva; la meta propia es la que habilita el aporte.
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
        valores = dict(revision=actividad.revision_puntaje, tipo='ejecucion', beneficiario='otro', puntuar=True)
        valores.update(datos)
        actividad.revisar_puntaje(self.delegado, **valores)

    def test_historica_aprobada_no_puntua_y_cuenta_operativa_se_conserva(self):
        actividad = self.aprobada()
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(conteos(actividad.__class__.objects.filter(pk=actividad.pk))['aprobadas'], 1)

    def test_revision_aprobada_aplica_en_todas_las_lecturas(self):
        actividad = self.aprobada()
        self.revisar(actividad)
        self.assertEqual(self.cuenta(), 1)
        self.assertEqual(avances_aprobados(actividad.__class__.objects.all(), self.periodo)[self.funcionario.pk][self.item.pk], 1)
        self.assertEqual(avances_cargo(self.delegacion.pk, self.periodo)[(self.delegacion.pk, self.cargo.pk)][self.item.pk], 1)
        self.assertEqual(avances_por_item(self.delegacion.pk, self.cargo, self.periodo)[self.item.pk], 1)

    def test_criterios_y_contacto_son_obligatorios(self) -> None:
        """Los rechazos no registran decisión ni consumen la revisión."""
        elegible = self.aprobada()
        self.revisar(elegible)
        self.assertEqual(self.cuenta(), 1)  # control: la asignación propia sí aporta
        for cambio in [{'contacto': ''}, {'telefono': ''}]:
            with self.subTest(cambio=cambio):
                actividad = self.aprobada(**cambio)
                with self.assertRaises(ValidationError):
                    self.revisar(actividad)
                self.assertEqual(self.cuenta(), 1)
                actividad.refresh_from_db()
                self.assertEqual(actividad.revision_puntaje, 1)  # la decisión no se registró
        for revision in [{'tipo': ''}, {'beneficiario': ''},
                         {'tipo': 'preparacion'}, {'beneficiario': 'delegado'}]:
            with self.subTest(revision=revision):
                actividad = self.aprobada()
                historial = list(actividad.cambios.values())
                with self.assertRaisesMessage(ValidationError, 'confirme ejecución final'):
                    self.revisar(actividad, **revision)
                actividad.refresh_from_db()
                self.assertIsNone(actividad.puntuar)
                self.assertEqual(actividad.revision_puntaje, 1)
                self.assertEqual((actividad.tipo_confirmado, actividad.beneficiario_confirmado), ('', ''))
                self.assertEqual(list(actividad.cambios.values()), historial)
        self.assertEqual(self.cuenta(), 1)

    def test_sin_asignacion_no_aporta_aun_con_decision_positiva(self):
        actividad = self.aprobada()
        self.revisar(actividad)
        self.asignacion.delete()
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(MetaItem.objects.count(), 1)  # la plantilla no habilita el puntaje

    def test_decision_negativa_y_revision_obsoleta(self):
        actividad = self.aprobada()
        copia = actividad.__class__.objects.get(pk=actividad.pk)
        self.revisar(actividad, puntuar=False)
        with self.assertRaises(ValidationError):
            self.revisar(copia)
        self.assertEqual(self.cuenta(), 0)

    def test_actor_ajeno_y_periodo_cerrado_no_deciden(self):
        actividad = self.aprobada()
        with self.assertRaises(PermissionDenied):
            actividad.revisar_puntaje(self.delegado_ajeno, revision=1, tipo='ejecucion', beneficiario='otro', puntuar=True)
        self.periodo.abierto = False
        self.periodo.save()
        with self.assertRaises(ValidationError):
            self.revisar(actividad)
        self.assertEqual(self.cuenta(), 0)

    def test_ruta_publica_historica_es_visible_al_delegado(self):
        actividad = self.aprobada()
        self.client.force_login(self.delegado)
        respuesta = self.client.get(reverse('actividades:cola_validacion'))
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        self.assertContains(respuesta, f'actividad={actividad.pk}&amp;')
        self.assertContains(self.client.get(reverse('actividades:cola_validacion'), {'actividad': actividad.pk}), url)
        pagina = self.client.get(url)
        self.assertContains(pagina, 'Decisión de puntaje')
        self.assertContains(pagina, 'name="tipo"')
        self.assertContains(pagina, 'name="beneficiario"')
        datos = {'revision': 1, 'puntuar': 'si', 'tipo': 'ejecucion', 'beneficiario': 'otro'}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        self.assertEqual(self.cuenta(), 1)
        self.assertEqual(self.client.post(url, datos).status_code, 409)
        self.assertEqual(self.cuenta(), 1)
        historial = self.client.get(reverse('actividades:historial_actividad', args=[actividad.pk]))
        self.assertContains(historial, 'Evidencia aprobada')
        self.assertContains(historial, 'Decisión de puntaje', count=1)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post(url, datos).status_code, 403)

    def test_identidad_inactiva_y_evidencia_pendiente_no_deciden(self):
        actividad = self.crear_actividad()
        self.crear_evidencia(actividad)
        with self.assertRaises(ValidationError):
            self.revisar(actividad)
        self.delegado.is_active = False
        self.delegado.save()
        with self.assertRaises(PermissionDenied):
            self.revisar(actividad)
        self.assertEqual(self.cuenta(), 0)

    def test_ingreso_almacena_sin_declaraciones_y_conserva_la_compatibilidad_del_item(self):
        from actividades.models import Actividad

        self.client.force_login(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            datos = {'fecha': HOY.isoformat(), 'item': self.item.pk, 'descripcion': 'Visita',
                     'contacto': 'Vecino', 'telefono': '+56912345678', 'accion_guardado': 'guardar'}
            # El registro ya no captura tipo ni beneficiario (S3/T3).
            respuesta = self.client.post(reverse('actividades:registrar'), datos)
            self.assertEqual(respuesta.status_code, 302)
            actividad = Actividad.objects.get(funcionario=self.funcionario)
            self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))
            datos['item'] = self.item_otro_cargo.pk
            self.assertContains(self.client.post(reverse('actividades:registrar'), datos), 'Escoja una opción válida.')
        self.assertEqual(self.cuenta(), 0)

    def test_entrega_de_actividad_asignada_sin_declaraciones(self):
        actividad = self.crear_actividad(asignada_por=self.delegado)
        self.client.force_login(self.funcionario)
        url = reverse('actividades:entregar', args=[actividad.pk])
        # La entrega ya no declara tipo ni beneficiario (S3/T3).
        self.assertEqual(self.client.post(url, {'foto': imagen_png()}).status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))
        actividad.evidencia.aprobar(self.delegado)
        self.client.force_login(self.delegado)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        pagina = self.client.get(url)
        self.assertContains(pagina, 'Decisión de puntaje')
        self.assertContains(pagina, 'name="tipo"')
        self.assertContains(pagina, 'name="beneficiario"')
        self.assertEqual(self.client.post(url, {'revision': 1, 'puntuar': 'si', 'tipo': 'ejecucion', 'beneficiario': 'otro'}).status_code, 302)
        self.assertEqual(self.cuenta(), 1)
        actividad.refresh_from_db()
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))

    def test_solicitud_asignada_fluye_a_revision_sin_declaraciones(self):
        from django.urls import resolve

        with patch('django.utils.timezone.localdate', return_value=HOY):
            self.client.force_login(self.delegado)
            respuesta = self.client.post(reverse('actividades:solicitud_nueva'), {
                'funcionario': self.funcionario.pk, 'item': self.item.pk,
                'descripcion': 'Gestión asignada', 'contacto': 'Vecino',
                'telefono': '+56912345678', 'fecha_limite': (HOY + timedelta(days=1)).isoformat(),
            })
            self.assertEqual(respuesta.status_code, 302)
            pk = resolve(respuesta.url).kwargs['pk']
            detalle = reverse('actividades:solicitud_detalle', args=[pk])
            foto = reverse('actividades:solicitud_foto', args=[pk])
            self.client.force_login(self.funcionario)
            antes = self.client.get(detalle)
            self.assertContains(antes, 'name="revision" value="1"')
            self.assertEqual(self.client.get(foto).status_code, 404)  # todavía sin foto
            # 6 solicitudes más alcanzan el cupo del día de carga.
            self.client.force_login(self.delegado)
            otros = {'funcionario': self.funcionario.pk, 'item': self.item.pk,
                     'descripcion': 'Otra gestión', 'contacto': 'Vecino',
                     'telefono': '+56912345678', 'fecha_limite': (HOY + timedelta(days=1)).isoformat()}
            for _ in range(6):
                self.assertEqual(self.client.post(reverse('actividades:solicitud_nueva'), otros).status_code, 302)
            self.assertContains(self.client.post(reverse('actividades:solicitud_nueva'), otros),
                                'El funcionario alcanzó el límite de 7 registros por día de carga.')
            self.client.force_login(self.funcionario)
            # La foto del responsable ya no exige declarar tipo ni beneficiario.
            respuesta = self.client.post(foto, {'revision': 1, 'foto': imagen_png()})
            self.assertEqual(respuesta.status_code, 302)
            self.client.force_login(self.delegado)
            respuesta = self.client.post(reverse('actividades:solicitud_revisar', args=[pk]),
                                         {'revision': 2, 'accion': 'aprobar'})
            self.assertEqual(respuesta.status_code, 302)
            self.assertEqual(self.cuenta(), 0)
            cola = self.client.get(reverse('actividades:cola_validacion'))
            actividad = next(a for a in cola.context['pagina'] if a.descripcion == 'Gestión asignada')
            self.assertContains(cola, f'actividad={actividad.pk}&amp;')
            url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
            pagina = self.client.get(url)
            self.assertContains(pagina, 'Decisión de puntaje')
            self.assertContains(pagina, 'name="tipo"')
            self.assertContains(pagina, 'name="beneficiario"')
            actividad.refresh_from_db()
            self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('', ''))
            self.assertEqual(self.client.post(url, {'revision': 1, 'puntuar': 'si', 'tipo': 'ejecucion', 'beneficiario': 'otro'}).status_code, 302)
            self.assertEqual(self.cuenta(), 1)

    def test_foto_de_solicitud_creada_por_funcionario_no_exige_declaracion(self):
        from django.urls import resolve

        self.client.force_login(self.funcionario)
        with patch('django.utils.timezone.localdate', return_value=HOY):
            respuesta = self.client.post(reverse('actividades:registrar'), {
                'fecha': (HOY + timedelta(days=1)).isoformat(), 'item': self.item.pk,
                'descripcion': 'Solicitud propia', 'contacto': 'Vecino', 'telefono': '+56912345678',
                'accion_guardado': 'guardar'})
            self.assertEqual(respuesta.status_code, 302)
            pk = resolve(respuesta.url).kwargs['pk']
            respuesta = self.client.post(reverse('actividades:solicitud_foto', args=[pk]),
                                         {'revision': 1, 'foto': imagen_png()})
            self.assertEqual(respuesta.status_code, 302)
            self.client.force_login(self.delegado)
            self.assertEqual(self.client.post(reverse('actividades:solicitud_revisar', args=[pk]),
                                               {'revision': 2, 'accion': 'aprobar'}).status_code, 302)
        from actividades.models import Solicitud
        solicitud = Solicitud.objects.get(pk=pk)
        self.assertEqual((solicitud.tipo_declarado, solicitud.beneficiario_declarado), ('', ''))
        cola = self.client.get(reverse('actividades:cola_validacion'))
        actividad = next(a for a in cola.context['pagina'] if a.descripcion == 'Solicitud propia')
        self.assertContains(cola, f'actividad={actividad.pk}&amp;')
        self.assertContains(self.client.get(reverse('actividades:revisar_puntaje', args=[actividad.pk])),
                            'Decisión de puntaje')
        self.assertEqual(self.cuenta(), 0)

    def test_conteos_mixtos_y_tope_de_ciento_veinte(self):
        from actividades.models import Actividad
        from agenda.selectores import perfil

        for _ in range(2):
            self.revisar(self.aprobada())
        self.aprobada()
        excluida = self.aprobada()
        self.revisar(excluida, tipo='preparacion', puntuar=False)
        self.assertEqual(self.cuenta(), 2)
        resultado = perfil(self.funcionario, self.periodo)
        self.assertEqual(resultado['conteos']['aprobadas'], 4)
        self.assertEqual(resultado['filas'][0].avance, 2)
        self.assertEqual(resultado['filas'][0].porcentaje, 120)
        self.assertEqual(resultado['total'], 120)
        self.assertEqual(avances_por_item(self.delegacion.pk, self.cargo, self.periodo)[self.item.pk], 2)
        self.assertEqual(conteos(Actividad.objects.all())['aprobadas'], 4)

    def test_post_puntaje_no_elude_contacto_incompleto(self):
        actividad = self.aprobada(telefono='')
        self.client.force_login(self.delegado)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        respuesta = self.client.post(url, {'revision': 1, 'tipo': 'ejecucion',
                                          'beneficiario': 'otro', 'puntuar': 'si'})
        self.assertContains(respuesta, 'Esta gestión está excluida del puntaje.', status_code=409)
        self.assertEqual(self.cuenta(), 0)
        self.assertContains(self.client.get(url), 'name="revision" value="1"')
        historial = self.client.get(reverse('actividades:historial_actividad', args=[actividad.pk]))
        self.assertNotContains(historial, 'Decisión de puntaje')
        self.assertContains(historial, 'Evidencia aprobada')

    def test_detalle_indica_pendiente_no_puntuable_y_puntuable(self):
        from actividades import gestion_solicitudes as gestion
        from actividades.models import Solicitud

        with patch('django.utils.timezone.localdate', return_value=HOY):
            solicitud = gestion.registrar(self.funcionario, Solicitud(
                funcionario=self.funcionario, item=self.item, descripcion='Visita', contacto='Vecino',
                telefono='+56912345678', fecha_limite=HOY + timedelta(days=1),
                tipo_declarado='ejecucion', beneficiario_declarado='otro'))
            solicitud = gestion.enviar_foto(self.funcionario, solicitud.pk, solicitud.revision, imagen_png())
            solicitud = gestion.revisar(self.delegado, solicitud.pk, solicitud.revision, 'aprobar')
            actividad = solicitud.actividad
            self.client.force_login(self.funcionario)
            url = reverse('actividades:solicitud_detalle', args=[solicitud.pk])
            respuesta = self.client.get(url)
            self.assertContains(respuesta, 'requiere una decisión de puntaje')
            self.assertNotContains(respuesta, 'Ya suma a las metas')
            self.revisar(actividad, puntuar=False)
            respuesta = self.client.get(url)
            self.assertContains(respuesta, 'No suma a las metas')
            self.assertNotContains(respuesta, 'requiere una decisión de puntaje')
            self.revisar(actividad)
            respuesta = self.client.get(url)
            self.assertContains(respuesta, 'Realizado · Ya suma a las metas')
            self.assertNotContains(respuesta, '/media/')
            self.asignacion.delete()
            respuesta = self.client.get(url)
            self.assertContains(respuesta, 'No suma a las metas')
            self.assertNotContains(respuesta, 'Ya suma a las metas')

    def test_operational_error_ajeno_no_se_oculta(self):
        actividad = self.aprobada()
        self.client.force_login(self.delegado)
        with patch('actividades.models.Actividad.revisar_puntaje', side_effect=OperationalError('disk I/O error')):
            with self.assertRaisesMessage(OperationalError, 'disk I/O error'):
                self.client.post(reverse('actividades:revisar_puntaje', args=[actividad.pk]),
                    {'revision': 1, 'tipo': 'ejecucion', 'beneficiario': 'otro', 'puntuar': 'si'})

    def test_solicitud_futura_conserva_declaraciones_historicas_al_convertir(self):
        from actividades import gestion_solicitudes as gestion
        from actividades.models import Solicitud
        with patch('django.utils.timezone.localdate', return_value=HOY):
            solicitud = gestion.registrar(self.funcionario, Solicitud(
                funcionario=self.funcionario, item=self.item, descripcion='Visita', contacto='Vecino',
                telefono='+56912345678', fecha_limite=HOY + timedelta(days=1),
                tipo_declarado='preparacion', beneficiario_declarado='delegado'))
            solicitud = gestion.enviar_foto(self.funcionario, solicitud.pk, solicitud.revision, imagen_png())
            solicitud = gestion.revisar(self.delegado, solicitud.pk, solicitud.revision, 'aprobar')
        actividad = solicitud.actividad
        # Las declaraciones anteriores se conservan solo como historial.
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('preparacion', 'delegado'))
        self.assertEqual(self.cuenta(), 0)
        self.client.force_login(self.delegado)
        url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
        pagina = self.client.get(url)
        self.assertContains(pagina, 'Decisión de puntaje')
        self.assertNotContains(pagina, 'Declaración:')
        self.assertEqual(self.client.post(url, {'revision': 1, 'tipo': 'preparacion',
            'beneficiario': 'delegado', 'puntuar': 'si'}).status_code, 409)
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(self.client.post(url, {'revision': 1, 'tipo': 'ejecucion',
            'beneficiario': 'otro', 'puntuar': 'si'}).status_code, 302)
        actividad.refresh_from_db()
        self.assertEqual((actividad.tipo_declarado, actividad.beneficiario_declarado), ('preparacion', 'delegado'))
        self.assertEqual(self.cuenta(), 1)


class AsignacionPropiaTests(BaseActividades):
    """S1 y S4: solo la asignación de esa persona, ítem y fecha habilita el aporte."""

    def setUp(self):
        self.meta = MetaItem.objects.create(item=self.item, periodo=self.periodo, objetivo=1, peso=100)
        self.asignacion = crear_asignacion(self.funcionario, self.item)

    def aprobada(self, funcionario=None, **datos):
        actividad = self.crear_actividad(funcionario=funcionario or self.funcionario, **datos)
        self.crear_evidencia(actividad).aprobar(self.delegado)
        return actividad

    def decidir(self, actividad):
        actividad.revisar_puntaje(self.delegado, revision=actividad.revision_puntaje,
                                  tipo='ejecucion', beneficiario='otro', puntuar=True)

    def cuenta(self, funcionario=None):
        from actividades.models import Actividad
        return Actividad.aprobadas_de(funcionario or self.funcionario, self.item, self.periodo).count()

    def test_plantilla_sin_asignacion_propia_no_puntua(self):
        actividad = self.aprobada()
        self.decidir(actividad)
        self.asignacion.delete()
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(MetaItem.objects.count(), 1)

    def test_asignacion_de_otro_funcionario_no_puntua(self):
        from actividades.models import Actividad

        self.asignacion.delete()
        par = crear_usuario('par.elegibilidad@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        crear_asignacion(par, self.item)
        propia = self.aprobada()
        self.decidir(propia)
        ajena = self.aprobada(funcionario=par)
        self.decidir(ajena)
        self.assertFalse(Actividad.puntuables(Actividad.objects.filter(pk=propia.pk)).exists())
        self.assertTrue(Actividad.puntuables(Actividad.objects.filter(pk=ajena.pk)).exists())
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(self.cuenta(par), 1)
        self.assertEqual(avances_aprobados(Actividad.objects.all(), self.periodo),
                         {par.pk: {self.item.pk: 1}})

    def test_asignacion_de_otro_periodo_no_puntua(self):
        anterior = Periodo.objects.create(
            nombre='Anterior', fecha_inicio=date(2026, 7, 1), fecha_fin=date(2026, 9, 30))
        self.asignacion.delete()
        crear_asignacion(self.funcionario, self.item, anterior)
        actividad = self.aprobada()
        self.decidir(actividad)
        self.assertEqual(self.cuenta(), 0)

    def test_asignacion_de_alcance_anterior_no_puntua_tras_traslado(self):
        from actividades.models import Actividad

        actividad = self.aprobada()
        self.decidir(actividad)
        self.assertEqual(self.cuenta(), 1)
        antes = list(Actividad.objects.order_by('pk').values())
        self.funcionario.cargo = self.otro_cargo
        self.funcionario.save()
        self.assertEqual(self.cuenta(), 0)
        self.assertEqual(list(Actividad.objects.order_by('pk').values()), antes)
        self.assertEqual(
            AsignacionMetaFuncionario.objects.filter(funcionario=self.funcionario).count(), 1)


class RevisionConcurrenteTests(TransactionTestCase):
    def test_dos_post_superpuestos_conservan_una_decision(self):
        from actividades.models import Evidencia

        BaseActividades.setUpTestData.__func__(self.__class__)
        with TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            actividad = BaseActividades.crear_actividad(self)
            Evidencia.objects.create(actividad=actividad, archivo=imagen_png()).aprobar(self.delegado)
            clientes = [Client(raise_request_exception=False), Client(raise_request_exception=False)]
            for cliente in clientes:
                cliente.force_login(self.delegado)
            barrera = Barrier(2, timeout=15)
            liberado = Event()
            url = reverse('actividades:revisar_puntaje', args=[actividad.pk])
            datos = {'revision': 1, 'puntuar': 'si', 'tipo': 'ejecucion', 'beneficiario': 'otro'}
            def enviar(par):
                indice, cliente = par
                def sincronizar(execute, sql, params, many, context):
                    if sql.startswith('UPDATE "actividades_actividad" SET "puntuar"'):
                        barrera.wait()
                        if indice == 1 and not liberado.wait(15):
                            raise AssertionError('La primera revisión no terminó')
                    return execute(sql, params, many, context)
                try:
                    with connection.execute_wrapper(sincronizar):
                        return cliente.post(url, datos).status_code
                finally:
                    connections.close_all()
                    if indice == 0:
                        liberado.set()
            with ThreadPoolExecutor(max_workers=2) as pool:
                estados = sorted(pool.map(enviar, enumerate(clientes)))
            self.assertEqual(estados, [302, 409])
            self.assertContains(clientes[0].get(url), 'name="revision" value="2"')
            historial_url = reverse('actividades:historial_actividad', args=[actividad.pk])
            self.assertContains(clientes[0].get(historial_url), 'Decisión de puntaje', count=1)
            self.assertEqual(clientes[0].post(url, datos).status_code, 409)
            self.assertContains(clientes[0].get(url), 'name="revision" value="2"')
            self.assertContains(clientes[0].get(historial_url), 'Decisión de puntaje', count=1)
