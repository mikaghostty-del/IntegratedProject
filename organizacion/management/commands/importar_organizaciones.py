"""Importa organizaciones comunitarias desde el CSV versionado del repositorio."""

import csv
import os
import re
import tempfile
from datetime import date, timedelta
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from organizacion.models import Delegacion, OrganizacionComunitaria

COLUMNAS = ('nombre', 'domicilio_legal', 'territorio', 'socios_activos', 'fecha_constitucion',
            'numero_registro_pj', 'fecha_inscripcion', 'registro_directorio')
COLUMNA_DE_MODELO = {'socios_detalle': 'socios_activos'}

TERRITORIOS = {
    'CIAS': 'Las Compañías',
    'CENTRO': 'Centro',
    'PAMPA': 'La Pampa',
    'RURAL': 'Rural',
    'ANTENA': 'La Antena',
    'AV DEL MAR': 'Avenida del Mar',
}

SERIAL_BASE = date(1899, 12, 30)
FECHA_MINIMA = date(1900, 1, 1)
NUMERO_INICIAL = re.compile(r'^(\d+)')
MARCADOR_SIN_FECHA = re.compile(r'^s\s*/\s*inf\.?$|^sin\s+inf\.?$', re.IGNORECASE)
FECHA_ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')


def serial_a_fecha(numero):
    """Convierte un serial de Excel en fecha.

    Excel arrastra un 29/02/1900 inexistente: los seriales 1 a 59 corresponden a un
    día antes que la base 1899-12-30, el 60 es esa fecha falsa y desde el 61 la base
    es correcta.
    """
    if numero == 60:
        raise ValueError('serial 60 es el 29/02/1900 inexistente')
    base = SERIAL_BASE + timedelta(days=1) if numero < 60 else SERIAL_BASE
    return base + timedelta(days=numero)


