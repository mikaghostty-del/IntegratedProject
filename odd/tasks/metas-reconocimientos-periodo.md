# Metas de felicitaciones y reclamos
Base: main cba833d. Riesgo: item 1 (retiro de configuraciones trimestrales por migración).

## Specs
- S1: «debemos incorporar estas metas como un items de metas por defecto cada funcionario tendra un item felicitaciones, otro de reclamos. las metas de felicitacioes y reclamos usan el mismo periodo que tenemos en el sistema.»
- S2: «Sin ponderación propia (recomendado)»
- S3: «Retirar pantallas y borrar los valores antiguos»

## Tasks
- T1 — S1–S2 — Integrar ambos ítems fijos en metas individuales usando Periodo, sin cambiar el puntaje — inline — verificada en `dc4d94f`.
- T2 — S3 — Retirar pantallas y configuraciones trimestrales; comprobar preservación de registros y respaldos — worker + verificación independiente — verificada en `586f4f5`, con prueba de respaldo ampliada en `aab0bcf`.

## Log
L1:
> organizacion/felicitaciones-reclamos/metas/nueva/
> organizacion/felicitaciones-reclamos/metas/
> debemos incorporar estas metas como un items de metas por defecto cada funcionario tendra un item felicitaciones, otro de reclamos. las metas de felicitacioes y reclamos usan el mismo periodo que tenemos en el sistema.

L2: «Sin ponderación propia (recomendado)»; «explica mejor esa parte si es antiguo mejor borralo del sistema».
L3: «Retirar pantallas y borrar los valores antiguos»; se retiran solo las metas de trimestre, no los registros, respaldos ni el ajuste +10/−30.

L4: T1 RED 2 fallos esperados → GREEN 2; T2 RED → GREEN 65; suite de agenda, organización, indicadores y cuentas: 994 con 1 omitida. Verificación independiente confirma límites inclusivos del período, puntaje y alerta sin cambios. En `aab0bcf`, 8 enfocadas y 6 de retiro independientes aprobadas; la migración elimina solo la tabla trimestral y conserva campos y bytes del respaldo. Sin migración sobre la demo en ejecución ni sobre la base compartida.
