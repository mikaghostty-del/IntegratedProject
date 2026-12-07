# Beneficios por delegación — Evaluación 3
Rama `feat/beneficios-metas-integracion`. Flujo objetivo en `docs/evaluacion-3/beneficios-flujo-objetivo.md`.
Mantener los cambios locales previos, sin publicar, desplegar ni migrar bases reales o demos activas.

## Specs
- S1: «el coordinador, administrador crea un beneficio, lo pueden asignar a una delegacion o todas, el delegado tambien puede hacer un beneficio solo dentro de su delegacion».
- S2: «el delegado asigna al cargo y/o funcioario que inscribe.»
- S3: «Inscribir dentro de su delegación»; para el alta de los demás roles: «Mantener también el alta directa de los otros roles».
- S4: «una vez terminado el beneficio el sistema crea una actividad del funcionario usando el sistema que tenemos de actividad q existe y tambien puede subir una evidencia, despues el delegado revisa la actividad y puede asignar el punto.» Decisiones: «Cierre manual del Delegado», «Una por funcionario que efectivamente inscribió» y «Constancia automática y adjunto opcional».
- S6: «Que lo elija el Delegado al cerrar (recomendado)» (ítem compatible por cada cargo participante).
- S5: «validar y entregar esas son tareas del funcionario, dejemos el sistema lo más simple ya que este requierimiento no entra al sistema.»

## Tasks
- [ ] T1 · S1–S2 · Esquema aditivo implementado; falta verificación independiente (el preparador no admite worktrees) · Risk: item 1 (migración) · commit pendiente.
- [ ] T2 · S1–S2 · Servicios internos, formularios, habilitaciones y opciones de listado/reporte conectados bajo interruptor; verificación independiente pendiente · Risk: item 2 (permisos) · commit pendiente.
- [ ] T3 · S2–S3, S5 · Alta directa con cobertura, autor y cupos/duplicados implementada bajo interruptor; validar/entregar permanece solo para historial; verificación independiente pendiente · Risk: item 2 (permisos) · commit pendiente.
- [ ] T4 · S4–S6 · Cierre por cobertura implementado, ítem por cargo, una actividad por autor Funcionario; verificación independiente pendiente · Risk: item 4 (concurrencia) · commit pendiente.
- [ ] T5 · S4 · Evidencia complementaria y puntaje conectados a la revisión; verificación independiente pendiente · Risk: item 3 (contrato compartido) · commit pendiente.
- [ ] T6 · S1–S5 · Ensayo aditivo poblado en SQLite y 3 carreras en MySQL 8.4 aprobados; verificación independiente pendiente · Risk: item 1 (preservación del historial) · commit pendiente.
- [x] T7 · S3–S4 · Historias, criterios y diagramas alineados con el alta directa de los cuatro roles; sin actividad por altas administrativas · Risk: none · `afe3ede` (corte documental local).

- [x] T9 · S1–S6 · Evidencia local incorporada al informe de Evaluación 3, separada del despliegue · Risk: none · `a22bcf6`.

## Integración por etapas
- T2, T3 y T5 con `BENEFICIOS_FLUJO_DELEGACION` desactivado por defecto; no activar una etapa suelta en la demo ni en producción. La inscripción nueva se vincula explícitamente con la cobertura, sin reclasificar inscripciones históricas.

- [ ] T8 · S4–S5 · Reporte nuevo de inscripciones sin cifras de entrega, histórico preservado; verificación independiente pendiente · Risk: item 3 · commit pendiente.

