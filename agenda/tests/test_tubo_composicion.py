"""Composición acotada de El Tubo: cabecera compacta, fila ligera, ficha con acciones tempranas y avisos concisos."""
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse

from actividades.models import Solicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario, imagen_png
from cuentas.validadores import Rol
from organizacion.models import ReglaAlerta


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class TuboComposicionTests(BaseActividades):
    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.solicitud = Solicitud.objects.create(
            funcionario=self.funcionario, creador=self.funcionario, item=self.item,
            descripcion='Solicitud de composición', contacto='Vecina composición',
            telefono='+56987654321', junta_vecinos='Junta Composición',
            territorio='Territorio composición', area_persona='Área composición',
            origen='interna_municipal', dependencia='Dependencia composición',
            fecha_limite=HOY + timedelta(days=2), foto=imagen_png())
        self.client.force_login(self.delegado)

    def tubo(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def fila(self, respuesta):
        return respuesta.content.decode().split('<tbody>', 1)[1].split('</tbody>', 1)[0]

    def ficha(self, respuesta):
        return respuesta.content.decode().split(f'<template id="tubo-ficha-{self.solicitud.pk}">')[1].split('</template>')[0]

    def tarjetas(self, respuesta):
        return respuesta.content.decode().split('tubo-tarjetas', 1)[1].split('</section>', 1)[0]

    def test_cabecera_delegado_muestra_delegacion_y_accion(self):
        r = self.tubo()
        self.assertContains(r, f'Gestión territorial · Delegado · {self.delegacion.nombre}')
        self.assertContains(r, f'href="{reverse("actividades:compromiso_nuevo")}">Nuevo compromiso</a>')

    def test_paginacion_identifica_solicitudes_tubo(self):
        self.assertContains(self.tubo(), 'Mostrando 1–1 de 1 solicitudes Tubo')

    def test_funcionario_conserva_su_accion_y_muestra_delegacion(self):
        self.client.force_login(self.funcionario)
        r = self.tubo()
        self.assertContains(r, f'Gestión territorial · Funcionario · {self.delegacion.nombre}')
        self.assertContains(r, f'href="{reverse("actividades:actividad_realizada")}">Registrar actividad realizada</a>')

    def test_pestana_por_verificar_cuenta_la_bandeja_del_delegado(self):
        """S6: el acceso a la cola de evidencias usa el conteo real del alcance delegado."""
        self.crear_evidencia(self.crear_actividad())
        enlace = reverse('actividades:cola_validacion')
        self.assertContains(self.tubo(), f'href="{enlace}?estado=evidencia">Por verificar · 1</a>')
        # Ningún otro rol recibe el acceso: la cola de revisión es del Delegado.
        for usuario in (self.funcionario, self.coordinador, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.client.force_login(usuario)
                self.assertNotContains(self.tubo(), enlace)

    def test_globales_conservan_solo_el_agregado_sin_enlaces_privados(self):
        """La ampliación es de presentación: los roles globales siguen sin filas ni rutas privadas."""
        for usuario in (self.coordinador, self.administrador):
            with self.subTest(rol=usuario.rol):
                self.client.force_login(usuario)
                r = self.tubo()
                html = r.content.decode()
                self.assertContains(r, 'Consulta agregada, sin identidades, contactos ni imágenes.')
                self.assertContains(r, '<dl class="tubo-resumen">')
                self.assertContains(r, 'Antes de filtros')
                for privado in (self.solicitud.descripcion, self.solicitud.contacto,
                                self.solicitud.telefono, self.solicitud.territorio,
                                self.solicitud.dependencia, self.solicitud.codigo,
                                'class="tubo-select"', 'id="tubo-ficha"',
                                reverse('actividades:solicitud_detalle', args=[self.solicitud.pk]),
                                reverse('actividades:solicitud_foto', args=[self.solicitud.pk])):
                    self.assertNotContains(r, privado)
                self.assertNotIn('Por verificar ·', html)

    def test_ficha_muestra_acciones_antes_de_los_datos(self):
        """S2: las acciones autorizadas van inmediatamente después del título y estado."""
        self.solicitud.estado = 'por_verificar'
        self.solicitud.save(update_fields=['estado'])
        respuesta = self.tubo()
        ficha = self.ficha(respuesta)
        acciones = ficha[ficha.index('tubo-ficha-acciones'):ficha.index('<dl')]
        self.assertLess(ficha.index('tubo-ficha-acciones'), ficha.index('<dl'))
        # Con por_verificar + foto + delegado activo, la revisión encabeza y es
        # la única acción primaria; Gestionar queda secundaria con su URL intacta.
        detalle = reverse('actividades:solicitud_detalle', args=[self.solicitud.pk])
        self.assertIn('Revisar evidencia', acciones)
        self.assertLess(acciones.index('#revision-evidencia'), acciones.index('Gestionar solicitud'))
        self.assertEqual(acciones.count('class="btn"'), 1)
        self.assertIn(f'class="btn sec" href="{detalle}"', acciones)
        self.assertIn(f'href="{detalle}#revision-evidencia"', acciones)
        self.assertIn(f'href="{detalle}#historial-seguimiento"', acciones)
        self.assertIn('id="tubo-ficha-cerrar"', respuesta.content.decode())

    def test_ficha_gestionar_primaria_en_estado_ordinario(self):
        """S2: sin por_verificar con foto, Gestionar sigue siendo la acción primaria."""
        respuesta = self.tubo()
        ficha = self.ficha(respuesta)
        acciones = ficha[ficha.index('tubo-ficha-acciones'):ficha.index('<dl')]
        detalle = reverse('actividades:solicitud_detalle', args=[self.solicitud.pk])
        self.assertIn(f'class="btn" href="{detalle}"', acciones)
        self.assertNotIn('Revisar evidencia', acciones)
        self.assertNotIn(f'href="{detalle}#revision-evidencia"', acciones)

    def test_ficha_revision_primaria_solo_con_por_verificar_y_foto(self):
        """S2: la revisión conserva sus condiciones; el resto de estados no la repite."""
        self.assertNotIn('Revisar evidencia', self.ficha(self.tubo()))
        self.solicitud.estado = 'por_verificar'
        self.solicitud.save(update_fields=['estado'])
        self.assertIn('Revisar evidencia', self.ficha(self.tubo()))

    def test_fila_compacta_sin_metadatos_repetidos(self):
        """S3: teléfono, junta, área y origen viven solo en la ficha; la fila mantiene contacto y territorio."""
        r = self.tubo()
        fila, ficha = self.fila(r), self.ficha(r)
        for texto in ('+56987654321', 'Junta Composición', 'Área composición', 'Interna municipal'):
            self.assertNotIn(texto, fila)
            self.assertIn(texto, ficha)
        self.assertIn('Vecina composición', fila)
        self.assertIn('Territorio composición', fila)
        # Un solo punto de entrada: el respaldo sin JS queda oculto cuando el
        # JavaScript revela el botón de selección.
        self.assertEqual(fila.count('>Abrir SOL-'), 1)
        self.assertIn('tubo-abrir-fila', fila)
        css = Path('agenda/static/agenda/tubo.css').read_text(encoding='utf-8')
        self.assertIn('.agenda-tubo .seguimiento tr:has(.tubo-select:not([hidden])) .tubo-abrir-fila { display:none; }', css)

    def test_aviso_conciso_en_fila_sin_desplegable_de_regla(self):
        """S4: la fila muestra solo el mensaje del aviso; la ficha ya no repite la regla."""
        r = self.tubo()
        fila, ficha = self.fila(r), self.ficha(r)
        regla = ReglaAlerta.objects.get(tipo='por_vencer')
        self.assertIn('Por vencer', fila)
        self.assertEqual(fila.count('Esta solicitud vence en 2 días'), 1)
        self.assertNotIn(regla.nombre, fila)
        self.assertNotIn('advertencia', fila)
        self.assertNotIn('Regla de alerta', ficha)
        for texto in (regla.nombre, 'advertencia', 'Esta solicitud vence en 2 días', 'hoy a 7 días'):
            self.assertNotIn(texto, ficha)
        # La ventana configurable sigue visible donde corresponde: la leyenda de plazos.
        self.assertIn(f'Hasta {regla.dias_anticipacion} días', r.content.decode())

    def test_aviso_inactivo_sin_mensaje_activo(self):
        """S4: con la regla desactivada la fila muestra 'Aviso desactivado' y sin mensaje."""
        ReglaAlerta.objects.update(activa=False)
        r = self.tubo()
        html = r.content.decode()
        self.assertIn('Aviso desactivado', self.fila(r))
        self.assertIn('Aviso desactivado', self.ficha(r))
        self.assertNotIn('Esta solicitud vence en 2 días', html)

    def test_tarjetas_marcan_alcance_visible(self):
        """S5: En seguimiento queda marcado como filtrado; las otras tres tarjetas como alcance previo a filtros."""
        r = self.tubo()
        tarjetas = self.tarjetas(r)
        self.assertEqual(tarjetas.count('aria-describedby="tubo-alcance-filtrado"'), 1)
        self.assertEqual(tarjetas.count('aria-describedby="tubo-alcance-previo"'), 3)
        self.assertEqual(tarjetas.count('Antes de filtros'), 3)
        self.assertLess(tarjetas.index('En seguimiento'), tarjetas.index('Con filtros'))
        self.assertLess(tarjetas.index('Con filtros'), tarjetas.index('Vencidas'))
        # Los párrafos para lectores conservan identificadores y prefijos originales.
        html = r.content.decode()
        self.assertIn('id="tubo-alcance-filtrado"', html)
        self.assertIn('Resultados con los filtros de seguimiento', html)
        self.assertIn('id="tubo-alcance-previo"', html)
        self.assertIn('Antes de filtrar estado y plazo', html)

    def test_css_compacta_cabecera_filas_y_ficha_desplazable(self):
        """S1/S2/S3: reglas estructurales acotadas; la geometría real se verifica en navegador."""
        css = Path('agenda/static/agenda/tubo.css').read_text(encoding='utf-8')
        self.assertIn('.agenda-tubo .seguimiento td { padding:10px 12px; }', css)
        self.assertIn('.agenda-tubo .seguimiento .tubo-table-top { padding:10px 16px; }', css)
        self.assertIn('font:700 24px/1.15 Georgia,serif', css)
        self.assertIn('.agenda-tubo .tubo-ficha:not([hidden]) { max-height:calc(100vh - 96px); overflow:auto; }', css)
        # Panel lateral despega del toolbar global (~58 px) y botones accesibles.
        self.assertIn('.agenda-tubo .tubo-ficha { padding:24px; position:sticky; top:72px; }', css)
        self.assertIn('.agenda-tubo .btn { display:inline-flex; justify-content:center; align-items:center; padding:8px 12px; border-radius:6px; min-height:44px;', css)
        # Controles mínimos de 44 px y jerarquía previa intactos.
        self.assertIn('min-height:44px', css)
        self.assertIn('.agenda-tubo .tubo-select {', css)
        self.assertIn('.agenda-tubo .tubo-enlace {', css)
        self.assertIn('.agenda-tubo .tubo-detalle time { font-weight:600', css)
        self.assertIn('.agenda-tubo .tubo-detalle tbody tr:hover', css)
        self.assertIn('font-size:12px', css)

    def test_fila_completa_es_punto_de_entrada_con_boton_nativo(self):
        """S6: la fila entera selecciona la ficha; el título se lee como texto, no como botón enmarcado."""
        r = self.tubo()
        html, fila = r.content.decode(), self.fila(r)
        # El control sigue siendo un botón nativo con nombre accesible y foco propio:
        # el clic de fila es una mejora de JavaScript, nunca un div ni un tr clicable.
        self.assertIn('type="button" class="tubo-select"', fila)
        self.assertIn(f'data-ficha="tubo-ficha-{self.solicitud.pk}"', fila)
        self.assertIn('aria-controls="tubo-ficha"', fila)
        self.assertIn('aria-pressed="false"', fila)
        self.assertIn('aria-label="Ver ficha de ', fila)
        self.assertNotIn('<tr tabindex', html)
        self.assertNotIn('<tr role="button"', html)
        self.assertNotIn('<td role="button"', html)
        js = Path('agenda/static/agenda/tubo-mesa.js').read_text(encoding='utf-8')
        # El alcance del clic de fila es el seguimiento y respeta descendientes interactivos.
        self.assertIn("closest('.seguimiento')", js)
        self.assertIn('a, button, input, select, textarea, label, summary, details, form', js)
        self.assertIn('addEventListener(\'click\'', js)
        self.assertIn('scrollTop = 0', js)
        css = Path('agenda/static/agenda/tubo.css').read_text(encoding='utf-8')
        self.assertIn('.agenda-tubo .seguimiento tbody tr:has(.tubo-select:not([hidden])) { cursor:pointer; }', css)
        self.assertIn('.agenda-tubo .seguimiento .tubo-select {', css)
        self.assertIn('.agenda-tubo .seguimiento .tubo-select:focus-visible {', css)
        # El título en texto no conserva el marco de botón del listado histórico.
        self.assertIn('border:0', css.split('.agenda-tubo .seguimiento .tubo-select {', 1)[1].split('}', 1)[0])
        self.assertIn('.agenda-tubo .tubo-select { background:var(--surface);', css)

    def test_resumen_sin_mensaje_de_detalle_ni_regla_de_alerta(self):
        """S7: el mensaje de remisión y la regla de alerta ya no se imprimen."""
        r = self.tubo()
        html, ficha = r.content.decode(), self.ficha(r)
        self.assertNotIn('Los avances y la evidencia se consultan en el detalle autorizado.', html)
        self.assertNotIn('Regla de alerta', html)
        self.assertNotIn('tubo-regla', html)
        # El motor configurable sigue intacto: mensaje breve en la fila y ventana en la leyenda.
        regla = ReglaAlerta.objects.get(tipo='por_vencer')
        self.assertIn('Esta solicitud vence en 2 días', self.fila(r))
        self.assertIn(f'Hasta {regla.dias_anticipacion} días', html)
        # Las acciones autorizadas del resumen no dependían de esos textos.
        self.assertIn('Gestionar solicitud', ficha)
        self.assertIn('Registrar avance', ficha)

    def test_resumen_conserva_visibilidad_por_rol_sin_esos_textos(self):
        """S7: quitar los textos no amplía ni reduce los accesos de cada rol."""
        detalle = reverse('actividades:solicitud_detalle', args=[self.solicitud.pk])
        self.assertIn(f'href="{detalle}"', self.ficha(self.tubo()))
        self.client.force_login(self.funcionario)
        propia = self.ficha(self.tubo())
        self.assertIn('Abrir mi solicitud', propia)
        self.assertNotIn('Gestionar solicitud', propia)
        colega = crear_usuario('colega.composicion@example.test', Rol.FUNCIONARIO,
                                self.delegacion, self.cargo)
        self.client.force_login(colega)
        r = self.tubo()
        ajena = self.ficha(r)
        self.assertIn('Solo consulta del equipo', ajena)
        self.assertNotIn(f'href="{detalle}"', r.content.decode())
        self.assertNotIn('Los avances y la evidencia se consultan en el detalle autorizado.',
                         r.content.decode())

    def test_assets_versionados_tras_el_cambio_de_fila(self):
        """S6/S7: la hoja y el controlador suben de versión para evitar caché obsoleta."""
        html = self.tubo().content.decode()
        self.assertIn('agenda/tubo.css?v=tubo-composicion-4', html)
        self.assertIn('agenda/tubo-mesa.js?v=7', html)

    def test_resumen_apilado_enfocable_sin_cambiar_la_plantilla(self):
        """S2/S3: el marcado servido no cambia; la mejora vuelve enfocable el panel compartido."""
        html = self.tubo().content.decode()
        self.assertEqual(html.count('id="tubo-ficha"'), 1)
        self.assertIn('<aside id="tubo-ficha" class="tubo-ficha" aria-labelledby="tubo-ficha-titulo" hidden>', html)
        self.assertNotIn('tabindex="-1"', html)
        self.assertIn('id="tubo-ficha-cerrar"', html)
        # El histórico conserva el mismo panel, sin reparentado ni panel duplicado.
        historico = self.tubo(seccion='realizadas').content.decode()
        self.assertEqual(historico.count('id="tubo-ficha"'), 1)
        self.assertIn('<aside id="tubo-ficha" class="tubo-ficha" aria-labelledby="tubo-ficha-titulo" hidden>', historico)
        self.assertNotIn('tabindex="-1"', historico)
        self.assertIn('id="tubo-ficha-cerrar"', historico)
        js = Path('agenda/static/agenda/tubo-mesa.js').read_text(encoding='utf-8')
        self.assertIn("panel.setAttribute('tabindex', '-1')", js)

    def test_controlador_revela_el_resumen_apilado_bajo_la_cabecera_medida(self):
        """S2/S3: la vista apilada lleva el resumen a la vista; el escritorio no cambia."""
        js = Path('agenda/static/agenda/tubo-mesa.js').read_text(encoding='utf-8')
        self.assertIn("const APILADA = '(max-width: 1150px)'", js)
        self.assertIn('if (!vistaApilada()) return;', js)
        self.assertIn("document.querySelector('.delegado-header')", js)
        self.assertIn('getBoundingClientRect', js)
        self.assertIn("window.scrollBy({ top: Math.round(caja.top - limite), left: 0, behavior: 'auto' })", js)
        self.assertIn('objetivo.focus({ preventScroll: true })', js)
        self.assertIn('evento.detail === 0', js)
        # La cabecera se mide en el momento: no se codifica 101 px ni 57 px.
        self.assertNotIn('101', js)
        self.assertNotIn('57', js)
        self.assertNotIn('rootheader', js)
        # El alcance del clic de fila sigue acotado al seguimiento.
        self.assertIn("closest('.seguimiento')", js)
