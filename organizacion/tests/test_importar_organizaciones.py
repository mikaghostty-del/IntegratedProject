import csv
import os
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError
from django.test import TestCase

from organizacion.models import Delegacion, OrganizacionComunitaria

CABECERA = ('nombre', 'domicilio_legal', 'territorio', 'socios_activos', 'fecha_constitucion',
            'numero_registro_pj', 'fecha_inscripcion', 'registro_directorio')
DELEGACIONES = ('Las Compañías', 'Centro', 'La Pampa', 'Rural', 'La Antena', 'Avenida del Mar')
SERIAL_BASE = date(1899, 12, 30)


def serial(fecha):
    """Serial de Excel con el desfase real de 1900 (1..59 un día corrido)."""
    if fecha < date(1900, 3, 1):
        return str((fecha - (SERIAL_BASE + timedelta(days=1))).days)
    return str((fecha - SERIAL_BASE).days)


class ImportarOrganizacionesTests(TestCase):
    def setUp(self):
        self.temporal = TemporaryDirectory(dir=Path(__file__).resolve().parent.parent.parent / '.venv')
        self.ruta = Path(self.temporal.name)
        for nombre in DELEGACIONES:
            Delegacion.objects.create(nombre=nombre)

    def tearDown(self):
        self.temporal.cleanup()

    def escribir(self, filas, nombre='organizaciones.csv'):
        ruta = self.ruta / nombre
        with ruta.open('w', encoding='utf-8', newline='') as salida:
            escritor = csv.DictWriter(salida, fieldnames=CABECERA)
            escritor.writeheader()
            for fila in filas:
                escritor.writerow(dict({campo: '' for campo in CABECERA}, **fila))
        return ruta

    def importar(self, filas, nombre='organizaciones.csv', extra=()):
        origen = self.escribir(filas, nombre)
        reporte = self.ruta / (nombre + '.rechazos.csv')
        call_command('importar_organizaciones', '--csv', str(origen), '--reporte', str(reporte), *extra)
        return reporte

    def rechazos(self, reporte):
        with reporte.open(encoding='utf-8', newline='') as entrada:
            return [(fila['fila'], fila['organizacion'], fila['columna'], fila['motivo'])
                    for fila in csv.DictReader(entrada)]

    def afirmar_reporte_rechazado(self, origen, reporte):
        antes = origen.read_bytes()
        salida = StringIO()
        with self.assertRaises(CommandError) as capturado:
            call_command('importar_organizaciones', '--csv', str(origen), '--reporte', str(reporte),
                         stdout=salida)
        self.assertEqual(str(capturado.exception),
                         'El reporte de rechazos no puede ser el mismo archivo que el CSV de origen: '
                         f'{origen}')
        self.assertEqual(salida.getvalue(), '')
        self.assertEqual(origen.read_bytes(), antes)
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)

    def test_rechaza_reporte_igual_al_csv_con_y_sin_dry_run(self):
        origen = self.escribir([{'nombre': 'Club Uno', 'territorio': 'CIAS'}])
        for extra in ((), ('--dry-run',)):
            with self.subTest(extra=extra):
                antes = origen.read_bytes()
                salida = StringIO()
                with self.assertRaises(CommandError) as capturado:
                    call_command('importar_organizaciones', '--csv', str(origen),
                                 '--reporte', str(origen), *extra, stdout=salida)
                self.assertEqual(
                    str(capturado.exception),
                    'El reporte de rechazos no puede ser el mismo archivo que el CSV de origen: '
                    f'{origen}')
                self.assertEqual(salida.getvalue(), '')
                self.assertEqual(origen.read_bytes(), antes)
                self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
                self.assertEqual(sorted(ruta.name for ruta in self.ruta.iterdir()),
                                 ['organizaciones.csv'])

    def test_rechaza_reporte_que_es_alias_resuelto_del_csv(self):
        origen = self.escribir([{'nombre': 'Club Uno', 'territorio': 'CIAS'}])
        alias = self.ruta / 'no_existe' / '..' / 'organizaciones.csv'
        self.afirmar_reporte_rechazado(origen, alias)
        self.assertFalse((self.ruta / 'no_existe').exists())

    def test_rechaza_reporte_que_es_enlace_duro_del_csv(self):
        origen = self.escribir([{'nombre': 'Club Uno', 'territorio': 'CIAS'}])
        enlace = self.ruta / 'enlace_duro.csv'
        os.link(origen, enlace)
        self.afirmar_reporte_rechazado(origen, enlace)

    def test_rechaza_reporte_que_es_enlace_simbolico_del_csv(self):
        origen = self.escribir([{'nombre': 'Club Uno', 'territorio': 'CIAS'}])
        enlace = self.ruta / 'enlace_simbolico.csv'
        try:
            os.symlink(origen, enlace)
        except OSError as error:
            self.skipTest(f'el sistema no permite enlaces simbólicos: {error}')
        self.afirmar_reporte_rechazado(origen, enlace)

    @skipUnless(os.name == 'nt', 'el alias de mayúsculas solo aplica a Windows')
    def test_rechaza_reporte_con_mayusculas_distintas_en_windows(self):
        origen = self.escribir([{'nombre': 'Club Uno', 'territorio': 'CIAS'}])
        self.afirmar_reporte_rechazado(origen, self.ruta / 'ORGANIZACIONES.CSV')

    def test_falla_al_escribir_reporte_revierte_la_importacion(self):
        origen = self.escribir([{'nombre': 'Club Válido', 'territorio': 'CIAS'}])
        antes = origen.read_bytes()
        reporte = self.ruta / 'rechazos.csv'
        reporte.write_bytes(b'fila,organizacion,columna,motivo\n9,Viejo,nombre,previo\n')
        anterior = reporte.read_bytes()
        salida = StringIO()
        with patch('organizacion.management.commands.importar_organizaciones.tempfile.mkstemp',
                   side_effect=PermissionError('sin permiso')):
            with self.assertRaises(CommandError) as capturado:
                call_command('importar_organizaciones', '--csv', str(origen), '--reporte', str(reporte),
                             stdout=salida)
        self.assertEqual(str(capturado.exception),
                         f'No se pudo escribir el reporte de rechazos: {reporte}')
        self.assertEqual(salida.getvalue(), '')
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
        self.assertEqual(origen.read_bytes(), antes)
        self.assertEqual(reporte.read_bytes(), anterior)
        self.assertEqual(sorted(ruta.name for ruta in self.ruta.iterdir()),
                         ['organizaciones.csv', 'rechazos.csv'])

    def test_destino_de_reporte_invalido_falla_sin_datos_ni_archivos_parciales(self):
        origen = self.escribir([{'nombre': 'Club Válido', 'territorio': 'CIAS'}])
        antes = origen.read_bytes()
        bloqueo = self.ruta / 'bloqueo'
        bloqueo.write_bytes(b'no soy una carpeta')
        with self.assertRaises(CommandError) as capturado:
            call_command('importar_organizaciones', '--csv', str(origen),
                         '--reporte', str(bloqueo / 'rechazos.csv'), stdout=StringIO())
        self.assertEqual(str(capturado.exception),
                         f'No se pudo escribir el reporte de rechazos: {bloqueo / "rechazos.csv"}')
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
        self.assertEqual(origen.read_bytes(), antes)
        self.assertEqual(bloqueo.read_bytes(), b'no soy una carpeta')
        self.assertEqual(sorted(ruta.name for ruta in self.ruta.iterdir()),
                         ['bloqueo', 'organizaciones.csv'])

    def test_reporte_existente_se_reemplaza_completo_sin_temporales(self):
        origen = self.escribir([
            {'nombre': 'Club Válido', 'territorio': 'CIAS'},
            {'nombre': 'Club Malo', 'territorio': 'ALFALFARES'},
        ])
        reporte = self.ruta / 'rechazos.csv'
        reporte.write_bytes(b'fila,organizacion,columna,motivo\n9,Viejo,nombre,previo\n')
        call_command('importar_organizaciones', '--csv', str(origen), '--reporte', str(reporte),
                     stdout=StringIO())
        self.assertEqual(self.rechazos(reporte),
                         [('3', 'Club Malo', 'territorio', 'territorio no mapeado: ALFALFARES')])
        self.assertEqual(sorted(ruta.name for ruta in self.ruta.iterdir()),
                         ['organizaciones.csv', 'rechazos.csv'])

    def test_domicilio_demasiado_largo_reporta_fila_y_continua(self):
        reporte = self.importar([
            {'nombre': 'Domicilio Largo', 'territorio': 'CIAS', 'domicilio_legal': 'x' * 300},
            {'nombre': 'Club Válido', 'territorio': 'CENTRO', 'domicilio_legal': 'Calle 1'},
        ])
        self.assertEqual(list(OrganizacionComunitaria.objects.values_list('nombre', flat=True)),
                         ['Club Válido'])
        self.assertEqual(self.rechazos(reporte),
                         [('2', 'Domicilio Largo', 'domicilio_legal',
                           'Asegúrese de que este valor tenga menos de 255 caracteres (tiene 300).')])

    def test_socios_fuera_de_rango_y_detalle_largo_reportan_la_columna(self):
        reporte = self.importar([
            {'nombre': 'Socios Enormes', 'territorio': 'CIAS', 'socios_activos': '9' * 25},
            {'nombre': 'Detalle Largo', 'territorio': 'CIAS', 'socios_activos': '5 ' + 'x' * 110},
            {'nombre': 'Club Válido', 'territorio': 'CENTRO', 'socios_activos': '7 clubes'},
        ])
        self.assertEqual(sorted(OrganizacionComunitaria.objects.values_list('nombre', flat=True)),
                         ['Club Válido'])
        valida = OrganizacionComunitaria.objects.get(nombre='Club Válido')
        self.assertEqual((valida.socios_activos, valida.socios_detalle), (7, '7 clubes'))
        self.assertEqual(self.rechazos(reporte), [
            ('2', 'Socios Enormes', 'socios_activos',
             'Asegúrese de que este valor es menor o igual a 9223372036854775807.'),
            ('3', 'Detalle Largo', 'socios_activos',
             'Asegúrese de que este valor tenga menos de 100 caracteres (tiene 112).'),
        ])

    def test_socios_con_digitos_patologicos_reporta_sin_abortar(self):
        reporte = self.importar([
            {'nombre': 'Conteo Patológico', 'territorio': 'CIAS', 'socios_activos': '9' * 4301},
            {'nombre': 'Club Válido', 'territorio': 'CENTRO', 'socios_activos': '3 clubes'},
        ])
        self.assertEqual(list(OrganizacionComunitaria.objects.values_list('nombre', flat=True)),
                         ['Club Válido'])
        self.assertEqual(self.rechazos(reporte),
                         [('2', 'Conteo Patológico', 'socios_activos',
                           'socios fuera de rango entero')])

    def test_mapea_territorios_y_guarda_socios_y_fechas(self):
        constitucion = SERIAL_BASE + timedelta(days=46172)
        inscripcion = SERIAL_BASE + timedelta(days=46181)
        reporte = self.importar([
            {'nombre': 'Club A', 'territorio': 'CIAS', 'socios_activos': '6 CLUBES',
             'fecha_constitucion': serial(constitucion), 'fecha_inscripcion': serial(inscripcion),
             'numero_registro_pj': '3786 PEND', 'domicilio_legal': 'Calle 1'},
            {'nombre': 'Club B', 'territorio': 'AV DEL MAR', 'socios_activos': '15'},
        ])
        a = OrganizacionComunitaria.objects.get(nombre='Club A')
        self.assertEqual((a.delegacion.nombre, a.socios_activos, a.socios_detalle),
                         ('Las Compañías', 6, '6 CLUBES'))
        self.assertEqual((a.fecha_constitucion, a.fecha_inscripcion, a.numero_registro_pj),
                         (constitucion, inscripcion, '3786 PEND'))
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Club B').delegacion.nombre,
                         'Avenida del Mar')
        self.assertEqual(self.rechazos(reporte), [])

    def test_vacios_opcionales_se_importan_en_blanco(self):
        reporte = self.importar([{'nombre': 'Club Vacío', 'territorio': 'CENTRO'}])
        organizacion = OrganizacionComunitaria.objects.get(nombre='Club Vacío')
        self.assertEqual((organizacion.domicilio_legal, organizacion.socios_activos,
                          organizacion.socios_detalle, organizacion.fecha_constitucion,
                          organizacion.numero_registro_pj, organizacion.fecha_inscripcion,
                          organizacion.registro_directorio),
                         ('', None, '', None, '', None, ''))
        self.assertEqual(self.rechazos(reporte), [])

    def test_rechaza_territorio_no_resoluble(self):
        Delegacion.objects.filter(nombre='Rural').delete()
        reporte = self.importar([
            {'nombre': 'Club Alfalfares', 'territorio': 'ALFALFARES'},
            {'nombre': 'Club Sin Territorio'},
            {'nombre': 'Club Rural', 'territorio': 'RURAL'},
        ], nombre='segundo.csv')
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
        columnas = {fila[1:] for fila in self.rechazos(reporte)}
        self.assertEqual(columnas, {('Club Alfalfares', 'territorio', 'territorio no mapeado: ALFALFARES'),
                                    ('Club Sin Territorio', 'territorio', 'territorio vacío'),
                                    ('Club Rural', 'territorio', 'no existe la delegación Rural')})

    def test_rechaza_fechas_invalidas_y_fuera_de_rango(self):
        reporte = self.importar([
            {'nombre': 'Antigua', 'territorio': 'CIAS', 'fecha_constitucion': serial(date(1899, 12, 31))},
            {'nombre': 'Futura', 'territorio': 'CIAS', 'fecha_inscripcion': serial(date(2027, 7, 30))},
            {'nombre': 'Sin Info', 'territorio': 'CIAS', 'fecha_constitucion': 'S/Inf.'},
        ])
        self.assertEqual(OrganizacionComunitaria.objects.count(), 1)
        self.assertIsNone(OrganizacionComunitaria.objects.get(nombre='Sin Info').fecha_constitucion)
        self.assertEqual({(fila[1], fila[2]) for fila in self.rechazos(reporte)},
                         {('Antigua', 'fecha_constitucion'), ('Futura', 'fecha_inscripcion')})

    def test_fechas_textuales_iso_junto_a_seriales_y_texto_basico(self):
        reporte = self.importar([
            {'nombre': 'Iso', 'territorio': 'CIAS', 'fecha_constitucion': '1998-05-04',
             'fecha_inscripcion': '2001-12-31'},
            {'nombre': 'Iso Imposible', 'territorio': 'CIAS', 'fecha_constitucion': '2021-02-30'},
            {'nombre': 'Basico', 'territorio': 'CIAS', 'fecha_constitucion': '20240101'},
            {'nombre': 'Serial', 'territorio': 'CIAS', 'fecha_constitucion': '46172'},
        ])
        iso = OrganizacionComunitaria.objects.get(nombre='Iso')
        self.assertEqual((iso.fecha_constitucion, iso.fecha_inscripcion),
                         (date(1998, 5, 4), date(2001, 12, 31)))
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Serial').fecha_constitucion,
                         SERIAL_BASE + timedelta(days=46172))
        self.assertFalse(OrganizacionComunitaria.objects.filter(
            nombre__in=['Iso Imposible', 'Basico']).exists())
        self.assertEqual([fila[1:] for fila in self.rechazos(reporte)],
                         [('Iso Imposible', 'fecha_constitucion',
                           'fecha no convertible: 2021-02-30'),
                          ('Basico', 'fecha_constitucion', 'fecha no convertible: 20240101')])

    def test_rechaza_socios_sin_numero_y_nombre_vacio_o_duplicado(self):
        reporte = self.importar([
            {'nombre': 'Sin Socios', 'territorio': 'CIAS', 'socios_activos': 'SIN DATO'},
            {'nombre': '   ', 'territorio': 'CIAS'},
            {'nombre': 'Duplicada', 'territorio': 'CIAS'},
            {'nombre': 'duplicada ', 'territorio': 'CENTRO'},
        ])
        self.assertEqual(OrganizacionComunitaria.objects.count(), 1)
        motivos = {fila[1:] for fila in self.rechazos(reporte)}
        self.assertEqual(motivos, {('Sin Socios', 'socios_activos', 'socios sin número'),
                                   ('', 'nombre', 'nombre vacío'),
                                   ('duplicada ', 'nombre', 'nombre duplicado: duplicada')})

    def test_idempotente_y_reporta_ya_importadas(self):
        filas = [{'nombre': 'Club Uno', 'territorio': 'PAMPA', 'socios_activos': '3 CLUBES'}]
        self.importar(filas, nombre='primera.csv')
        self.assertEqual(OrganizacionComunitaria.objects.count(), 1)
        reporte = self.importar(filas, nombre='segunda.csv')
        self.assertEqual(OrganizacionComunitaria.objects.count(), 1)
        self.assertEqual([fila[1:] for fila in self.rechazos(reporte)],
                         [('Club Uno', 'nombre', 'ya existe: Club Uno')])

    def test_dry_run_no_crea_y_escribe_reporte(self):
        reporte = self.importar([
            {'nombre': 'Club Seco', 'territorio': 'ANTENA'},
            {'nombre': 'Club Malo', 'territorio': 'ALFALFARES'},
        ], nombre='dry.csv', extra=('--dry-run',))
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
        self.assertEqual([fila[1:] for fila in self.rechazos(reporte)],
                         [('Club Malo', 'territorio', 'territorio no mapeado: ALFALFARES')])

    def test_marcador_sin_fecha_versus_texto_invalido(self):
        reporte = self.importar([
            {'nombre': 'Con Marcador', 'territorio': 'CIAS', 'fecha_constitucion': 'S/Inf.'},
            {'nombre': 'Pendiente', 'territorio': 'CIAS', 'fecha_constitucion': 'PENDIENTE'},
            {'nombre': 'Sin Info Mayusculas', 'territorio': 'CIAS', 'fecha_inscripcion': 'SIN INF.'},
        ])
        self.assertIsNone(OrganizacionComunitaria.objects.get(nombre='Con Marcador').fecha_constitucion)
        self.assertIsNone(OrganizacionComunitaria.objects.get(nombre='Sin Info Mayusculas').fecha_inscripcion)
        self.assertFalse(OrganizacionComunitaria.objects.filter(nombre='Pendiente').exists())
        self.assertEqual([(fila[1], fila[2], fila[3]) for fila in self.rechazos(reporte)],
                         [('Pendiente', 'fecha_constitucion', 'fecha no convertible: PENDIENTE')])

    def test_choque_de_unicidad_reporta_y_conserva_el_resto(self):
        original = OrganizacionComunitaria.save

        def guardar(instancia, *args, **kwargs):
            if instancia.nombre == 'Choque':
                raise IntegrityError('UNIQUE constraint failed: clave_nombre')
            return original(instancia, *args, **kwargs)

        with patch.object(OrganizacionComunitaria, 'save', guardar):
            reporte = self.importar([
                {'nombre': 'Primera', 'territorio': 'CIAS'},
                {'nombre': 'Choque', 'territorio': 'CIAS'},
                {'nombre': 'Tercera', 'territorio': 'CIAS'},
            ])
        self.assertEqual(sorted(OrganizacionComunitaria.objects.values_list('nombre', flat=True)),
                         ['Primera', 'Tercera'])
        self.assertEqual([(fila[1], fila[2]) for fila in self.rechazos(reporte)],
                         [('Choque', 'nombre')])

    def test_clave_vacia_rechaza_la_fila_en_vez_de_marcarla_duplicada(self):
        original = OrganizacionComunitaria.clean_fields

        def sin_clave(instancia, exclude=None):
            original(instancia, exclude=exclude)
            instancia.clave_nombre = ''

        with patch.object(OrganizacionComunitaria, 'clean_fields', sin_clave):
            reporte = self.importar([
                {'nombre': 'Sin Clave', 'territorio': 'CIAS'},
                {'nombre': 'Otra Sin Clave', 'territorio': 'CIAS'},
            ])
        self.assertEqual(OrganizacionComunitaria.objects.count(), 0)
        self.assertEqual([(fila[1], fila[2], fila[3]) for fila in self.rechazos(reporte)],
                         [('Sin Clave', 'nombre', 'no se pudo calcular la clave de identidad'),
                          ('Otra Sin Clave', 'nombre', 'no se pudo calcular la clave de identidad')])

    def test_seriales_de_excel_de_principios_de_siglo(self):
        reporte = self.importar([
            {'nombre': 'Antigua', 'territorio': 'CIAS', 'fecha_constitucion': '35'},
            {'nombre': 'Posterior', 'territorio': 'CIAS', 'fecha_constitucion': '61'},
            {'nombre': 'Inexistente', 'territorio': 'CIAS', 'fecha_constitucion': '60'},
        ])
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Antigua').fecha_constitucion,
                         date(1900, 2, 4))
        self.assertEqual(OrganizacionComunitaria.objects.get(nombre='Posterior').fecha_constitucion,
                         date(1900, 3, 1))
        self.assertFalse(OrganizacionComunitaria.objects.filter(nombre='Inexistente').exists())
        self.assertEqual([(fila[1], fila[2]) for fila in self.rechazos(reporte)],
                         [('Inexistente', 'fecha_constitucion')])
