"""Contratos renderizados de El Tubo; el responsive requiere prueba en navegador."""
from pathlib import Path

from django.test import override_settings
from django.urls import reverse

from actividades.tests.base import BaseActividades, crear_usuario
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TuboUITests(BaseActividades):
    def setUp(self):
        self.par = crear_usuario('colega-ui@example.test', Rol.FUNCIONARIO,
                                 self.delegacion, self.cargo)
        self.propia = self.crear_actividad(ingresa_agenda=True, descripcion='Actividad centinela')
        self.evidencia = self.crear_evidencia(self.propia)
        self.colega = self.crear_actividad(funcionario=self.par, ingresa_agenda=True,
                                          descripcion='Actividad colega')

    def abrir(self, usuario, **datos):
        self.client.force_login(usuario)
        return self.client.get('/agenda/tubo/', {'seccion': 'realizadas', **datos})

    def test_estructura_filtros_y_detalles_locales(self):
        self.evidencia.aprobar(self.delegado)
        for usuario in (self.funcionario, self.delegado):
            r = self.abrir(usuario, periodo=self.periodo.pk, item=self.item.pk,
                           estado='aprobada', funcionario=self.funcionario.pk, pagina=1)
            for texto in ('agenda/tubo.css?v=tubo-alertas-claro-2', 'class="agenda-tubo"',
                          'for="tubo-item"', 'id="tubo-item"', 'for="tubo-estado"',
                          'id="tubo-estado"', 'for="tubo-funcionario"', 'id="tubo-funcionario"',
                          '<option value="aprobada" selected>Aprobada</option>',
                          f'<option value="{self.item.pk}" selected>{self.item.nombre}</option>',
                          f'<option value="{self.periodo.pk}" selected>{self.periodo.nombre}</option>',
                          'href="?seccion=tubo"', 'Limpiar filtros',
                          '<th scope="col">Actividad</th>', '<th scope="col">Contacto</th>',
                          '<details>', '<summary>Ver detalles</summary>',
                          self.propia.descripcion, self.propia.accion, self.propia.contacto,
                          self.propia.telefono, self.propia.codigo, '15-10-2026',
                          'estado-aprobada', 'Ver foto protegida',
                          reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]),
                          'tabindex="0"', 'aria-label="Solicitudes y actividades en la agenda"',
                          'Total: 1'):
                self.assertContains(r, texto)
            self.assertNotContains(r, 'Actividad colega')

    def test_estados_legibles_con_valores_canonicos(self):
        self.crear_actividad(ingresa_agenda=True)
        for estado, etiqueta in [('sin_evidencia', 'Sin evidencia'), ('pendiente', 'Pendiente'),
                                  ('aprobada', 'Aprobada'), ('rechazada', 'Rechazada')]:
            if estado == 'aprobada':
                self.evidencia.aprobar(self.delegado)
            elif estado == 'rechazada':
                actividad = self.crear_actividad(ingresa_agenda=True)
                self.crear_evidencia(actividad).rechazar(self.delegado, 'Revisar')
            r = self.abrir(self.funcionario, seccion='mis', estado=estado)
            self.assertContains(r, f'<option value="{estado}" selected>{etiqueta}</option>', html=True)
            self.assertContains(r, f'estado-{estado}')
            self.assertContains(r, etiqueta)

    def test_globales_solo_tabla_agregada(self):
        self.evidencia.aprobar(self.delegado)
        for usuario in (self.coordinador, self.administrador):
            r = self.abrir(usuario)
            self.assertContains(r, '<caption>Actividades por ítem y evidencia</caption>', html=True)
            self.assertContains(r, '<th scope="col" class="tubo-numero">Actividades</th>', html=True)
            self.assertContains(r, '<td class="tubo-numero">1</td>', count=2, html=True)
            # El agregado refleja el listado publicado: aprobada y sin evidencia.
            self.assertContains(r, 'estado-sin_evidencia')
            self.assertContains(r, 'estado-aprobada')
            for texto in (self.propia.descripcion, self.propia.codigo, self.propia.contacto,
                          self.propia.telefono, self.funcionario.get_full_name(), '/archivo/',
                          'name="funcionario"', 'Ver detalles'):
                self.assertNotContains(r, texto)
            self.assertEqual(self.abrir(usuario, funcionario=self.funcionario.pk).status_code, 400)

    def test_vacios_y_limpieza_condicional(self):
        for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
            r = self.abrir(usuario)
            self.assertNotContains(r, 'Limpiar filtros')
            r = self.abrir(usuario, item=self.item_otro_cargo.pk)
            self.assertContains(r, 'No hay actividades que coincidan con estos filtros.')
            # S23b: la pestaña de actividades publicadas ya no aparece; el enlace
            # de limpieza conserva su sección.
            self.assertNotContains(r, '>Actividades publicadas</a>')
            self.assertContains(r, 'href="?seccion=realizadas">Limpiar filtros</a>')
        self.propia.ingresa_agenda = self.colega.ingresa_agenda = False
        self.propia.save(update_fields=['ingresa_agenda'])
        self.colega.save(update_fields=['ingresa_agenda'])
        for usuario in (self.funcionario, self.delegado, self.coordinador, self.administrador):
            r = self.abrir(usuario)
            self.assertContains(r, 'No hay actividades en la agenda para este período y alcance.')
            self.assertNotContains(r, 'Limpiar filtros')

    def test_paginacion_conserva_consulta(self):
        for i in range(22):
            self.crear_actividad(ingresa_agenda=True, descripcion=f'Fila {i}')
        r = self.abrir(self.funcionario, seccion='mis', estado='sin_evidencia', periodo=self.periodo.pk)
        self.assertContains(r, 'Mostrando 1–20 de 22 actividades en la agenda')
        self.assertNotContains(r, self.colega.descripcion)
        self.assertNotContains(r, self.colega.codigo)
        self.assertNotContains(r, self.propia.codigo)
        self.assertContains(r, f'seccion=mis&amp;estado=sin_evidencia&amp;periodo={self.periodo.pk}&amp;pagina=2')
        r = self.abrir(self.funcionario, seccion='mis', estado='sin_evidencia', periodo=self.periodo.pk, pagina=2)
        self.assertContains(r, 'Mostrando 21–22 de 22 actividades en la agenda')
        self.assertContains(r, 'Fila 0')
        self.assertContains(r, 'Fila 1')
        self.assertNotContains(r, self.colega.descripcion)
        self.assertNotContains(r, self.colega.codigo)
        self.assertNotContains(r, self.propia.codigo)

    def test_funcionario_conserva_solo_su_detalle_y_su_foto(self):
        self.evidencia.aprobar(self.delegado)
        self.crear_evidencia(self.colega).aprobar(self.delegado)
        r = self.abrir(self.funcionario)
        self.assertContains(r, '<summary>Ver detalles</summary>')
        self.assertContains(r, reverse('actividades:archivo_evidencia', args=[self.evidencia.pk]))
        self.assertNotContains(r, reverse('actividades:archivo_evidencia',
                                          args=[self.colega.evidencia.pk]))
        self.assertContains(r, 'Solo consulta del equipo')
        self.assertNotContains(r, 'Revisar evidencia')

    def test_controles_de_tabla_con_apariencia_de_boton(self):
        """S4: abrir/seleccionar y foto protegida son botones reales legibles."""
        self.evidencia.aprobar(self.delegado)
        r = self.abrir(self.funcionario)
        # La descripción sigue siendo el control de selección y el enlace
        # protegido sigue siendo un <a>; la apariencia vive en el CSS acotado.
        self.assertContains(r, 'class="tubo-select"')
        self.assertContains(r, 'class="tubo-enlace"')
        css = Path('agenda/static/agenda/tubo.css').read_text(encoding='utf-8')
        for regla in ('.agenda-tubo .tubo-select {', '.agenda-tubo .tubo-enlace {'):
            self.assertIn(regla, css)
        self.assertIn('min-height:44px', css)
        self.assertIn('var(--control-border)', css)
        # El código queda como dato secundario via clase propia, no rojo/audaz.
        self.assertIn('.tubo-codigo', css)
        self.assertTrue(Path('agenda/static/agenda/tubo.css').exists())

    def test_jerarquia_de_datos_en_la_tabla_historica(self):
        """S4: responsable destacado, fecha con peso y fila con hover acotado."""
        self.evidencia.aprobar(self.delegado)
        r = self.abrir(self.funcionario)
        self.assertContains(r, f'<span class="tubo-dato-principal">{self.funcionario.get_full_name()}</span>')
        css = Path('agenda/static/agenda/tubo.css').read_text(encoding='utf-8')
        self.assertIn('.agenda-tubo .tubo-dato-principal', css)
        self.assertIn('.agenda-tubo .tubo-detalle time { font-weight:600', css)
        self.assertIn('.agenda-tubo .tubo-detalle tbody tr:hover', css)
        # Etiquetas de estado/plazo legibles, no texto diminuto atenuado.
        self.assertIn('font-size:12px', css)

    def test_jerarquia_de_datos_en_la_mesa_de_solicitudes(self):
        """S4: el responsable de la solicitud es dato primario en el Tubo."""
        self.client.force_login(self.funcionario)
        self.assertEqual(self.client.post('/actividades/solicitudes/nueva/', {
            'item': self.item.pk, 'descripcion': 'Solicitud jerarquía',
            'contacto': 'Ana Vecina', 'telefono': '+56912345678',
            'junta_vecinos': 'Junta Los Aromos', 'fecha_limite': '2027-02-10',
            'dependencia': 'Respuesta de Tránsito',
            'tipo_declarado': 'ejecucion', 'beneficiario_declarado': 'otro',
        }).status_code, 302)
        r = self.abrir(self.delegado, seccion='tubo')
        self.assertContains(r, '<span class="tubo-dato-principal">')
        self.assertContains(r, '</span><small class="tubo-meta">')
