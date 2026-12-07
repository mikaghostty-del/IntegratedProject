# Integración del Tubo con el catálogo comunal
Worktree `feature/tubo-mejoras`. Conservar los cambios previos del indicador de cupo aparte.

## Specs
- S1: «formalizar los campos para crea una activiad y la activiadad que ingresa al tubo».
- S2: «tambien falta conectar el modulo de organizaciones comunales con las actividades e inputs, la idea es que los campos muestren sugerencias de autocompletado con la informacion del sistema.»
- S3: «tambien la revision quiero eliminar los criterios de la gestion ya que estan de sobra.» Aclaración aprobada: «Quitar los selectores y eliminar ambas exclusiones».

- S4: «te paso el nuevo diseño de la vista registrar actividad https://stitch.google.com/preview/17513932369251943617?node-id=de9363e8ec6647c59e143d411ec805f6
quiero que apliques el mismo diseño con iconos distribucion, solo cambia los colores de fondo a los del sistema.»

- S5: «revisa los textos como este "La fecha define el destino: actividad realizada o solicitud futura en El Tubo. La evidencia aprobada requiere además una decisión de puntaje del delegado para sumar a las metas." definamos bien la logica de los campos con los requerimientos solicitados». Decisión: «Solo vincular organizaciones del catálogo».
- S6: «aplica los cambios revisa que el calendario salga en español con los select».

- S7: «borra este titulo "Actividad realizada
Se registrará con código automático. Los datos municipales solo se usan en solicitudes futuras."
el select de fecha deja el calendario anterior,»
- S8: «registre una actividad al tubo pero no salio en el tubo, quedo solo en mis actividades.»
- S9: «quiero que revises las reglas de cada input de los formularios,para actividad y tubo. tambien agrega un input de territorio si hay una organizacion elegida que el territorio se seleccione automaticamente.
si la actividad no tiene contacto y numero no tiene puntaje esa es un requerimiento explicito.»

## Tasks
- T1 [S2] Parcial — consultas de sugerencias acotadas por delegación y vigencia; inline; Risk: item 2; verificación independiente y commit pendientes.
- T2 [S1–S2] En curso — primera entrega: vínculo opcional, validación y persistencia en registro unificado, nueva solicitud y conversión; segunda entrega: autocompletado visible, asignación, entrega, corrección y consulta; commits pendientes.
- T3 [S3] En curso — retirar criterios de captura, revisión y cálculo, preservar historial y verificar avance para actividad normal y del Tubo; commit pendiente.

- T4 [S4] En curso — aplicar la referencia de Stitch al ingreso del funcionario sin sustituir datos reales ni reglas; commit pendiente.

- T5 [S5–S6] Verificado — textos, campos y fecha en español en Registrar actividad; worker por contexto; commit pendiente.

- T6 [S7, S9] Verificado por pruebas HTTP — calendario nativo, textos y guía de reglas; worker, commit pendiente.
- T7 [S8] Parcial (falta verificación independiente) — visibilidad de actividades publicadas sin esperar la aprobación, con privacidad; worker, commit pendiente.
- T8 [S9] Parcial (falta verificación independiente) — territorio en actividad y solicitud y autocompletado; worker, commit pendiente.

