"""Reglas puras de felicitaciones y reclamos por funcionario.

No consulta ni escribe modelos, no redacta correos y no conoce la interfaz: recibe
conteos ya filtrados por el llamador (un funcionario a la vez) y devuelve valores
`Decimal` con las reglas de R7 revisadas.

Puntaje individual: cada felicitación suma 10 puntos y cada reclamo resta 30 puntos
sobre el resultado propio del funcionario (sus asignaciones y sus avances aprobados),
no sobre una base compartida del cargo, con límite [0, 120]. Las metas trimestrales son
cantidades de referencia: nunca multiplican, dividen ni recortan el puntaje. Ese
resultado propio se calcula en `agenda.cumplimiento`; este módulo solo agrega el ajuste
de esa persona. El ajuste es personal: lo que recibe un funcionario no penaliza ni
premia a sus compañeros, y no altera las metas asignadas de nadie.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

PISO_INDIVIDUAL = Decimal('0')
TOPE_INDIVIDUAL = Decimal('120')
PUNTOS_FELICITACION = Decimal('10')
PUNTOS_RECLAMO = Decimal('-30')
RECLAMOS_MISMO_TRIMESTRE = 2
MOTIVO_CONCENTRACION = 'concentracion'
MOTIVO_RECURRENCIA = 'recurrencia'
MESES_POR_TRIMESTRE = 3


def _decimal(valor):
    """Convierte a `Decimal` sin arrastrar el error binario de un `float`."""
    if isinstance(valor, Decimal):
        return valor
    return Decimal(str(valor))


def _entero_no_negativo(nombre, valor):
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 0:
        raise ValueError(f'{nombre} debe ser un entero no negativo: {valor!r}')
    return valor


@dataclass(frozen=True)
class Trimestre:
    """Trimestre calendario de un año; Q1 de un año sigue a Q4 del año anterior."""
    anio: int
    numero: int

    def __post_init__(self):
        if not 1 <= self.numero <= 4:
            raise ValueError(f'trimestre fuera de rango: {self.numero!r}')

    @property
    def inicio(self):
        return date(self.anio, (self.numero - 1) * MESES_POR_TRIMESTRE + 1, 1)

    @property
    def fin(self):
        siguiente = self.siguiente
        return date.fromordinal(siguiente.inicio.toordinal() - 1)

    @property
    def siguiente(self):
        if self.numero == 4:
            return Trimestre(self.anio + 1, 1)
        return Trimestre(self.anio, self.numero + 1)

    @property
    def anterior(self):
        if self.numero == 1:
            return Trimestre(self.anio - 1, 4)
        return Trimestre(self.anio, self.numero - 1)

    @property
    def etiqueta(self):
        return f'Q{self.numero} {self.anio}'

    @property
    def clave(self):
        return f'{self.anio}-Q{self.numero}'

    def contiene(self, fecha):
        return self.inicio <= fecha <= self.fin


def trimestre_de(fecha):
    """Trimestre calendario que contiene la fecha de un registro."""
    return Trimestre(fecha.year, (fecha.month - 1) // MESES_POR_TRIMESTRE + 1)


@dataclass(frozen=True)
class AjusteIndividual:
    """Ajuste propio del funcionario, con base, delta y resultado visibles."""
    base: Decimal
    felicitaciones: int
    reclamos: int
    delta: Decimal
    sin_tope: Decimal
    puntaje: Decimal

    @property
    def recortado(self):
        return self.puntaje != self.sin_tope


def ajuste_individual(base, felicitaciones, reclamos):
    """base + 10 × felicitaciones − 30 × reclamos, acotado a [0, 120].

    Ejemplos del requerimiento: base 80 con una felicitación → 90; base 80 con un
    reclamo → 50. Los registros se suman entre sí sobre la misma base y el orden no
    cambia el resultado.
    """
    _entero_no_negativo('felicitaciones', felicitaciones)
    _entero_no_negativo('reclamos', reclamos)
    base = _decimal(base)
    delta = PUNTOS_FELICITACION * felicitaciones + PUNTOS_RECLAMO * reclamos
    sin_tope = base + delta
    puntaje = min(TOPE_INDIVIDUAL, max(PISO_INDIVIDUAL, sin_tope))
    return AjusteIndividual(base, felicitaciones, reclamos, delta, sin_tope, puntaje)


@dataclass(frozen=True)
class AlertaTrimestral:
    """Evaluación de reclamos de un funcionario en el trimestre elegido.

    La alerta la informa el Delegado a RRHH; este módulo no envía correos.
    """
    trimestre: Trimestre
    reclamos: int
    reclamos_previos: int
    motivo: str

    @property
    def hay_alerta(self):
        return bool(self.motivo)


def evaluar_alerta(trimestre, reclamos, reclamos_previos):
    """Alerta si hay ≥2 reclamos en el trimestre o ≥1 ahora y ≥1 en el anterior.

    Un trimestre actual vacío no alerta aunque el anterior tenga reclamos: la
    recurrencia se informa en el segundo trimestre consecutivo, no después.
    """
    if not isinstance(trimestre, Trimestre):
        raise ValueError(f'trimestre inválido: {trimestre!r}')
    _entero_no_negativo('reclamos', reclamos)
    _entero_no_negativo('reclamos_previos', reclamos_previos)
    if reclamos >= RECLAMOS_MISMO_TRIMESTRE:
        motivo = MOTIVO_CONCENTRACION
    elif reclamos >= 1 and reclamos_previos >= 1:
        motivo = MOTIVO_RECURRENCIA
    else:
        motivo = ''
    return AlertaTrimestral(trimestre, reclamos, reclamos_previos, motivo)


@dataclass(frozen=True)
class ReferenciaMeta:
    """Comparación informativa contra una cantidad de referencia; no da puntos.

    Para felicitaciones la referencia es un mínimo (`alcanzada`); para reclamos es el
    máximo deseado (`excedida`). Solo `None` significa que no hay meta: una referencia
    de 0 es válida (máximo deseado de cero reclamos).
    """
    cantidad: int
    referencia: int | None

    @property
    def alcanzada(self):
        return None if self.referencia is None else self.cantidad >= self.referencia

    @property
    def excedida(self):
        return None if self.referencia is None else self.cantidad > self.referencia


def referencia_meta(cantidad, referencia):
    _entero_no_negativo('cantidad', cantidad)
    if referencia is not None:
        referencia = _entero_no_negativo('referencia', referencia)
    return ReferenciaMeta(cantidad, referencia)