class Command(BaseCommand):
    help = ('Importa organizaciones comunitarias desde un CSV local. '
            'Idempotente: re-ejecutar no duplica registros ya importados. '
            'Si el reporte de rechazos no se puede escribir, no se crea ningún registro.')

    def add_arguments(self, parser):
        parser.add_argument('--csv', default='data/organizaciones-comunitarias.csv',
                            help='CSV de origen (por defecto data/organizaciones-comunitarias.csv).')
        parser.add_argument('--reporte', default='data/rechazos-organizaciones.csv',
                            help='CSV de rechazos (por defecto data/rechazos-organizaciones.csv). '
                                 'No puede ser el mismo archivo que --csv.')
        parser.add_argument('--dry-run', action='store_true', dest='dry_run',
                            help='Valida y reporta sin crear registros.')

    def handle(self, *args, **opciones):
        origen = Path(opciones['csv'])
        if not origen.is_file():
            raise CommandError(f'No existe el CSV de origen: {origen}')
        destino_reporte = Path(opciones['reporte'])
        if self.mismo_archivo(origen, destino_reporte):
            raise CommandError('El reporte de rechazos no puede ser el mismo archivo que '
                               f'el CSV de origen: {origen}')
        with origen.open(encoding='utf-8', newline='') as entrada:
            lector = csv.DictReader(entrada)
            if tuple(lector.fieldnames or ()) != COLUMNAS:
                raise CommandError('Columnas esperadas: ' + ','.join(COLUMNAS))
            filas = list(lector)

        self.hoy = date.today()
        self.delegaciones = {delegacion.nombre: delegacion for delegacion in Delegacion.objects.all()}
        self.claves = set()
        rechazos = []
        creadas = 0
        try:
            with transaction.atomic():
                for numero, fila in enumerate(filas, start=2):
                    problemas, datos = self.interpretar(fila)
                    if problemas:
                        rechazos.extend((numero,) + problema for problema in problemas)
                        continue
                    if datos['clave_nombre'] in self.claves:
                        rechazos.append((numero, fila['nombre'], 'nombre',
                                         f'nombre duplicado: {datos["nombre"]}'))
                        continue
                    if OrganizacionComunitaria.objects.filter(clave_nombre=datos['clave_nombre']).exists():
                        rechazos.append((numero, fila['nombre'], 'nombre',
                                         f'ya existe: {datos["nombre"]}'))
                        continue
                    self.claves.add(datos['clave_nombre'])
                    if not opciones['dry_run']:
                        try:
                            # Savepoint por fila: si dos ejecuciones simultáneas pasan
                            # la comprobación previa, la que pierde la restricción
                            # única se reporta como duplicada y no revierte el resto.
                            with transaction.atomic():
                                self.crear(datos)
                        except IntegrityError:
                            rechazos.append((numero, fila['nombre'], 'nombre',
                                             f'ya existe: {datos["nombre"]}'))
                            continue
                    creadas += 1
                # El reporte se escribe dentro de la transacción: si el destino falla,
                # la base se revierte y el reporte anterior se conserva.
                self.reportar(destino_reporte, rechazos)
        except OSError as error:
            raise CommandError('No se pudo escribir el reporte de rechazos: '
                               f'{destino_reporte}') from error
        destino = 'sin crear (dry-run)' if opciones['dry_run'] else 'creadas'
        self.stdout.write(f'{origen}: {len(filas)} filas, {creadas} {destino}, '
                          f'{len(rechazos)} rechazos reportados en {opciones["reporte"]}')

    def mismo_archivo(self, origen, destino):
        """Indica si origen y destino apuntan al mismo archivo real.

        Cubre la misma ruta, alias con ``..``, enlaces simbólicos y duros (por
        identidad del archivo) y mayúsculas distintas en sistemas de archivos
        insensibles a mayúsculas (Windows). Nunca lee ni escribe el contenido.
        """
        try:
            if origen.samefile(destino):
                return True
        except OSError:
            # El destino habitual todavía no existe: se compara la ruta resuelta.
            pass
        try:
            return os.path.normcase(str(origen.resolve())) == os.path.normcase(str(destino.resolve()))
        except OSError:
            return False

    def interpretar(self, fila):
        problemas = []
        nombre = (fila.get('nombre') or '').strip()
        if not nombre:
            return [('', 'nombre', 'nombre vacío')], None
        try:
            candidato = OrganizacionComunitaria(nombre=nombre)
            candidato.clean_fields(exclude=['delegacion'])
        except ValidationError as error:
            return [(nombre, 'nombre', ' '.join(error.messages))], None
        if not candidato.clave_nombre:
            # El modelo calcula la clave en clean_fields; si alguna vez dejara de
            # hacerlo, todas las filas parecerían duplicadas. Se rechaza la fila
            # con un motivo explícito en vez de fallar en silencio.
            return [(nombre, 'nombre', 'no se pudo calcular la clave de identidad')], None

        delegacion = self.resolver_delegacion(fila, nombre, problemas)
        socios = self.resolver_socios(fila, nombre, problemas)
        fecha_constitucion = self.resolver_fecha(fila, 'fecha_constitucion', nombre, problemas)
        fecha_inscripcion = self.resolver_fecha(fila, 'fecha_inscripcion', nombre, problemas)
        if problemas:
            return problemas, None
        datos = {
            'nombre': candidato.nombre,
            'clave_nombre': candidato.clave_nombre,
            'delegacion': delegacion,
            'domicilio_legal': (fila.get('domicilio_legal') or '').strip(),
            'socios_activos': socios[0],
            'socios_detalle': socios[1],
            'fecha_constitucion': fecha_constitucion,
            'numero_registro_pj': (fila.get('numero_registro_pj') or '').strip(),
            'fecha_inscripcion': fecha_inscripcion,
            'registro_directorio': (fila.get('registro_directorio') or '').strip(),
        }
        problemas = self.validar_modelo(datos, nombre)
        if problemas:
            return problemas, None
        return [], datos

    def validar_modelo(self, datos, nombre):
        """Valida el registro prospectivo completo antes de guardarlo.

        Un valor opcional inválido (por ejemplo un domicilio o un conteo fuera
        de rango) rechaza solo esa fila y se reporta en su columna real, sin
        abortar las filas válidas ni el resto del reporte.
        """
        try:
            OrganizacionComunitaria(**datos).clean_fields(exclude=['delegacion'])
        except ValidationError as error:
            problemas = []
            for orden, (campo, mensajes) in enumerate(error.message_dict.items()):
                columna = COLUMNA_DE_MODELO.get(campo, campo)
                posicion = COLUMNAS.index(campo) if campo in COLUMNAS else len(COLUMNAS) + orden
                problemas.append((posicion, (nombre, columna, ' '.join(mensajes))))
            return [problema for _, problema in sorted(problemas, key=lambda par: par[0])]
        return []

    def resolver_delegacion(self, fila, nombre, problemas):
        territorio = (fila.get('territorio') or '').strip()
        if not territorio:
            problemas.append((nombre, 'territorio', 'territorio vacío'))
            return None
        destino = TERRITORIOS.get(territorio.upper())
        if destino is None:
            problemas.append((nombre, 'territorio', f'territorio no mapeado: {territorio}'))
            return None
        delegacion = self.delegaciones.get(destino)
        if delegacion is None:
            problemas.append((nombre, 'territorio', f'no existe la delegación {destino}'))
        return delegacion

    def resolver_socios(self, fila, nombre, problemas):
        texto = (fila.get('socios_activos') or '').strip()
        if not texto:
            return None, ''
        numero = NUMERO_INICIAL.match(texto)
        if numero is None:
            problemas.append((nombre, 'socios_activos', 'socios sin número'))
            return None, ''
        try:
            conteo = int(numero.group(1))
        except ValueError:
            # Python limita la conversión a 4300 dígitos: el conteo es inservible
            # y se rechaza como fila en vez de abortar la importación.
            problemas.append((nombre, 'socios_activos', 'socios fuera de rango entero'))
            return None, ''
        return conteo, ('' if texto.isdigit() else texto)

    def resolver_fecha(self, fila, columna, nombre, problemas):
        texto = (fila.get(columna) or '').strip()
        if not texto:
            return None
        if MARCADOR_SIN_FECHA.match(texto):
            # Marcadores conocidos de la planilla ("S/Inf.", "SIN INF."): no hay
            # dato, así que queda en blanco. Cualquier otro texto presente es un
            # valor inválido y rechaza la fila.
            return None
        try:
            if FECHA_ISO.match(texto):
                # Solo la forma extendida YYYY-MM-DD: la forma básica AAAAMMDD
                # (que fromisoformat también acepta) es un serial, no una fecha.
                fecha = date.fromisoformat(texto)
            else:
                fecha = serial_a_fecha(int(float(texto)))
        except (TypeError, ValueError, OverflowError):
            problemas.append((nombre, columna, f'fecha no convertible: {texto}'))
            return None
        if fecha < FECHA_MINIMA or fecha > self.hoy:
            problemas.append((nombre, columna, f'fecha fuera de rango: {texto}'))
            return None
        return fecha

    def crear(self, datos):
        OrganizacionComunitaria(**datos).save()

    def reportar(self, destino, rechazos):
        """Escribe el reporte de rechazos de forma atómica.

        El contenido se escribe primero en un archivo temporal de la misma
        carpeta y solo se publica con un reemplazo atómico, así un fallo deja
        intacto el reporte anterior y no produce reportes parciales.
        """
        destino.parent.mkdir(parents=True, exist_ok=True)
        descriptor, ruta_temporal = tempfile.mkstemp(prefix=f'.{destino.name}.', suffix='.tmp',
                                                     dir=str(destino.parent))
        temporal = Path(ruta_temporal)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8', newline='') as salida:
                escritor = csv.writer(salida, lineterminator='\n')
                escritor.writerow(('fila', 'organizacion', 'columna', 'motivo'))
                escritor.writerows(rechazos)
            os.replace(temporal, destino)
        finally:
            temporal.unlink(missing_ok=True)
