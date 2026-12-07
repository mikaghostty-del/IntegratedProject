"""Contrato HTTP de la navegación y el resumen individual de Metas."""
from django.test import override_settings
from django.urls import reverse

from indicadores.tests.asignaciones_fixtures import BaseAsignaciones
from organizacion.models import FelicitacionReclamo
from indicadores.tests.test_integracion_plantillas import href_de, parametros


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MetasDosVistasTests(BaseAsignaciones):
    def abrir(self, **filtros):
        self.client.force_login(self.delegado)
        return self.client.get(reverse('indicadores:metas'), {
            'periodo': self.periodo.pk, 'cargo': self.cargo.pk, **filtros})

    def test_una_sola_vista_visible_y_contexto_en_los_enlaces(self):
        individual = self.abrir(funcionario=self.funcionario.pk)
        self.assertContains(individual, 'id="vista-plantilla" data-workspace hidden')
        pauta = self.abrir(vista='plantilla', funcionario=self.funcionario.pk)
        self.assertContains(pauta, 'id="vista-funcionario" data-workspace-individual hidden')
        enlace = parametros(href_de(pauta.content.decode(), 'Metas por funcionario'))
        self.assertEqual(enlace['funcionario'], str(self.funcionario.pk))
        self.assertEqual(enlace['vista'], 'funcionario')

    def test_busqueda_ignora_tildes_y_no_cambia_el_detalle_activo(self):
        self.funcionario_2.first_name = 'Ángela'
        self.funcionario_2.save(update_fields=['first_name'])
        respuesta = self.abrir(funcionario=self.funcionario.pk, q='angela')
        self.assertContains(respuesta, '1 resultado')
        self.assertContains(respuesta, self.funcionario_2.get_full_name())
        self.assertContains(respuesta, f'<h4>{self.funcionario.get_full_name()}')
        self.assertContains(self.abrir(q='zzzzz'), 'No se encontraron funcionarios')

    def test_tarjetas_muestran_avance_y_dan_acceso_al_funcionario(self):
        self.guardar(self.funcionario, {self.item.pk: (60, 10), self.segundo_item.pk: (40, 5)})
        respuesta = self.abrir()
        self.assertContains(respuesta, 'class="metas-persona-card"', count=2)
        self.assertContains(respuesta, '2 metas asignadas')
        self.assertContains(respuesta, '100% ponderado')
        self.assertContains(respuesta, 'Sin asignar')
        self.assertRegex(respuesta.content.decode(),
                         rf'<a class="metas-persona-card" href="[^\"]*funcionario={self.funcionario.pk}(?:&amp;|\")')
        detalle = self.abrir(funcionario=self.funcionario.pk)
        self.assertContains(detalle, f'<h4>{self.funcionario.get_full_name()}</h4>')
        self.assertNotContains(detalle, 'class="metas-persona-card"')

    def test_tablas_conservan_solo_las_columnas_del_canvas(self):
        respuesta = self.abrir(funcionario=self.funcionario.pk)
        self.assertContains(respuesta, '<th scope="col">Ítem</th>')
        self.assertContains(respuesta, '<th scope="col">Objetivo</th>')
        self.assertContains(respuesta, '<th scope="col">Ponderación</th>')
        self.assertContains(respuesta, '<th scope="col">Avance</th>')
        self.assertNotContains(respuesta, 'Aporte ponderado')
        self.assertNotContains(respuesta, 'Cumplimiento individual</th>')
        self.assertNotContains(respuesta, 'Ver plantilla del cargo')
        self.assertNotContains(respuesta, 'value="copiar_faltantes"')
        self.assertContains(respuesta, 'Restablecer plantilla')
        self.assertContains(respuesta, 'aria-label="Desactivar:')
        self.assertContains(respuesta, 'aria-label="Editar:')

    def test_registro_de_ausencias_abre_lista_de_la_persona_y_periodo(self):
        respuesta = self.abrir(funcionario=self.funcionario.pk)
        enlace = href_de(respuesta.content.decode(), 'Registro de ausencias')
        self.assertEqual(enlace, reverse('cuentas:ausencias_list') +
                         f'?funcionario={self.funcionario.pk}&periodo={self.periodo.pk}')
        self.assertEqual(self.client.get(enlace).status_code, 200)

    def test_total_y_ajuste_usan_reconocimientos_del_periodo(self):
        registro = FelicitacionReclamo.objects.create(
            tipo='felicitacion', fecha=self.periodo.fecha_inicio, asunto='Atención',
            descripcion='Registro de prueba', procedencia='Vecindario',
            funcionario=self.funcionario, delegacion=self.funcionario.delegacion,
            creado_por=self.delegado)
        FelicitacionReclamo.objects.filter(pk=registro.pk).update(respaldo='felicitaciones/demo.png')
        respuesta = self.abrir(funcionario=self.funcionario.pk)
        self.assertContains(respuesta, 'id="cumplimiento-total"')
        self.assertContains(respuesta, '>10%</output>')
        self.assertContains(respuesta, '>+10%</output>')
