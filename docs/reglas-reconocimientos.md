# Reglas de puntaje individual por felicitaciones y reclamos

Este documento describe el cálculo puro de `agenda/reconocimientos.py`: cómo una felicitación o un reclamo ajustan el puntaje de un funcionario y cuándo corresponde una alerta trimestral. La interfaz, los selectores y los correos no forman parte de este módulo.

## Puntos y porcentajes no son lo mismo

El puntaje se calcula en `agenda/cumplimiento.py` con evidencias aprobadas contra la meta exigida, tope de 120 % y ponderador, y esa fórmula no cambia. Desde las asignaciones individuales, Mi cumplimiento, el detalle de funcionario y el tablero del equipo usan la **base personal**: la meta y el avance propios de cada persona. La pantalla Metas y el resumen de delegación conservan el agregado del cargo.

El ajuste individual es un **puntaje en puntos porcentuales** sobre una copia de esa base personal, solo para el funcionario que tiene los registros:

- cada felicitación suma **10 puntos**;
- cada reclamo resta **30 puntos**;
- el resultado se acota a **[0, 120]**.

La frase del requerimiento «los reclamos restan 30 %» se implementa como 30 puntos sobre la escala 0–120, tal como confirman los ejemplos aprobados: base 80 con un reclamo da 50, no 56. Un reclamo no resta el 30 % de la base ni afecta a los compañeros de cargo.

Los puntos se aplican **por registro**, de forma aditiva e independiente de la meta: dos felicitaciones y un reclamo sobre base 80 dan `80 + 20 − 30 = 70`. El orden de carga no cambia el resultado.

## Fórmula

```text
delta   = 10 × felicitaciones − 30 × reclamos
sin_tope = base + delta
puntaje  = min(120, max(0, sin_tope))
```

Se usa `Decimal` en todo el cálculo: `base 80,5` con una felicitación da `90,5` exacto, sin error binario. `AjusteIndividual` expone `base`, `delta`, `sin_tope` y `puntaje`, y la propiedad `recortado` indica si el límite [0, 120] cambió el resultado.

| Caso | base | felicitaciones | reclamos | delta | puntaje |
| --- | --- | --- | --- | --- | --- |
| Felicitación | 80 | 1 | 0 | +10 | 90 |
| Reclamo | 80 | 0 | 1 | −30 | 50 |
| Mixto | 80 | 2 | 1 | −10 | 70 |
| Piso | 10 | 0 | 1 | −30 | 0 |
| Techo | 110 | 2 | 0 | +20 | 120 |

Las cantidades deben ser enteros no negativos; cualquier otro valor levanta `ValueError`.

## Trimestres calendario

`trimestre_de(fecha)` devuelve el trimestre calendario del registro. `Trimestre` expone `inicio`, `fin`, `etiqueta` (`Q1 2025`), `clave` (`2025-Q1`), `siguiente`, `anterior` y `contiene(fecha)`. El trimestre anterior de `Q1` es `Q4` del año anterior, de modo que la adyacencia Q4 → Q1 se evalúa igual que cualquier otro par.

## Alerta trimestral de reclamos

`evaluar_alerta(trimestre, reclamos, reclamos_previos)` evalúa **un** funcionario en el trimestre elegido:

- `concentracion`: 2 o más reclamos en el mismo trimestre;
- `recurrencia`: 1 o más reclamos en el trimestre y 1 o más en el anterior; se informa en el segundo trimestre consecutivo;
- sin alerta (`motivo` vacío): un solo reclamo sin antecedente, o un trimestre actual vacío.

Un trimestre actual **vacío suprime la recurrencia** aunque el trimestre anterior tenga reclamos: la alerta se informa en el segundo trimestre consecutivo, no después. Cuando se cumplen ambas condiciones se informa `concentracion`, que es la más fuerte. Si hay dos trimestres con reclamos pero no son consecutivos, no hay recurrencia: el llamador entrega el conteo del trimestre anterior, no el de dos trimestres atrás.

La alerta es para que el **Delegado informe a RRHH**. El módulo no envía correos y no tiene efectos sobre la base de datos; una prueba fija que el buzón queda vacío.

## Metas de referencia

Cada funcionario tiene dos **ítems fijos**, uno de felicitaciones y otro de reclamos, que usan el **mismo período** del sistema y **sin ponderación propia**. La meta es una **cantidad de referencia** guardada en `indicadores.MetaReconocimientos`: felicitaciones esperadas como mínimo y reclamos deseados como máximo, ambos opcionales. `referencia_meta(cantidad, referencia)` solo compara (`alcanzada`, `excedida`) y devuelve `None` cuando no hay meta, es decir, cuando la referencia es `None`. Una referencia de `0` es válida y no significa ausencia: un máximo deseado de 0 reclamos se cumple con 0 reclamos (`excedida` es `False`). Las metas **nunca** dividen, multiplican, recortan ni habilitan puntos, y tampoco generan alertas propias: no se inventan umbrales a partir de ellas.

## Responsabilidades del llamador

El módulo recibe conteos ya filtrados y no mezcla personas:

- cuenta felicitaciones y reclamos de **un** funcionario, según la fecha de cada registro;
- elige el trimestre seleccionado y calcula los conteos del trimestre y del anterior;
- filtra los registros informativos antiguos: los registros previos a estas reglas no tienen puntaje, no se reasignan y no se borran;
- conserva las reglas de período de reporte vigentes y no escribe en la base.

## Integración en la interfaz

