"""Filtros de solicitudes: contrato HTTP y frontera de lectura."""
from django.urls import reverse
from actividades.tests.base import BaseActividades, HOY, crear_usuario
from cuentas.validadores import Rol
from actividades.models import Solicitud


class FiltrosMunicipales(BaseActividades):
    def setUp(self):
        self.client.force_login(self.delegado)
        self.ajeno = crear_usuario('municipal.ajeno@example.com', Rol.FUNCIONARIO,
                                   self.otra_delegacion, self.cargo)

    def crear(self, **extras):
        datos = dict(funcionario=self.funcionario, creador=self.delegado, item=self.item,
                     descripcion='Reparar plaza', contacto='Contacto local', fecha_limite=HOY,
                     territorio='Sector norte', area_persona='Equipo obras', origen='interna_municipal')
        datos.update(extras)
        return Solicitud.objects.create(**datos)

    def get(self, **params):
        return self.client.get(reverse('agenda:tubo'), params)

    def test_filtros_combinados_y_busqueda(self):
        fila = self.crear()
        self.crear(territorio='Sur', estado='pendiente')
        for texto in ('Reparar', 'Contacto local', fila.codigo):
            respuesta = self.get(cargo=self.cargo.pk, solicitud_estado='ingresado',
                                 solicitud_busqueda=texto, solicitud_territorio='norte',
                                 solicitud_area='obras', solicitud_origen='interna_municipal',
                                 solicitud_funcionario=self.funcionario.pk)
            self.assertEqual(respuesta.status_code, 200)
            self.assertEqual(respuesta.context['seguimiento']['total'], 1)
        self.assertEqual(self.get(solicitud_origen='externa_comunidad').context['seguimiento']['total'], 0)

    def test_opciones_aislamiento_y_rechazo_sin_escrituras(self):
        fila = self.crear()
        self.crear(funcionario=self.ajeno, item=self.item_otra_delegacion,
                   territorio='Territorio privado', area_persona='Persona privada')
        respuesta = self.get()
        opciones = respuesta.context['seguimiento']['funcionarios']
        self.assertEqual([p.pk for p in opciones], [self.funcionario.pk])
        for params in ({'solicitud_funcionario': self.ajeno.pk},
                       {'solicitud_funcionario': 'abc'}, {'solicitud_origen': 'otro'}):
            self.assertEqual(self.get(**params).status_code, 400)
        fila.refresh_from_db()
        self.assertEqual(fila.revision, 1)
        self.assertEqual(Solicitud.objects.count(), 2)
        self.client.force_login(self.funcionario)
        self.assertEqual(self.get().context['seguimiento']['total'], 1)
        self.client.force_login(self.delegado_ajeno)
        self.assertEqual(self.client.get(reverse('actividades:solicitud_detalle', args=[fila.pk])).status_code, 404)

    def test_paginacion_conserva_filtros_y_globales_no_identifican(self):
        for _ in range(21):
            self.crear()
        respuesta = self.get(solicitud_territorio='norte', solicitud_busqueda='plaza')
        self.assertEqual(respuesta.context['seguimiento']['total'], 21)
        self.assertContains(respuesta, 'solicitud_pagina=2')
        self.assertContains(respuesta, 'solicitud_territorio=norte')
        self.assertEqual(self.get(solicitud_pagina=2).context['seguimiento']['pagina'].number, 2)
        for usuario in (self.coordinador, self.administrador):
            self.client.force_login(usuario)
            respuesta = self.get()
            for texto in ('Sector norte', 'Equipo obras', 'Contacto local'):
                self.assertNotContains(respuesta, texto)
            self.assertNotIn('funcionarios', respuesta.context['seguimiento'])
            self.assertNotIn('pagina', respuesta.context['seguimiento'])
            self.assertEqual(respuesta.context['seguimiento']['realizadas'], 0)
