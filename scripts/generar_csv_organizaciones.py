"""Genera el CSV de organizaciones comunitarias desde la planilla municipal.

Lee el libro xlsx con la biblioteca estandar (`zipfile` y `xml.etree`), sin agregar
dependencias al proyecto, y escribe el CSV que consume `importar_organizaciones`.
La planilla de origen no se versiona: este script es la via reproducible para
regenerar el archivo a partir del libro municipal.

    python scripts/generar_csv_organizaciones.py \
        --xlsx "C:/ruta/base datos JJVV sin verificar.xlsx" \
        --salida data/organizaciones-comunitarias.csv
"""

import argparse
import csv
import hashlib
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
CAMPOS = {
    'A': 'nombre',
    'B': 'domicilio_legal',
    'C': 'territorio',
    'D': 'socios_activos',
    'E': 'fecha_constitucion',
    'F': 'numero_registro_pj',
    'G': 'fecha_inscripcion',
    'H': 'registro_directorio',
}


def leer_hoja(ruta, hoja):
    with zipfile.ZipFile(ruta) as libro:
        cadenas = []
        if 'xl/sharedStrings.xml' in libro.namelist():
            tabla = ET.fromstring(libro.read('xl/sharedStrings.xml'))
            cadenas = [''.join(t.text or '' for t in item.iter(f'{{{NS}}}t'))
                       for item in tabla.findall(f'.//{{{NS}}}si')]
        documento = ET.fromstring(libro.read(hoja))
        filas = []
        for fila in documento.findall(f'.//{{{NS}}}row')[1:]:
            valores = {campo: '' for campo in CAMPOS.values()}
            for celda in fila.findall(f'{{{NS}}}c'):
                columna = re.match(r'[A-Z]+', celda.get('r')).group()
                if columna not in CAMPOS:
                    continue
                valor = celda.find(f'{{{NS}}}v')
                texto = valor.text if valor is not None else ''
                if celda.get('t') == 's' and texto:
                    texto = cadenas[int(texto)]
                valores[CAMPOS[columna]] = texto.strip()
            filas.append(valores)
        return filas


def main(argv=None):
    analizador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analizador.add_argument('--xlsx', required=True,
                            help='Libro xlsx de la planilla municipal (no se versiona).')
    analizador.add_argument('--hoja', default='xl/worksheets/sheet1.xml',
                            help='Ruta interna de la hoja en el libro (por defecto la primera).')
    analizador.add_argument('--salida', default='data/organizaciones-comunitarias.csv',
                            help='CSV de salida (por defecto data/organizaciones-comunitarias.csv).')
    opciones = analizador.parse_args(argv)

    origen = Path(opciones.xlsx)
    if not origen.is_file():
        print(f'No existe el libro: {origen}', file=sys.stderr)
        return 2
    filas = leer_hoja(origen, opciones.hoja)
    destino = Path(opciones.salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open('w', encoding='utf-8', newline='') as salida:
        escritor = csv.DictWriter(salida, fieldnames=list(CAMPOS.values()), lineterminator='\n')
        escritor.writeheader()
        escritor.writerows(filas)
    checksum = hashlib.sha256(destino.read_bytes()).hexdigest()
    print(f'{destino}: {len(filas)} filas')
    print(f'sha256: {checksum}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
