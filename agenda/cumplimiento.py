"""Aritmética pura de la agenda validada; no consulta ni modifica modelos.

El cálculo recibe las filas de una persona o de un cargo: evidencias aprobadas de cada
ítem contra la meta de ese ítem, con tope de 120 % y multiplicado por su ponderador.
Cada funcionario aporta con su propia asignación y su propio avance; el resultado del
cargo es el promedio de los resultados individuales, no un valor compartido.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

CERO = Decimal('0')
CIEN = Decimal('100')
TOPE_ITEM = Decimal('120')


def redondear(valor):
    return int(Decimal(valor).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def porcentaje_item(avance, meta):
    return min(TOPE_ITEM, Decimal(avance) / Decimal(meta) * CIEN) if meta > 0 else CERO


def ponderado_item(peso, porcentaje):
    return Decimal(peso) * Decimal(porcentaje) / CIEN


def cumplimiento_item(peso, objetivo, avance):
    """LA fórmula del sistema, en un solo lugar. Devuelve (porcentaje, aporte al total).

    porcentaje = avance / objetivo × 100, con tope de 120.
    aporte     = peso × porcentaje / 100.
    Ejemplo: peso 25, objetivo 4, avance 1 → 25 %, aporte 6,25.
    Si cambia la regla (otro tope, otro redondeo), se cambia solo aquí.
    """
    porcentaje = porcentaje_item(avance, objetivo)
    return porcentaje, ponderado_item(peso, porcentaje)


def nivel(porcentaje):
    valor = redondear(porcentaje)
    return 'verde' if valor >= 80 else 'ambar' if valor >= 60 else 'rojo'


def promedio(valores):
    valores = list(valores)
    return sum(valores, CERO) / len(valores) if valores else CERO


@dataclass(frozen=True)
class FilaCumplimiento:
    item: object
    peso: int
    meta: Decimal
    avance: int
    porcentaje: Decimal
    ponderado: Decimal

    @property
    def falta(self):
        return max(CERO, self.meta - self.avance)


def calcular_filas(metas, avances, *, disponibilidad=None):
    """Calcula con la meta base o la ajusta por (días disponibles, días hábiles)."""
    filas = []
    for meta in metas:
        objetivo = meta.objetivo
        if disponibilidad is not None:
            disponibles, habiles = disponibilidad
            objetivo = (objetivo * disponibles + habiles - 1) // habiles
        objetivo = Decimal(objetivo)
        avance = avances.get(meta.item_id, 0)
        porcentaje, aporte = cumplimiento_item(meta.peso, objetivo, avance)
        filas.append(FilaCumplimiento(meta.item, meta.peso, objetivo, avance, porcentaje, aporte))
    return filas


def total_filas(filas):
    return sum((fila.ponderado for fila in filas), CERO)
