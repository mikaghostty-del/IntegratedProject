from datetime import date

from django.test import TestCase
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol
from indicadores.models import Periodo


class PeriodosConsultaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user(
            email='periodos@example.com', password='Clave123!',
            first_name='Ana', last_name='Perez', rol=Rol.ADMINISTRADOR)
        cls.actual = Periodo.objects.create(
            nombre='Gestión actual', fecha_inicio=date(2026, 1, 1),
            fecha_fin=date(2026, 6, 30), abierto=True)
        cls.anterior = Periodo.objects.create(
            nombre='Gestión anterior', fecha_inicio=date(2025, 1, 1),
            fecha_fin=date(2025, 6, 30), abierto=False)
        cls.futuro = Periodo.objects.create(
            nombre='Próximo semestre', fecha_inicio=date(2026, 7, 1),
            fecha_fin=date(2026, 12, 31), abierto=False)

    def setUp(self):
        self.client.force_login(self.admin)
        self.url = reverse('indicadores:periodos')

    def visibles(self, **filtros):
        respuesta = self.client.get(self.url, filtros)
        self.assertEqual(respuesta.status_code, 200)
        return [p.pk for p in respuesta.context['periodos']]

    def estado_publico(self):
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 200)
        return [(p.pk, p.nombre, p.fecha_inicio, p.fecha_fin, p.abierto)
                for p in respuesta.context['periodos']]

    def test_busqueda_por_nombre_y_estado_combinados(self):
        self.assertEqual(self.visibles(q='  GESTI  '), [self.actual.pk, self.anterior.pk])
        self.assertEqual(self.visibles(estado='abierto'), [self.actual.pk])
        self.assertEqual(self.visibles(estado='cerrado'), [self.futuro.pk, self.anterior.pk])
        self.assertEqual(self.visibles(q='gestión', estado='cerrado'), [self.anterior.pk])
        self.assertEqual(self.visibles(q='sin coincidencias'), [])
        self.assertEqual(self.visibles(estado='otro'), self.visibles())
        respuesta = self.client.get(self.url, {'q': 'gestión', 'estado': 'cerrado'})
        self.assertContains(respuesta, 'value="gestión"')
        self.assertContains(respuesta, 'value="cerrado" selected')
        self.assertContains(respuesta, f'href="{self.url}"')
        self.assertContains(respuesta, 'Limpiar')

    def test_renombrar_solo_cambia_nombre_incluso_con_campos_inyectados(self):
        antes = self.estado_publico()
        respuesta = self.client.post(self.url, {
            'accion': 'renombrar', 'periodo': self.actual.pk, 'nombre': '  Semestre vigente  ',
            'fecha_inicio': '2030-01-01', 'fecha_fin': '2030-12-31', 'abierto': ''}, follow=True)
        self.assertRedirects(respuesta, self.url)
        self.assertContains(respuesta, 'Nombre del período actualizado.')
        esperado = [(pk, 'Semestre vigente' if pk == self.actual.pk else nombre, inicio, fin, abierto)
                    for pk, nombre, inicio, fin, abierto in antes]
        self.assertEqual(self.estado_publico(), esperado)

    def test_nombre_invalido_no_cambia_datos_ni_cantidad(self):
        for nombre in ('   ', 'x' * 61):
            with self.subTest(nombre=nombre):
                antes = self.estado_publico()
                respuesta = self.client.post(self.url, {
                    'accion': 'renombrar', 'periodo': self.actual.pk, 'nombre': nombre})
                self.assertContains(respuesta, 'No se guardó:', status_code=400)
                self.assertEqual(self.estado_publico(), antes)

    def test_referencia_invalida_no_cambia_datos(self):
        for identificador in ('no-numérico', '99999', ''):
            with self.subTest(identificador=identificador):
                antes = self.estado_publico()
                respuesta = self.client.post(self.url, {
                    'accion': 'renombrar', 'periodo': identificador, 'nombre': 'Cambio'})
                self.assertContains(respuesta, 'Seleccione un período válido.', status_code=400)
                self.assertEqual(self.estado_publico(), antes)

    def test_renombrar_conserva_filtros(self):
        respuesta = self.client.post(self.url + '?q=gesti%C3%B3n&estado=cerrado', {
            'accion': 'renombrar', 'periodo': self.anterior.pk, 'nombre': 'Gestión histórica'})
        self.assertRedirects(respuesta, self.url + '?q=gesti%C3%B3n&estado=cerrado')
        self.assertEqual(self.visibles(q='histórica', estado='cerrado'), [self.anterior.pk])

    def test_interfaz_explica_fechas_y_ofrece_renombrar(self):
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, 'Las fechas de períodos existentes no se editan')
        self.assertContains(respuesta, 'value="renombrar"', count=3)
        self.assertContains(respuesta, 'Guardar nombre', count=3)

    def test_crear_abrir_cerrar_siguen_disponibles(self):
        self.assertEqual(self.client.post(self.url, {
            'accion': 'crear', 'nombre': 'Año siguiente',
            'fecha_inicio': '2027-01-01', 'fecha_fin': '2027-06-30'}).status_code, 302)
        self.assertEqual(len(self.estado_publico()), 4)
        self.assertEqual(self.client.post(self.url, {
            'accion': 'cerrar', 'periodo': self.actual.pk}).status_code, 302)
        self.assertEqual(self.client.post(self.url, {
            'accion': 'abrir', 'periodo': self.futuro.pk}).status_code, 302)
        abiertos = [fila[0] for fila in self.estado_publico() if fila[4]]
        self.assertEqual(abiertos, [self.futuro.pk])
