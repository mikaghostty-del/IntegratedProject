"""El Tubo: «Mis compromisos» (S23) — naveacitación, alcance, ficha y retiro."""
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, override_settings
from django.urls import reverse

from actividades.models import Solicitud
from actividades.solicitudes import MovimientoSolicitud
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class MisCompromisosTests(BaseActividades):
    """Contratos públicos del compromiso en El Tubo: S23b (pestañas), S23c
    (pestaña «Mis compromisos» con alcance por rol), S23d (retiro POST con
    auditoría y visibilidad) y S24 (campos acordes a un compromiso)."""

    def setUp(self):
        self.enterContext(patch('django.utils.timezone.localdate', return_value=HOY))
        self.companero = crear_usuario('companero.tubo@example.test', Rol.FUNCIONARIO,
                                       self.delegacion, self.cargo)
        self.foraneo = crear_usuario('foraneo.tubo@example.test', Rol.FUNCIONARIO,
                                     self.otra_delegacion, self.cargo)
        self.compromiso = self.crear_compromiso(descripcion='Compromiso propio del funcionario',
                                                organizacion_nombre='Junta Vecinal Central')
        self.de_companero = self.crear_compromiso(funcionario=self.companero,
                                                  descripcion='Compromiso del compañero')
        self.ajeno = self.crear_compromiso(funcionario=self.foraneo, item=self.item_otra_delegacion,
                                           descripcion='Compromiso de otra delegación')
        self.client.force_login(self.funcionario)

    def crear_compromiso(self, funcionario=None, item=None, estado='ingresado', **cambios):
        """Solicitud compromiso (dato ficticio) sin pasar por validaciones de alto."""
        dueno = funcionario or self.funcionario
        datos = dict(funcionario=dueno, creador=dueno, item=item or self.item,
                     descripcion='Compromiso de prueba', contacto='Vecina comprometida',
                     telefono='+56912345678', fecha_limite=HOY + timedelta(days=3),
                     estado=estado)
        datos.update(cambios)
        return Solicitud.objects.create(**datos)

    def compromisos(self, **params):
        return self.client.get(reverse('agenda:tubo'), {'seccion': 'compromisos', **params})

    def tubo(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def ficha(self, respuesta, pk, plantilla='tubo-compromiso-ficha'):
        html = respuesta.content.decode()
        self.assertIn(f'<template id="{plantilla}-{pk}">', html)
        return html.split(f'<template id="{plantilla}-{pk}">')[1].split('</template>')[0]

    # ------------------------------------------------- S23b: pestañas visibles

    def test_las_pestanas_de_actividades_se_retiran_de_la_navegacion(self):
        """S23b: la navegación ya no ofrece «Actividades publicadas» ni «Mis actividades»."""
        respuesta = self.tubo()
        for texto in ('>Actividades publicadas</a>',
                      'href="?seccion=realizadas"', 'href="?seccion=mis"'):
            self.assertNotContains(respuesta, texto)
        # El acceso lateral del sitio conserva «Mis actividades»; solo la
        # pestaña del Tubo desaparece (cubierto por los href de sección).
        self.assertContains(respuesta, 'href="?seccion=tubo"')
        self.assertContains(respuesta, 'href="?seccion=compromisos"')
        self.assertContains(respuesta, 'aria-label="Sección de trabajo"')

    def test_secciones_mantenidas_sigue_sirviendo_por_url(self):
        """S23b: sin pestañas, las secciones internas responden igual por GET."""
        realizadas = self.client.get(reverse('agenda:tubo'), {'seccion': 'realizadas'})
        propia = self.client.get(reverse('agenda:tubo'), {'seccion': 'mis'})
        self.assertEqual(realizadas.status_code, 200)
        self.assertEqual(propia.status_code, 200)
        for respuesta in (realizadas, propia):
            self.assertNotContains(respuesta, 'href="?seccion=realizadas"')
            self.assertNotContains(respuesta, 'href="?seccion=mis"')

    # ---------------------------------------------- S23c: «Mis compromisos»

    def test_mis_compromisos_lista_filas_con_datos_y_estado(self):
        """S23c: el funcionario ve sus compromisos al estilo del Tubo, con ficha."""
        respuesta = self.compromisos()
        self.assertContains(respuesta, 'Mis compromisos')
        self.assertContains(respuesta, 'Compromiso propio del funcionario')
        self.assertContains(respuesta, f'tubo-estado operativo-{self.compromiso.estado}')
        self.assertContains(respuesta, 'data-ficha="tubo-compromiso-ficha-')
        self.assertNotContains(respuesta, 'Compromiso del compañero')
        self.assertNotContains(respuesta, 'Compromiso de otra delegación')

    def test_alcance_de_mis_compromisos_por_rol(self):
        """S23c: delegado ve su delegación; coordinador y administrador, todas."""
        self.client.force_login(self.delegado)
        contenido = self.compromisos().content.decode()
        self.assertIn('Compromiso propio del funcionario', contenido)
        self.assertIn('Compromiso del compañero', contenido)
        self.assertNotIn('Compromiso de otra delegación', contenido)
        self.client.force_login(self.delegado_ajeno)
        ajeno = self.compromisos().content.decode()
        # Alcance propio: la de su delegación, no la otra.
        self.assertNotIn('Compromiso propio del funcionario', ajeno)
        self.assertNotIn('Compromiso del compañero', ajeno)
        self.assertIn('Compromiso de otra delegación', ajeno)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            global_ = self.compromisos().content.decode()
            for texto in ('Compromiso propio del funcionario', 'Compromiso del compañero',
                          'Compromiso de otra delegación'):
                self.assertIn(texto, global_)

    def test_compromisos_filtrados_por_funcionario_del_detalle(self):
        """L26b: el botón Compromisos del detalle llega prefiltrado por persona.

        Un delegado abre el detalle de una persona y entra a Mis compromisos
        con el filtro del funcionario activo: solo los compromisos de esa
        persona.
        """
        self.client.force_login(self.delegado)
        respuesta = self.compromisos(funcionario=self.funcionario.pk)
        self.assertEqual(respuesta.status_code, 200)
        contenido = respuesta.content.decode()
        self.assertIn('Compromiso propio del funcionario', contenido)
        self.assertNotIn('Compromiso del compañero', contenido)
        self.assertNotIn('Compromiso de otra delegación', contenido)

    def test_compromisos_invalidos_no_procesan_paginas_fuera_del_si_acceso(self):
        """La sección de compromisos rechaza paginación malformada sin escribir."""
        # Sin filtros privados ni paginación rota: una página malformada responde
        # 400 y no toca registros.
        self.assertEqual(self.compromisos(compromiso_pagina='no').status_code, 400)
        self.assertEqual(Solicitud.objects.count(), 3)

    # ------------------------------------------------- S24: campos del compromiso

    def test_la_ficha_del_compromiso_muestra_campos_acordes(self):
        """S24: fecha límite, ítem, contacto, teléfono, organización y estado."""
        respuesta = self.compromisos()
        ficha = self.ficha(respuesta, self.compromiso.pk)
        for texto in ('Fecha límite', '15-10-2026'.replace('15-10-2026', (HOY + timedelta(days=3)).strftime('%d-%m-%Y')),
                      self.compromiso.item.nombre, 'Vecina comprometida', '+56912345678',
                      'Junta Vecinal Central', 'Ingresado'):
            self.assertIn(texto, ficha)
        self.assertNotIn('Fecha registrada', ficha)

    # --------------------------------------------- S23d: «Retirar del Tubo»

    def test_retiro_marca_estado_con_auditoria_y_es_idempotente(self):
        """S23d: POST del dueño marca retiro visible y registra el cambio de estado."""
        url = reverse('agenda:retirar_compromiso', args=[self.compromiso.pk])
        respuesta = self.client.post(url)
        self.assertRedirects(respuesta, f"{reverse('agenda:tubo')}?seccion=compromisos")
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, Solicitud.Estado.RETIRADO)
        movimiento = MovimientoSolicitud.objects.get(solicitud=self.compromiso,
                                                     actor=self.funcionario)
        self.assertIn('Ingresado', movimiento.detalle)
        self.assertIn('Retirado', movimiento.detalle)
        # Repetir el POST no crea otro movimiento ni cambia el estado.
        self.client.post(url)
        self.compromiso.refresh_from_db()
        self.assertEqual(MovimientoSolicitud.objects.filter(solicitud=self.compromiso).count(), 1)

    def test_retirado_sale_del_tubo_publico_y_queda_en_mis_compromisos(self):
        """S23d: el retirado desaparece del Tubo público y solo sigue en Mis compromisos."""
        url = reverse('agenda:retirar_compromiso', args=[self.compromiso.pk])
        self.assertContains(self.tubo(), 'Compromiso propio del funcionario')
        self.client.post(url)
        self.assertNotContains(self.tubo(), 'Compromiso propio del funcionario')
        resto = self.compromisos().content.decode()
        self.assertIn('Compromiso propio del funcionario', resto)
        self.assertIn('Retirado', resto)
        self.assertNotIn('Retirado', self.tubo().content.decode())
        # Y sin pestaña de estados retirados en el seguimiento público.
        self.assertNotIn('<option value="retirado">', self.tubo().content.decode())

    def test_el_retiro_exige_dueno_o_roles_superiores(self):
        """S23d: solo el dueño, su Delegado o los roles globales pueden retirar."""
        colaborador = reverse('agenda:retirar_compromiso', args=[self.de_companero.pk])
        # Funcionario no dueño: fuera de su alcance, 404 sin escrituras.
        self.assertEqual(self.client.post(colaborador).status_code, 404)
        self.assertEqual(self.de_companero.estado, 'ingresado')
        # Delegado de la delegación sí retira el compromiso del compañero.
        self.client.force_login(self.delegado)
        self.assertRedirects(self.client.post(colaborador),
                             f"{reverse('agenda:tubo')}?seccion=compromisos")
        self.de_companero.refresh_from_db()
        self.assertEqual(self.de_companero.estado, Solicitud.Estado.RETIRADO)
        # Delegado de otra delegación no alcanza los compromisos de la delegación A.
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.post(colaborador).status_code, 404)
        # Coordinador y administrador retiran compromisos de cualquier delegación.
        extraño = reverse('agenda:retirar_compromiso', args=[self.ajeno.pk])
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            self.assertEqual(self.client.post(extraño).status_code, 302)
        self.ajeno.refresh_from_db()
        self.assertEqual(self.ajeno.estado, Solicitud.Estado.RETIRADO)

    def test_el_retiro_exige_post_y_csrf(self):
        """S23d: GET responde 405 y el POST sin CSRF no cambia estado ni historial."""
        url = reverse('agenda:retirar_compromiso', args=[self.compromiso.pk])
        self.assertEqual(self.client.get(url).status_code, 405)
        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.funcionario)
        self.assertEqual(cliente.post(url).status_code, 403)
        self.compromiso.refresh_from_db()
        self.assertEqual(self.compromiso.estado, 'ingresado')
        self.assertFalse(MovimientoSolicitud.objects.exists())

    def test_un_compromiso_realizado_no_se_retira(self):
        """S23d: el realizado mantiene su estado y la restricción de base no se rompe."""
        actividad = self.crear_actividad()
        cerrado = self.crear_compromiso(estado='realizado', actividad=actividad)
        respuesta = self.client.post(reverse('agenda:retirar_compromiso', args=[cerrado.pk]))
        self.assertEqual(respuesta.status_code, 302)
        cerrado.refresh_from_db()
        self.assertEqual(cerrado.estado, 'realizado')
        self.assertFalse(MovimientoSolicitud.objects.exists())