## Log
- L1: «comienza la implentacion».
- L2: La auditoría indicó conservar el bloqueo de festividad como primer bloqueo de alta/cierre; no inventar cobertura ni cerrar asignaciones históricas durante la fase aditiva. Se parte de `586b2c6` con cambios previos de UI y documentación sin commit.
- L3: T1: RED importación ausente, luego tablas ausentes; GREEN 18 pruebas de modelos y 62 regresiones. El padre repitió las 80 pruebas en SQLite en memoria, todas verdes, y `makemigrations --check --dry-run` no detectó diferencias. Verificador `mwo7flt6-q-ahdu`: 0 pruebas, fallo del preparador `unsupported repository: ordinary single-root Git directory required`. T1 no está cerrado. T7 es independiente de la migración.
- L4: «sigue». T6 añade `beneficios/tests/test_migracion_cobertura.py`: avance `0007→0008` y reversión a `0007` en SQLite poblado con datos ficticios. Conserva altas directas y ligadas a una asignación antigua abierta, no infiere coberturas y retira sus tres tablas al revertir. 21 pruebas enfocadas aprobadas y esquema sin diferencias; job-43 terminó con 440 pruebas de Beneficios aprobadas en SQLite en memoria. El ensayo MySQL y el verificador independiente de T1 siguen pendientes.
- L5: «continua». T2 añade `beneficios/coberturas.py` y `beneficios/tests/test_servicio_coberturas.py`: alta y cobertura atómicas; habilitación por cargo/persona y auditoría; las delegaciones inactivas conservan sus habilitaciones sin que surtan efecto. «Todas» materializa las delegaciones activas al crear. RED módulo ausente y después dos fallos para delegación inactiva; GREEN 63 pruebas enfocadas y esquema sin diferencias. Verificador `mwo8ayyp-v-4075`: inspección estática, 0 pruebas por limitación conocida de worktree. Sin conexión a rutas ni formularios.
- L6: «termina la implementacion». T2 ya conecta alcance, habilitaciones y filtros bajo el interruptor; 31 nuevas pruebas y 123 regresiones reportadas por el escritor. T5 incorpora adjunto privado complementario; 24 pruebas y 329 en Actividades reportadas por su escritor. T3 conecta inscripción directa y agrega 0009 nullable sin backfill; 33 pruebas enfocadas y suite de Beneficios 539 aprobadas por el escritor. Padre: 88 pruebas T2/T3/adjunto aprobadas, sin drift. Pendientes: revisión independiente, enlace desde Mis actividades y cierre por cobertura. El modelo Actividad requiere un ítem compatible con cargo y delegación:
- L7: usuario seleccionó «Que lo elija el Delegado al cerrar (recomendado)»; el ítem se elige para cada cargo participante.
- L8: T4/T5 integrados: cierre con snapshot del rol que inscribió, generación de una actividad por Funcionario y acceso a adjunto desde Mis actividades; la revisión existente decide puntaje. T8 agrega reporte de cobertura sin entrega. 36/16/15 pruebas nuevas aprobadas por escritores, 67 pruebas enfocadas aprobadas por el padre. `mwoacozc-14-k5rz`: 0 pruebas independientes, worktree no soportado; su observación estática sobre instantáneas produjo lecturas de la inscripción/cierre bajo bloqueo (validación MySQL en job-48).
- L9: job-44 ejecutó 1918 pruebas; 5 errores de `InvalidMigrationPlan` al revertir indicadores 0003 porque cierre 0010 dependía de esa copia de metas sin necesitarla. Se corrigió a la migración que crea `Item`, indicadores 0001. 7 pruebas de ambas migraciones aprobadas y ensayo SQLite con actividad, evidencia y punto históricos intactos. Suite integral corregida en job-45. Interruptor configurable por entorno, desactivado por defecto; ni demo ni base real se migraron.
- L10: job-47 migró la base desechable MySQL 8.4 pero las 3 carreras fallaron por `NameError` de `connection` en la guarda nueva. Corregida la importación; 74 pruebas enfocadas SQLite aprobadas y esquema sin drift en el estado posterior.
- L11: job-48 terminó con código 0: migración hacia adelante en MySQL 8.4 desechable y 3 carreras aprobadas con `REPEATABLE READ` (alta antes del cierre incluida, alta después del cierre rechazada y último cupo global respetado). MySQL advierte `models.W036` por la restricción condicional existente de `CorreccionActividad`. Fue una ejecución propia, no independiente.
- L12: job-45 terminó con código 0 en SQLite aislado: 1934 pruebas, 1 omitida, 0 errores. La suite arrancó antes de los últimos cambios de bloqueo; esos cambios quedaron cubiertos por las 74 pruebas enfocadas del estado posterior y las 3 carreras de MySQL 8.4. Sigue pendiente la verificación independiente; no se habilitó ni publicó el flujo.
- L13: «sigue con una prueba en ego lite». Job-49: servidor local 8021 con nueva SQLite y medios separados bajo `.venv/ego-cobertura-*`. En Ego Lite, espacio 15: Delegado habilitó Cargo demo, Funcionario inscribió `INS-2026-000001` sin selector de asignación, Delegado eligió el ítem y cerró A; se creó `ACT-2026-000001` pendiente. Se aprobó la evidencia principal, se guardó la decisión Puntúa y la meta del Funcionario mostró 1/1. El adjunto complementario no se subió en esta prueba. Espacio conservado en el inicio del Funcionario.

- L14: «dale sigue». Ego Lite 8021: Funcionario subió y descargó un PNG ficticio; Delegado B recibió HTTP 404; Delegado A descargó desde la decisión guardada. Las dos descargas coincidieron con el original. El reporte de A mostró 1 inscripción, cierre registrado y 1 constancia, sin columnas de entrega. Se dejó abierto el reporte.

- L15: «sigue con 1. y 2.». En Ego Lite 8021, el Delegado A creó «Beneficio prueba formulario Ego» desde Nueva festividad. El selector ofreció solo su delegación y el formulario redirigió a Habilitar inscripción con la cobertura 3 preseleccionada. Suite integral en SQLite en memoria: job-52 terminó con 1937 pruebas, 4 omitidas y ningún error, antes de los ajustes posteriores de UI.

- L16: «sigue con lo que falta». Se agregó la sección 4.6 al informe de Evaluación 3 en `a22bcf6`; ancla, enlace y separación del despliegue verificados. Suite integral posterior a los ajustes de UI iniciada en job-58. Sin cambios de aplicación ni base real en este paso.
- L17: «sigue con el commit despues merge a main». Autorizados el commit del candidato en la rama de integración y el avance local de `main`, sin publicar. La integración se condiciona al resultado de job-58.