## Log
- L1: «inicia la integracion de la planificacion tubo mejoras».
- L2: Aclaración de alcance del plan aprobado: se mantienen evidencia aprobada y decisión favorable de puntaje por separado. No hay vinculación inferida de históricos ni acceso a contactos de otras delegaciones. No publicar ni aplicar migraciones a una base activa.
- L3: T1: tras corregir los datos de prueba, RED 2 errores `NoReverseMatch`; GREEN 2/2 contra SQLite en memoria y `git diff --check` sin errores. El verificador independiente no ejecutó pruebas: su preparación no admite linked worktrees. No hay aprobación independiente.
- L4: Regresión `organizacion.tests` (job-3): 287 pruebas, 24 errores en importación y migración de Organizaciones, incluido `NOT NULL constraint failed: cuentas_usuario.contrasena_temporal`. Dos casos representativos reproducidos en el commit base intacto `50eab07` (job-4, exit 1: 2 errores). No modificar migraciones ajenas al Tubo.
- L5: T2 backend implementado: vínculos opcionales validados, instantánea de nombre, conversión y compatibilidad del POST previo. Once pruebas focalizadas aprobadas por el escritor y sin deriva de migraciones. Queda pendiente la verificación independiente. Migración `0012_vinculo_comunal` no aplicada a la base activa.
- L6: El autocompletado ya se renderiza en el ingreso unificado y en nueva solicitud del delegado. Verificación conjunta: 14 pruebas aprobadas, `node --check` y `git diff --check` sin errores. Sin prueba interactiva en navegador. Faltan asignación, entrega y corrección.
- L7: El resumen y detalle de solicitudes muestran la organización guardada y conservan la junta histórica como respaldo. La búsqueda por organización respeta el alcance de delegación. Pasaron 7 pruebas focalizadas (repetidas por el padre) y 62 de regresión de Agenda ejecutadas por el escritor.
- L8: Vínculos integrados en asignación, entrega y corrección. Pasaron 18 pruebas focalizadas (repetidas por el padre); el escritor verificó 68 de preservación. Falta verificación independiente y prueba interactiva.
- L9: T3 implementado sin eliminar columnas históricas: captura y revisión sin tipo ni beneficiario, puntaje sin esas exclusiones. El escritor observó 9 pruebas nuevas aprobadas; la regresión del contrato anterior (job-6) mostró 7 fallos y 1 error antes de actualizar sus expectativas. Tras adaptar las pruebas al contrato aprobado, el escritor verificó 31/31, incluida la prueba de concurrencia. Verificación conjunta (job-7): 70 pruebas aprobadas en SQLite en memoria y `git diff --check` sin errores; solo dos avisos de finales de línea. No equivale a suite completa.
- L10: Ego Lite, con SQLite temporal: el formulario del funcionario solo sugirió la organización local. Se detectó que escoger el contacto llenaba el teléfono, pero no el nombre. Se añadió el llenado del nombre sin sobrescribir datos manuales. El recheck sin caché (job-15, exit 0) confirmó el nombre, el teléfono y la conservación de valores manuales. No se probó el envío desde el navegador. Se cerró la sesión de prueba y se detuvo el servidor aislado.
- L11: T4: referencia Stitch inspeccionada; tres tarjetas, iconos locales, cupo real y resumen adaptado con fondos del SGR. RED por estructura nueva ausente; GREEN 6/6, `node --check` y `git diff --check` aprobados. Capturas en Ego Lite a 1440 y 390 px, sin desbordamiento horizontal. Vista previa local en 8351 con base temporal; regresión de registro, fechas, campos municipales y cupo (job-22): 28/28 aprobadas.
- L12: T5 implementado: selectores Día/Mes/Año, meses en español, ayudas por sección, eliminación de Junta de vecinos en el nuevo ingreso sin alterar históricos ni POST ISO previos. RED observado, GREEN 21/21; Ego Lite (job-26) verificó Día/Mes/Año, los 12 meses en español y el modo futuro con contacto obligatorio; vista abierta en 8352. Regresión inicial (job-23): 40/41, por una aserción atada al atributo `min` del control nativo. La prueba ahora verifica el rechazo sin cambios del día anterior al límite y que se acepta toda la semana por los nuevos selectores. Revalidación (job-27): 41/41 aprobadas; `node --check` y `git diff --check` sin errores.
- T6: 36 pruebas aprobadas (job-28); se restauró calendario nativo y se comprobó exclusión por falta de cualquiera de los dos datos de contacto.
- T7: RED 3 fallos y GREEN 17/17; regresiones del escritor: 108 en Agenda y 62 en registro. Verificación independiente pendiente.
- T8: territorio opcional compartido, canónico desde la delegación de una organización vinculada, manual sin organización; la conversión lo conserva. RED 9 fallos/errores, GREEN 17/17 y comprobación conjunta T7–T8 (job-29) 34/34, sin deriva de migración y con sintaxis JS y diff correctos. El verificador independiente no ejecutó pruebas: su preparador rechazó el worktree enlazado.
