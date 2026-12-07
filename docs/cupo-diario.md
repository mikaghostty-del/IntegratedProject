# Hasta siete cargas por funcionario y día

Cada actividad nueva o solicitud futura consume un cupo del funcionario destinatario, incluso sin evidencia o sin puntaje. Las asignaciones del delegado usan ese mismo cupo. El día de carga se calcula en `America/Santiago`, no desde la fecha editable de la actividad. Sábado y domingo tienen cupos independientes.

En **Mi ficha personal**, el funcionario ve el límite diario y cuántas cargas le quedan al abrir o recargar la página. El indicador incluye las solicitudes del Tubo y las asignaciones del delegado; consultarlo no consume cupo.

## Al ingresar

- Las primeras siete cargas válidas se admiten por los servicios canónicos.
- La octava muestra: «El funcionario alcanzó el límite de 7 registros por día de carga.» No crea registros ni guarda fotos.
- Ante contención SQLite puede mostrarse: «El cupo está siendo utilizado. Recargue antes de reintentar.» No hay reintentos automáticos.
- Convertir una solicitud, entregar evidencia, revisar o corregir no consume otro cupo. Retirar una actividad del listado tampoco devuelve cupos.

## Persistencia y compatibilidad

`CupoDiario` tiene una fila única por destinatario y día, con actualización condicional y restricción máxima de siete. La reclamación y la creación ocurren en la misma transacción antes del almacenamiento de archivos. Una colisión de escritura revierte la operación y se comunica como validación, no como error 500.

Al inicializar un día se cuentan las actividades originales y solicitudes ya creadas ese día; las actividades derivadas de solicitudes se excluyen para no duplicar cargas. Si ya hay siete o más, se rechaza la nueva carga sin borrar ni modificar las anteriores. No se reconstruye historial de decisiones. La cuota se aplica en `guardar_ingreso`, `asignar_actividad` y `gestion_solicitudes.registrar`, no en `Actividad.save`: la conversión conserva su exención.

La migración `0006_cupo_diario` crea únicamente la estructura del contador; no altera registros existentes. Debe aplicarse mediante el procedimiento de despliegue autorizado; estas pruebas no migran bases reales. El cierre semanal se valida antes de reclamar cupo para actividades originales: cada semana de lunes a domingo puede cargarse hasta el lunes siguiente inclusive, sin prórroga por feriado. Desde el martes solo se admite la semana actual. Los períodos abiertos existentes siguen siendo obligatorios; evidencia, correcciones y conversiones no quedan sujetas a este cierre.

## Verificación focalizada

`actividades.tests.test_cupo_diario` prueba ingreso HTTP mixto, destinatarios independientes, asignación delegada, rechazo sin archivos, datos originales, fines de semana y medianoche local, exenciones y conexiones SQLite simultáneas. Usa base de pruebas y medios temporales.

Véase la [política acordada](requerimientos-octubre-2026.md#qué-operaciones-consumen-cupo-diario). El cierre semanal complementa el cupo diario; no lo sustituye. Consulte la [guía de ingreso](ingreso-funcionario.md) para ejemplos del plazo.
