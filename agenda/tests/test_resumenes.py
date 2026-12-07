"""Resúmenes nominales: contrato público de las dos pantallas globales."""
import re
from datetime import date

from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from actividades.models import Actividad
from actividades.tests.base import BaseActividades, crear_asignacion, crear_usuario, imagen_png
from cuentas.validadores import Rol
from indicadores.models import Periodo
from organizacion.felicitaciones_reclamos import crear
from . import test_portal as pruebas_base


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class ResumenTests(BaseActividades):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.funcionario.first_name = 'PropioCentinela'
        cls.funcionario.save()
        cls.par = crear_usuario('par@example.com', Rol.FUNCIONARIO, cls.delegacion, cls.cargo)
        cls.par.first_name = 'ColegaCentinela'
        cls.par.save()
        cls.ajeno = crear_usuario('ajeno@example.com', Rol.FUNCIONARIO, cls.otra_delegacion, cls.cargo)
        from indicadores.models import MetaItem
        MetaItem.objects.create(item=cls.item, periodo=cls.periodo, objetivo=4, peso=100)
        # Cada persona necesita su propia asignación para que sus registros aporten.
        crear_asignacion(cls.funcionario, cls.item, objetivo=4)
        crear_asignacion(cls.par, cls.item, objetivo=4)
    setUp = pruebas_base.PortalTests.setUp
    abrir = pruebas_base.PortalTests.abrir
    estado_dominio = pruebas_base.PortalTests.estado_dominio

    def detalle(self):
        return f'/agenda/delegaciones/{self.delegacion.pk}/'

    def test_conteos_personales_y_cargo_compartido(self):
        self.evidencia.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.propia, self.delegado)
        self.evidencia_colega.rechazar(self.delegado, 'Revisar')
        self.crear_evidencia(self.crear_actividad())
        from organizacion.models import Cargo
        homonimo = Cargo.objects.create(nombre=self.cargo.nombre)
        persona_homonima = crear_usuario('homonimo@example.com', Rol.FUNCIONARIO, self.delegacion, homonimo)
        respuesta = self.abrir(self.coordinador, self.detalle())
        self.assertContains(respuesta, 'Cumplimiento del cargo')
        self.assertContains(respuesta, 'PropioCentinela')
        self.assertContains(respuesta, 'ColegaCentinela')
        filas = re.findall(r'<tr data-persona="(\d+)">(.*?)</tr>', respuesta.content.decode(), re.S)
        datos = {int(pk): re.findall(r'<td>(.*?)</td>', fila, re.S) for pk, fila in filas}
        for fila in datos.values():
            self.assertEqual(len(fila), 9)
        self.assertEqual(datos[self.funcionario.pk][2], '25%')
        self.assertEqual(datos[self.funcionario.pk][4:], ['3', '1', '1', '0', '1'])
        # La compañera conserva su propia base: su única evidencia fue rechazada.
        self.assertEqual(datos[self.par.pk][2], '0%')
        self.assertEqual(datos[self.par.pk][4:], ['1', '0', '0', '1', '0'])
        self.assertEqual(datos[persona_homonima.pk][2], '0%')
        self.assertEqual(datos[persona_homonima.pk][4:], ['0', '0', '0', '0', '0'])
        for fila in datos.values():
            self.assertEqual(int(fila[4]), sum(map(int, fila[5:])))
        self.par.is_active = False
        self.par.save(update_fields=['is_active'])
        respuesta = self.abrir(self.coordinador, self.detalle())
        self.assertNotContains(respuesta, 'ColegaCentinela')
        self.assertContains(respuesta, '<p><strong>3</strong> actividades</p>', html=True)

    def test_cargo_y_delegacion_promedian_resultados_individuales(self):
        """S1 y S4: el cargo y la delegación promedian lo que aporta cada persona."""
        self.evidencia.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.propia, self.delegado)
        detalle = self.abrir(self.coordinador, self.detalle())
        filas = re.findall(r'<tr data-persona="(\d+)">(.*?)</tr>', detalle.content.decode(), re.S)
        datos = {int(pk): re.findall(r'<td>(.*?)</td>', fila, re.S) for pk, fila in filas}
        self.assertEqual(datos[self.funcionario.pk][2], '25%')  # 1 de 4 propia
        self.assertEqual(datos[self.par.pk][2], '0%')  # sin avance propio
        # (25 + 0) / 2 = 12,5 → 13 %: la tarjeta de cargo y la de delegación, no 25 %.
        self.assertContains(detalle, '<span class="sem r">13%</span>', html=True, count=2)
        self.assertContains(detalle, f'<h3>{self.cargo.nombre}</h3>')
        global_ = self.abrir(self.coordinador, '/agenda/delegaciones/', {'periodo': self.periodo.pk})
        self.assertContains(global_, '<span class="sem r">13%</span>', html=True)

    def test_persona_sin_asignacion_aporta_cero_al_resumen(self):
        """S1 y S4: sin asignación propia no hay aporte; la planilla no reemplaza la meta."""
        sin_meta = crear_usuario('sin.meta@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        self.evidencia.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.propia, self.delegado)
        evidencia_sin_meta = self.crear_evidencia(self.crear_actividad(funcionario=sin_meta))
        evidencia_sin_meta.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(evidencia_sin_meta.actividad, self.delegado)
        detalle = self.abrir(self.coordinador, self.detalle())
        filas = re.findall(r'<tr data-persona="(\d+)">(.*?)</tr>', detalle.content.decode(), re.S)
        datos = {int(pk): re.findall(r'<td>(.*?)</td>', fila, re.S) for pk, fila in filas}
        self.assertEqual(datos[self.funcionario.pk][2], '25%')
        self.assertEqual(datos[self.par.pk][2], '0%')
        self.assertEqual(datos[sin_meta.pk][2], '0%')
        # (25 + 0 + 0) / 3 = 8,33 → 8 % en la tarjeta de cargo y la de delegación.
        self.assertContains(detalle, '<span class="sem r">8%</span>', html=True, count=2)
        # Los registros aprobados de quien no tiene meta propia siguen guardados.
        self.assertEqual(Actividad.objects.filter(
            funcionario=sin_meta, evidencia__estado='aprobada').count(), 1)

    def test_fila_global_agrega_resultado_individual_sin_cambiar_el_cargo(self):
        """S6 y S8: la fila nominal global suma el ajuste propio sobre la base personal."""
        self.evidencia.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.propia, self.delegado)
        self.evidencia_colega.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.colega, self.delegado)
        crear(self.delegado, {
            'tipo': 'felicitacion', 'fecha': date(2026, 10, 20), 'asunto': 'Felicitación',
            'descripcion': 'Detalle', 'procedencia': 'Vecino',
            'funcionario': str(self.funcionario.pk),
        }, imagen_png('respaldo.png'))
        respuesta = self.abrir(self.coordinador, self.detalle())
        self.assertContains(respuesta, 'Resultado individual')
        filas = re.findall(r'<tr data-persona="(\d+)">(.*?)</tr>', respuesta.content.decode(), re.S)
        datos = {int(pk): re.findall(r'<td>(.*?)</td>', fila, re.S) for pk, fila in filas}
        # Cada persona aporta lo suyo: una aprobada de cuatro exige 25 % para ambas.
        self.assertEqual(datos[self.funcionario.pk][2].strip(), '25%')
        self.assertEqual(datos[self.par.pk][2].strip(), '25%')
        # El resultado individual solo cambia para quien tiene el registro.
        self.assertIn('35%', datos[self.funcionario.pk][3])
        self.assertIn('base 25%', datos[self.funcionario.pk][3])
        self.assertIn('ajuste 10 puntos', datos[self.funcionario.pk][3])
        self.assertIn('25%', datos[self.par.pk][3])
        self.assertIn('ajuste 0 puntos', datos[self.par.pk][3])
        # Las tarjetas de cargo y delegación promedian resultados individuales: 25 %.
        self.assertContains(respuesta, '<span class="sem r">25%</span>', html=True)

    def test_orden_publico_y_validacion(self):
        self.evidencia.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(self.propia, self.delegado)
        self.evidencia_colega.rechazar(self.delegado, 'Revisar')
        self.crear_evidencia(self.crear_actividad())
        # Una aprobada propia de la compañera deja un empate real de cumplimiento (25 %).
        evidencia_par = self.crear_evidencia(self.crear_actividad(funcionario=self.par))
        evidencia_par.aprobar(self.delegado)
        pruebas_base.confirmar_puntaje(evidencia_par.actividad, self.delegado)
        campos = [('nombre', 'Nombre'), ('cargo', 'Cargo'), ('cumplimiento_cargo', 'Cumplimiento del cargo'),
                  ('total', 'Actividades'), ('aprobadas', 'Aprobadas'), ('pendientes', 'En revisión'),
                  ('rechazadas', 'Rechazadas'), ('sin_evidencia', 'Sin evidencia')]
        for ruta, opciones, atributo in [(self.detalle(), campos, 'persona'),
                ('/agenda/delegaciones/', [(x, x) for x in ['nombre', 'cumplimiento', 'funcionarios', 'total', 'pendientes']], 'delegacion')]:
            for campo, _ in opciones:
                for direccion in ['asc', 'desc']:
                    respuesta = self.abrir(self.coordinador, ruta, {'orden': campo, 'direccion': direccion, 'periodo': self.periodo.pk})
                    self.assertEqual(respuesta.status_code, 200)
                    self.assertContains(respuesta, f'value="{campo}" selected')
                    self.assertContains(respuesta, f'value="{direccion}" selected')
                    self.assertContains(respuesta, f'value="{self.periodo.pk}" selected')
                    ids = re.findall(fr'data-{atributo}="(\d+)"', respuesta.content.decode())
                    self.assertEqual(len(ids), len(set(ids)))
                    if atributo == 'persona':
                        valores = {
                            'nombre': {self.funcionario.pk: 'propiocentinela', self.par.pk: 'colegacentinela'},
                            'cargo': {self.funcionario.pk: self.cargo.nombre, self.par.pk: self.cargo.nombre},
                            'cumplimiento_cargo': {self.funcionario.pk: 25, self.par.pk: 25},
                            'total': {self.funcionario.pk: 3, self.par.pk: 2},
                            'aprobadas': {self.funcionario.pk: 1, self.par.pk: 1},
                            'pendientes': {self.funcionario.pk: 1, self.par.pk: 0},
                            'rechazadas': {self.funcionario.pk: 0, self.par.pk: 1},
                            'sin_evidencia': {self.funcionario.pk: 1, self.par.pk: 0},
                        }[campo]
                    else:
                        valores = {
                            'nombre': {self.delegacion.pk: self.delegacion.nombre.casefold(), self.otra_delegacion.pk: self.otra_delegacion.nombre.casefold()},
                            'cumplimiento': {self.delegacion.pk: 25, self.otra_delegacion.pk: 0},
                            'funcionarios': {self.delegacion.pk: 2, self.otra_delegacion.pk: 1},
                            'total': {self.delegacion.pk: 5, self.otra_delegacion.pk: 1},
                            'pendientes': {self.delegacion.pk: 1, self.otra_delegacion.pk: 1},
                        }[campo]
                    esperado = sorted(sorted(valores), key=valores.get, reverse=direccion == 'desc')
                    self.assertEqual(list(map(int, ids)), esperado)
            antes = self.estado_dominio()
            for parametros in [{'orden': 'email'}, {'direccion': 'DROP'}, {'orden': '-nombre'}]:
                self.assertEqual(self.abrir(self.coordinador, ruta, parametros).status_code, 400)
            self.assertEqual(antes, self.estado_dominio())
        # Empate numérico: PK ascendente incluso cuando se pide descendente.
        for direccion in ['asc', 'desc']:
            respuesta = self.abrir(self.coordinador, self.detalle(), {'orden': 'cumplimiento_cargo', 'direccion': direccion})
            ids = list(map(int, re.findall(r'data-persona="(\d+)"', respuesta.content.decode())))
            self.assertEqual(ids, sorted([self.funcionario.pk, self.par.pk]))
        respuesta = self.abrir(self.coordinador, self.detalle())
        self.assertLess(respuesta.content.index(b'ColegaCentinela'), respuesta.content.index(b'PropioCentinela'))

    def test_periodo_vacio_y_equipo_vacio(self):
        # Crear por la vía canónica mientras está abierto, y luego cerrarlo.
        anterior = Periodo.objects.create(nombre='Anterior', fecha_inicio=date(2026, 7, 1),
                                         fecha_fin=date(2026, 9, 30), abierto=True)
        self.crear_actividad(fecha=date(2026, 9, 30))
        Periodo.objects.filter(pk=anterior.pk).update(abierto=False)
        respuesta = self.abrir(self.coordinador, self.detalle(), {'periodo': self.periodo.pk})
        self.assertContains(respuesta, '<p><strong>3</strong> actividades</p>', html=True)
        respuesta = self.abrir(self.coordinador, self.detalle(), {'periodo': anterior.pk})
        self.assertContains(respuesta, '<p><strong>1</strong> actividades</p>', html=True)
        Periodo.objects.update(abierto=False)
        respuesta = self.abrir(self.coordinador, self.detalle())
        self.assertContains(respuesta, 'No hay un período abierto')
        self.assertContains(respuesta, 'Sin actividades')
        self.assertContains(respuesta, '<p><strong>0</strong> actividades</p>', html=True)
        respuesta = self.abrir(self.coordinador, self.detalle(), {'periodo': self.periodo.pk})
        self.assertContains(respuesta, '<p><strong>3</strong> actividades</p>', html=True)
        for persona in [self.funcionario, self.par]:
            persona.is_active = False
            persona.save(update_fields=['is_active'])
        self.assertContains(self.abrir(self.coordinador, self.detalle()), 'Sin personal activo')

    def test_consultas_constantes(self):
        self.client.force_login(self.coordinador)
        rutas = ['/agenda/delegaciones/', self.detalle()]
        iniciales = []
        for ruta in rutas:
            with CaptureQueriesContext(connection) as consultas:
                self.assertEqual(self.client.get(ruta).status_code, 200)
            iniciales.append(len(consultas))
        for indice in range(8):
            crear_usuario(f'resumen{indice}@example.com', Rol.FUNCIONARIO, self.delegacion, self.cargo)
        for ruta, inicial in zip(rutas, iniciales):
            with CaptureQueriesContext(connection) as consultas:
                self.assertEqual(self.client.get(ruta).status_code, 200)
            self.assertLessEqual(len(consultas), inicial)
