"""Public tab contracts; no production data is used."""
from unittest.mock import patch

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from actividades.models import Actividad, Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TuboPestanasTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.par = crear_usuario('peer-tabs@example.test', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.pendiente = self.crear_actividad(ingresa_agenda=True, descripcion='Pendiente propia')
        self.crear_evidencia(self.pendiente)
        self.aprobada = self.crear_actividad(funcionario=self.par, ingresa_agenda=True,
                                            descripcion='Realizada del equipo')
        self.crear_evidencia(self.aprobada).aprobar(self.delegado)
        self.sin_tubo = self.crear_actividad(descripcion='Propia fuera del Tubo')
        ajeno = crear_usuario('foreign-tabs@example.test', Rol.FUNCIONARIO, self.otra_delegacion, self.cargo)
        self.ajena = self.crear_actividad(funcionario=ajeno, item=self.item_otra_delegacion,
                                         ingresa_agenda=True, descripcion='Registro ajeno')
        self.client.force_login(self.funcionario)

    def abrir(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def test_realizadas_publica_las_actividades_del_tubo_con_su_evidencia(self):
        """S8/T7: la pestaña publica lo ingresado al Tubo aunque la evidencia no esté aprobada."""
        sin_evidencia = self.crear_actividad(ingresa_agenda=True, descripcion='Publicada sin evidencia')
        before = (Actividad.objects.count(), Solicitud.objects.count())
        r = self.abrir(seccion='realizadas')
        self.assertContains(r, 'Actividades publicadas')
        for texto in (self.aprobada.descripcion, self.pendiente.descripcion,
                      sin_evidencia.descripcion, 'estado-aprobada', 'estado-pendiente'):
            self.assertContains(r, texto)
        for texto in (self.sin_tubo.descripcion, self.ajena.descripcion):
            self.assertNotContains(r, texto)
        self.assertEqual(r.context['pagina'].paginator.count, 3)
        self.assertContains(r, 'class="tubo-mesa"')
        self.assertContains(r, 'data-ficha="actividad-ficha-')
        # La foto protegida sigue protegida y la revisión sigue solo del Delegado.
        self.assertNotContains(r, reverse('actividades:archivo_evidencia', args=[self.aprobada.evidencia.pk]))
        self.assertContains(r, reverse('actividades:archivo_evidencia', args=[self.pendiente.evidencia.pk]))
        self.assertNotContains(r, reverse('actividades:validar', args=[self.pendiente.evidencia.pk]))
        filtrada = self.abrir(seccion='realizadas', estado='pendiente')
        self.assertEqual(filtrada.context['pagina'].paginator.count, 1)
        self.assertContains(filtrada, self.pendiente.descripcion)
        self.assertNotContains(filtrada, self.aprobada.descripcion)
        self.assertEqual(self.abrir(seccion='realizadas', estado='sin_evidencia').context['pagina'].paginator.count, 1)
        # El Delegado mantiene su revisión puntual; los globales solo agregados.
        self.client.force_login(self.delegado)
        revision = self.abrir(seccion='realizadas')
        self.assertContains(revision, self.pendiente.descripcion)
        self.assertContains(revision, reverse('actividades:validar', args=[self.pendiente.evidencia.pk]))
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            agregado = self.abrir(seccion='realizadas')
            # Agregado global: cubre ambas delegaciones de la fixture y sin filas.
            self.assertEqual(agregado.context['conteos']['total'], 4)
            self.assertEqual({g['evidencia__estado'] for g in agregado.context['grupos']},
                             {None, 'pendiente', 'aprobada'})
            for texto in (self.pendiente.descripcion, self.aprobada.descripcion, 'Ver foto protegida'):
                self.assertNotContains(agregado, texto)
        # Tabla pública de solo lectura.
        self.assertEqual((Actividad.objects.count(), Solicitud.objects.count()), before)

    def test_mis_actividades_incluye_propias_de_cualquier_estado_y_destino(self):
        r = self.abrir(seccion='mis')
        for texto in (self.pendiente.descripcion, self.sin_tubo.descripcion, 'Registrar actividad realizada'):
            self.assertContains(r, texto)
        for texto in (self.aprobada.descripcion, self.ajena.descripcion):
            self.assertNotContains(r, texto)
        self.assertContains(r, f'href="{reverse("actividades:actividad_realizada")}">Registrar actividad realizada</a>')
        self.assertEqual(r.context['pagina'].paginator.count, 2)

    def test_solo_consulta_la_seccion_activa(self):
        with patch('agenda.seguimiento.contexto', side_effect=AssertionError('Inactive tab queried')):
            self.assertEqual(self.abrir(seccion='realizadas').status_code, 200)
            self.assertEqual(self.abrir(seccion='mis').status_code, 200)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.abrir().status_code, 200)
        activity_table = Actividad._meta.db_table
        self.assertFalse(any(f'"{activity_table}"' in q['sql'] for q in queries))

    def test_mis_no_disponible_a_roles_sin_actividades_propias(self):
        before = Actividad.objects.count()
        for usuario in (self.delegado, self.coordinador, self.administrador):
            self.client.force_login(usuario)
            r = self.abrir(seccion='mis')
            self.assertEqual(r.status_code, 400)
        self.assertEqual(Actividad.objects.count(), before)

    def test_paginacion_y_consultas_no_crecen_por_fila(self):
        with CaptureQueriesContext(connection) as initial:
            self.assertContains(self.abrir(seccion='mis'), self.pendiente.descripcion)
        for i in range(22):
            self.crear_actividad(descripcion=f'Personal {i}')
        with CaptureQueriesContext(connection) as expanded:
            r = self.abrir(seccion='mis')
            self.assertEqual(len(r.context['pagina']), 20)
            self.assertContains(r, 'seccion=mis&amp;pagina=2')
        self.assertEqual(len(initial), len(expanded))
        r = self.abrir(seccion='mis', pagina=2)
        self.assertEqual(len(r.context['pagina']), 4)
        self.assertEqual(r.context['pagina'].number, 2)

    def test_seccion_desconocida_no_modifica_registros(self):
        before = (Actividad.objects.count(), Solicitud.objects.count())
        for seccion in ('desconocida', '', 'MIS'):
            self.assertEqual(self.abrir(seccion=seccion).status_code, 400)
        self.assertEqual((Actividad.objects.count(), Solicitud.objects.count()), before)

    def test_mis_preserva_estados_y_filtros_sin_abrir_datos_del_equipo(self):
        rechazada = self.crear_actividad(descripcion='Propia rechazada')
        self.crear_evidencia(rechazada).rechazar(self.delegado, 'Corregir')
        aprobada = self.crear_actividad(descripcion='Propia aprobada')
        self.crear_evidencia(aprobada).aprobar(self.delegado)
        for estado, actividad in (('pendiente', self.pendiente), ('sin_evidencia', self.sin_tubo),
                                  ('rechazada', rechazada), ('aprobada', aprobada)):
            r = self.abrir(seccion='mis', estado=estado, codigo=actividad.codigo)
            self.assertEqual(r.context['pagina'].paginator.count, 1)
            self.assertContains(r, actividad.descripcion)
            self.assertContains(r, 'name="seccion" value="mis"')
            self.assertNotContains(r, self.aprobada.descripcion)

    def test_navegacion_nativa_y_cierre_disponible(self):
        """S23b: la navegación muestra solo Tubo y Mis compromisos; las secciones
        históricas sigue sirviendo por URL sin enlaces visibles."""
        r = self.abrir()
        self.assertContains(r, '?seccion=tubo')
        self.assertContains(r, 'href="?seccion=compromisos"')
        self.assertNotContains(r, '?seccion=realizadas')
        self.assertNotContains(r, '?seccion=mis')
        self.assertNotContains(r, 'Actividades registradas')
        r = self.abrir(seccion='realizadas')
        self.assertContains(r, 'id="tubo-ficha-cerrar"')
        self.assertContains(r, 'Cerrar resumen')
