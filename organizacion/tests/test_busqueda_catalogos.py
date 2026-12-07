"""Búsqueda de catálogos a través de sus listados HTTP."""
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.models import Usuario
from cuentas.validadores import Rol
from organizacion.models import Cargo, Delegacion


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class BusquedaCatalogosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.norte = Delegacion.objects.create(nombre='Norte')
        cls.sur = Delegacion.objects.create(nombre='Sur', activa=False)
        cls.analista = Cargo.objects.create(nombre='Analista', descripcion='Informes')
        cls.tecnico = Cargo.objects.create(nombre='Técnico', descripcion='Soporte', activo=False)
        cls.admin = Usuario.objects.create_user(email='admin@example.com', password='Clave!Prueba873',
            first_name='Ana', last_name='Prueba', rol=Rol.ADMINISTRADOR)
        for indice, rol, activo in [(1, Rol.FUNCIONARIO, True), (2, Rol.FUNCIONARIO, False),
                                    (3, Rol.DELEGADO, True), (4, Rol.COORDINADOR, True),
                                    (5, Rol.ADMINISTRADOR, True)]:
            Usuario.objects.create_user(email=f'usuario{indice}@example.com', password='Clave!Prueba873',
                first_name='Ana', last_name='Prueba', rol=rol, delegacion=cls.norte,
                cargo=cls.analista, is_active=activo)

    def setUp(self):
        self.client.force_login(self.admin)

    def snapshot(self):
        return tuple(list(modelo.objects.order_by('pk').values()) for modelo in (Delegacion, Cargo, Usuario))

    def comprobar(self, tipo, filtros, presentes, ausentes):
        antes = self.snapshot()
        respuesta = self.client.get(reverse(f'organizacion:{tipo}_list'), filtros)
        self.assertEqual(respuesta.status_code, 200)
        for texto in presentes:
            self.assertContains(respuesta, texto)
        for texto in ausentes:
            self.assertNotContains(respuesta, texto)
        self.assertEqual(self.snapshot(), antes)
        return respuesta

    def test_busqueda_delegaciones(self):
        self.comprobar('delegacion', {'q': '  nOrTe  '}, ['Norte'], ['Sur'])

    def test_busqueda_cargos_nombre_o_descripcion(self):
        for consulta, presente, ausente in [('  analISTA ', 'Analista', 'Técnico'),
                                             ('  sopORTE ', 'Técnico', 'Analista')]:
            with self.subTest(consulta=consulta):
                self.comprobar('cargo', {'q': consulta}, [presente], [ausente])

    def test_estado_y_filtros_combinados(self):
        for tipo, activo, inactivo in [('delegacion', 'Norte', 'Sur'), ('cargo', 'Analista', 'Técnico')]:
            for estado, presente, ausente in [('activo', activo, inactivo), ('inactivo', inactivo, activo)]:
                with self.subTest(tipo=tipo, estado=estado):
                    respuesta = self.comprobar(tipo, {'q': f'  {presente}  ', 'estado': estado},
                                               [presente, 'Filtrar', 'Limpiar'], [ausente])
                    self.assertContains(respuesta, f'value="{presente}"')
                    self.assertContains(respuesta, f'value="{estado}" selected')
                    self.assertContains(respuesta, f'href="{reverse(f"organizacion:{tipo}_list")}"')
                    sin_coincidencias = self.comprobar(tipo, {'q': ausente, 'estado': estado}, ['Ningún'], [])
                    for nombre in (presente, ausente):
                        self.assertNotContains(sin_coincidencias, f'<td>{nombre}</td>', html=True)
                    self.comprobar(tipo, {'q': '', 'estado': estado}, [presente], [ausente])

    def test_total_funcionarios_incluye_inactivos_y_excluye_otros_roles(self):
        respuesta = self.comprobar('delegacion', {}, ['Funcionarios'], [])
        self.assertContains(respuesta, '<td>2</td>', html=True)
        self.assertContains(respuesta, '<td>0</td>', html=True)
        self.assertContains(respuesta, 'incluye inactivos')

    def test_listado_sin_filtros_conserva_estados_y_acciones(self):
        for tipo, objetos in [('delegacion', [self.norte, self.sur]), ('cargo', [self.analista, self.tecnico])]:
            with self.subTest(tipo=tipo):
                respuesta = self.comprobar(tipo, {'q': '  ', 'estado': ''},
                    [objetos[0].nombre, objetos[1].nombre, 'Editar', 'Desactivar', 'Activar', 'Filtrar'], [])
                self.assertContains(respuesta, reverse(f'organizacion:{tipo}_create'))
                for obj, accion in zip(objetos, ['delete', 'activar']):
                    self.assertContains(respuesta, reverse(f'organizacion:{tipo}_update', args=[obj.pk]))
                    self.assertContains(respuesta, reverse(f'organizacion:{tipo}_{accion}', args=[obj.pk]))
                self.assertNotContains(respuesta, '>Limpiar</a>')

    def test_sin_resultados_y_sin_registros(self):
        for tipo, modelo in [('delegacion', Delegacion), ('cargo', Cargo)]:
            with self.subTest(tipo=tipo):
                self.comprobar(tipo, {'q': 'noexiste'}, ['Ningún', 'Limpiar'], [])
                # Una consulta vacía sobre otro estado conserva el mensaje de filtro.
                self.comprobar(tipo, {'estado': 'inactivo', 'q': 'noexiste'}, ['Ningún'], [])
        Usuario.objects.exclude(pk=self.admin.pk).delete()
        Delegacion.objects.all().delete()
        Cargo.objects.all().delete()
        for tipo in ('delegacion', 'cargo'):
            self.comprobar(tipo, {}, ['Sin registros todavía.'], ['Ningún'])