`organizacion/felicitaciones_reclamos.py::registros_puntuables(periodo)` es la lectura canónica de registros que cuentan: excluye los registros históricos sin funcionario, exige respaldo formal en las felicitaciones y acota por las fechas del período de reporte seleccionado. La usan el puntaje individual y la comparación de los ítems fijos del período, de modo que ambas pantallas cuentan lo mismo.

`agenda/reconocimientos_selectores.py` es el llamador de producción. Solo lee:

- `conteos_por_grupo(pares, periodo)` agrupa en **una** consulta agregada por lote de `(funcionario, delegación)`; la delegación del registro debe coincidir con la informada, de modo que un funcionario trasladado no arrastra los registros de su delegación anterior;
- `ajuste_de_conteos(base, conteos)` aplica la fórmula única del ajuste a conteos ya filtrados de una persona;
- `ajuste_de_funcionario(...)` devuelve base, felicitaciones, reclamos, delta, resultado acotado y, para una persona, la comparación con sus ítems fijos del período (`MetaReconocimientos`); en las vistas de equipo se omite la meta (`incluir_meta=False`) para no agregar consultas por persona;
- `alertas_reclamos(actor, hoy=None)` devuelve las alertas del trimestre calendario actual solo para el Delegado y solo en su delegación activa, con el conteo del trimestre anterior para la recurrencia.

La comparación de metas se acota al **período seleccionado** y a la **delegación vigente** del funcionario: la meta se lee de `MetaReconocimientos` para ese funcionario y ese período, y los conteos usan la misma regla de registros que el puntaje. Tras un traslado, la meta sigue al funcionario pero no se muestran los conteos de la delegación anterior, y un máximo de `0` sigue siendo una referencia válida. Las pantallas trimestrales de metas y su tabla de configuración se retiraron (`organizacion.0013_retiro_metas_trimestrales`): los registros, sus respaldos y las reglas de puntaje y de alertas permanecen intactos.

La base personal se calcula en `agenda/cumplimiento.py` con las filas de `indicadores.asignaciones` y los avances propios de cada persona; `agenda/selectores.py` aplica el ajuste individual sobre ese total y el total del equipo es el promedio de los totales individuales, nunca el avance de un compañero. `agenda/resumenes.py` aplica la misma base personal a la fila nominal del resumen de delegación, con las filas y los avances propios combinados en lote y el lote agregado de `conteos_por_grupo` (sin consultas por persona); las tarjetas de cargo y de delegación son promedios de esos resultados individuales. Las plantillas muestran «Base propia del funcionario», «Ajuste individual» y «Resultado individual (límite 0–120)» en Mi cumplimiento, en el detalle de funcionario, en el tablero del equipo y en la tabla de funcionarios del resumen de delegación, donde «Cumplimiento del cargo» también es el resultado propio de esa persona; la página de metas sigue mostrando la plantilla del cargo.

Las alertas se presentan en la campana de avisos (que conserva los avisos de plazo) y en el listado de felicitaciones y reclamos. El texto identifica al funcionario y el motivo e indica informar a RRHH; no se envía correo y no se amplía el alcance a Funcionario, Coordinador ni Administrador.

## API

```python
from agenda.reconocimientos import ajuste_individual, evaluar_alerta, referencia_meta, trimestre_de

ajuste = ajuste_individual(base=80, felicitaciones=1, reclamos=0)   # 80 → 90
ajuste.puntaje, ajuste.delta, ajuste.base, ajuste.recortado          # 90, 10, 80, False

trimestre = trimestre_de(registro.fecha)                            # Q2 2025
alerta = evaluar_alerta(trimestre, reclamos=1, reclamos_previos=1)  # motivo='recurrencia'
alerta.hay_alerta, alerta.trimestre                                 # True, Q2 2025

meta = referencia_meta(cantidad=3, referencia=4)                    # alcanzada=False
meta = referencia_meta(cantidad=0, referencia=0)                    # máximo 0: excedida=False
meta = referencia_meta(cantidad=1, referencia=0)                    # excedida=True
meta = referencia_meta(cantidad=3, referencia=None)                 # alcanzada=None
```

## Comprobación

Con `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`, `DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1` y `DJANGO_MAIL_MODE=console`:

- `python manage.py test agenda.tests.test_reconocimientos --verbosity 1`: 28 pruebas de `SimpleTestCase` sobre las funciones públicas, sin base de datos.
- `python manage.py test agenda.tests.test_reconocimientos_integracion --verbosity 1`: integración por HTTP del resultado individual y de la comparación con los ítems fijos del período, y de la alerta del listado R7.
- `python manage.py test organizacion.tests.test_retiro_metas_trimestrales --verbosity 1`: rutas trimestrales retiradas y migración que conserva registros y respaldos.
- `python manage.py test agenda.tests.test_resumenes --verbosity 1`: fila nominal global y tarjetas de cargo y delegación con el resultado individual y la base propia de cada funcionario, además de las consultas constantes.
- `python manage.py test cuentas.tests.test_alertas_reconocimientos --verbosity 1`: alertas de la campana del Delegado.
- `python manage.py test agenda.tests.test_tope_cumplimiento --verbosity 1`: el resultado individual convive con el tope de 120 % del cargo.
- `python manage.py test agenda.tests.test_portal.CalculoIndividualTests --verbosity 1`: cinco casos por HTTP del resultado personal: metas propias distintas en el mismo cargo, persona sin asignación propia con la compañera intacta, tope de 120 % por persona, traslado sin avance resucitado y promedio de resultados individuales en el tablero.

El módulo puro no se apoya en la base ni en la interfaz; la integración se prueba siempre por la interfaz pública, nunca por funciones internas del selector.
