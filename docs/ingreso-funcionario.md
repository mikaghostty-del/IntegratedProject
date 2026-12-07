# Un solo ingreso para el Funcionario

Esta guía describe el comportamiento implementado. Ya se aplica el [límite de siete registros diarios](cupo-diario.md), incluidas las solicitudes futuras y cargas del delegado para el mismo funcionario. Se aplica el cierre semanal de los [requisitos de octubre de 2026](requerimientos-octubre-2026.md): semanas de lunes a domingo, cargables hasta el lunes siguiente inclusive, incluso si es feriado, según la fecha local de America/Santiago.

Use **Registrar actividad** desde el menú, inicio, Mi cumplimiento, Mis actividades o El Tubo. La fecha elige el destino; no hay un segundo menú para actividades futuras.

## Registrar

| Fecha elegida | Resultado |
|---|---|
| Fecha realizada de una semana aún cargable | Actividad con código automático, dentro de un período abierto. |
| Posterior a hoy | Solicitud en El Tubo con esa fecha límite, aunque quede fuera del período. |
| Semana cerrada desde el martes siguiente o fecha inválida | Error sin crear registros ni guardar fotos. |

El ítem debe estar activo y corresponder al cargo y delegación de la persona autenticada. No se permite elegir otro responsable. Para una solicitud futura, el contacto es obligatorio; la acción y la dependencia se conservan como avance en El Tubo. Junta de vecinos y dependencia externa requieren fecha futura para no perder datos que una actividad realizada no puede almacenar.

Para una actividad realizada, **Guardar actividad** registra sin mostrarla en el Tubo; **Guardar e ingresar al Tubo** registra una sola actividad y la incluye en el listado. Ambos usan el mismo ingreso canónico, sin duplicar solicitudes ni actividades. Con JavaScript y fecha futura se muestra una sola acción: **Ingresar solicitud al Tubo** (`accion_guardado=tubo`). Sin JavaScript, cualquiera de los dos botones conserva el flujo de solicitud en el Tubo.

Los POST antiguos sin botón conservan `ingresa_agenda` para actividades realizadas. Con fecha futura, esa casilla marcada sigue produciendo un error sin guardar datos ni fotos: desmárquela, porque las solicitudes ya ingresan al Tubo. No combine la casilla antigua con los nuevos botones; una acción desconocida también se rechaza.

El lunes 12 de octubre de 2026 se admiten las actividades del 5 al 11, incluidos sábado y domingo. El martes 13 ya no se admiten: la fecha mínima es el lunes 12. No hay prórroga por feriado. El rechazo ocurre antes de reclamar cupo diario o guardar fotos, también en la asignación del delegado y el POST antiguo.

## Formulario guiado en una página

La fecha usa el calendario nativo del navegador (S7): el control `type="date"` con la fecha inicial de hoy en el servidor y un atributo `min` que marca el lunes del mínimo semanal (en el lunes en curso, la semana anterior). Los selectores Día/Mes/Año del selector español se retiraron; el servidor sigue decidiendo la validez. Una fecha imposible (por ejemplo 30 de febrero, escrita a mano) produce el error en español «Ingrese una fecha válida.» conservando los demás campos; una fecha ausente pide «Ingrese una fecha.». La ayuda corta del campo explica el plazo semanal y el destino de la fecha futura; la tarjeta de destino (**Actividad realizada** / **Solicitud futura**) se retiró: el modo de la fecha queda reflejado solo en el botón y el pie. La comparación de destino usa la fecha local del servidor (`form.hoy`), no el reloj UTC del navegador. El mínimo semanal y la validación del servidor siguen vigentes.

La información se reparte por tema (S5): la cabecera es corta («Registra una actividad realizada o ingresa una solicitud en El Tubo.»), la tarjeta 1 se llama **Fecha, ítem y descripción**, la tarjeta 2 **Datos de la solicitud**, la píldora del cupo muestra el resto y aclara que las solicitudes también consumen el cupo, y la regla de evidencia y puntaje se explica una sola vez, junto al resumen. El JavaScript cambia la etiqueta del avance con el destino: **Acción realizada** para hoy o antes y **Avance inicial** para fecha futura.

Cada etiqueta distingue obligatorio y opcional. Contacto se exige en el navegador solo para fecha futura; el servidor siempre decide la validez. S9: para que una actividad realizada puntúe, el nombre y el teléfono del contacto deben estar completos; falta uno y queda excluida del puntaje (la exención de las constancias de cierre de beneficios no cambia), y la vista lo deja explícito junto al contacto y a la evidencia. El territorio (opcional) usa el mismo input para la actividad realizada y la solicitud futura, sin quedar inhabilitado con fecha pasada; dependencia, origen y área/persona se muestran y habilitan solo para solicitudes futuras. Si se elige una organización comunal del catálogo, el territorio se completa con su valor canónico (el nombre de su delegación) y el servidor guarda ese valor aunque el POST traiga otro texto; sin organización se conserva el texto escrito a mano. El flujo nuevo (botones de guardado) no ofrece ni acepta «Junta de vecinos»: si corresponde, elija la organización comunal del catálogo; los POST históricos sin esos botones (con `fecha` ISO o por la ruta antigua) siguen pasando la validación actual y, tras un rechazo, conservan el dato visible para corregirlo. Alternar la fecha conserva lo escrito en la página, pero no envía esos campos al guardar una actividad realizada. Si abandona la página sin guardar, esos datos no se conservan.

## Contrato de campos

| Campo | Actividad realizada (hoy o antes, semana abierta) | Solicitud futura (Funcionario) | Nueva solicitud del Delegado |
|---|---|---|---|
| `fecha` / `fecha_limite` | Semana cargable; mínimo semanal en el atributo `min` y revalidado por el servidor. | Posterior a hoy: define `fecha_limite`. | Fecha límite futura. |
| `item`, `descripcion` | Obligatorios. | Obligatorios. | Obligatorios; `funcionario` añade el destinatario. |
| `accion` | Acción realizada (opcional). | Avance inicial; se conserva como avance en el Tubo. | El avance inicial entra por `dependencia`. |
| `contacto`, `telefono` | Opcionales para guardar; ambos obligatorios para puntuar: falta uno excluye del puntaje, salvo constancia de cierre de beneficios. | `contacto` obligatorio; `telefono` opcional. | `contacto` obligatorio; `telefono` opcional. |
| `junta_vecinos` | No se ofrece ni se acepta en el flujo nuevo. | Solo POST históricos sin botones de guardado. | Se mantiene en el formulario histórico del Delegado. |
| `territorio` | Opcional; con organización del catálogo el servidor guarda el territorio canónico de esa organización, sin aceptar un texto forjado; sin organización conserva el texto manual. | Opcional; mismas reglas y valor canónico con organización. | Opcional; mismas reglas y valor canónico con organización. |
| `origen`, `area_persona` | Inhabilitados y sin envío. | Opcionales. | Opcionales. |
| `dependencia` | Sin envío: requiere fecha futura. | Se conserva junto al avance. | Opcional. |
| `foto` | Opcional; queda pendiente de revisión. | Opcional; deja la solicitud **Por verificar**. | No aplica; la foto entra después por el flujo de la solicitud. |

Sin JavaScript todos los grupos permanecen visibles, con sus ayudas de destino, y los dos botones originales funcionan. Un POST rechazado mantiene los valores que el servidor conserva y muestra un resumen con enlaces y errores junto a los campos. Con JavaScript el foco va a ese resumen, nunca salta al cambiar la fecha. La fotografía debe seleccionarse nuevamente después de un rechazo, como exige el control de archivo del navegador.

No se muestran cupos restantes ni puntuaciones estimadas. La regla de siete registros diarios es informativa, no un contador de uso. La foto es opcional, con formatos, límite y revisión explicados junto al control. No cambia el cierre semanal, el consumo de cupo, la revisión ni el cálculo de metas.

## Verificación del registro guiado

T5, S5–S6 (`odd/tasks/tubo-mejoras.md`): RED observado con 7 fallos y 1 error estructurales antes de implementar; luego la pareja `test_ingreso_funcionario` + `test_ingreso_diseno` con 21/21 aprobadas en SQLite en memoria, `node --check` sobre el JavaScript y `git diff --check` sin errores. Cobertura nueva: selectores Día/Mes/Año en español con valor inicial, actividad y solicitud creadas por el selector nuevo, fecha imposible con error en español y datos conservados, rechazo de Junta de vecinos en el selector nuevo sin aceptar el registro, cabecera por temas y sin repetición de la regla de metas, cupo con su nota de solicitudes y ausencia del campo Junta de vecinos en la vista.

T8, S9 (`odd/tasks/tubo-mejoras.md`): territorio opcional compartido en el ingreso (actividad y solicitud) y valor canónico con organización del catálogo. RED observado con 8 fallos y errores en `test_territorio_ingreso` más 1 de contrato en `test_sugerencias_actividad`; luego 17/17 aprobadas (con `test_campos_municipales`), `makemigrations --check --dry-run` sin cambios, `node --check` y `git diff --check` sin errores. La migración `0013_actividad_territorio` es aditiva; la base activa no se migró.

Pasaron 27 pruebas focalizadas y 678 de la suite completa, la comprobación de sintaxis JavaScript y la revisión del diff. No se capturó una ejecución RED antes de implementar; las pruebas posteriores no constituyen evidencia retroactiva de test-first.

T6, S7 (`odd/tasks/tubo-mejoras.md`): RED observado con 7 fallos y 1 error antes de restaurar el calendario; luego 36/36 aprobadas en SQLite en memoria, `node --check` y `git diff --check` sin errores. Cobertura nueva: calendario nativo con `min` semanal y fecha inicial, actividad y solicitud del flujo nuevo con botones de guardado, fecha imposible en español con datos conservados, rechazo de Junta de vecinos en el flujo nuevo sin aceptar el registro, ausencia de la tarjeta de destino y de su título retirado, requisito de nombre y teléfono junto al contacto y a la evidencia, y elegibilidad del puntaje verificada por cada dato faltante en `test_puntaje_simplificado`.

Ego Lite comprobó en una base de pruebas en memoria los cambios hoy/futuro: destino y botones correctos, contacto requerido solo para futuro, campos municipales excluidos del envío de actividades realizadas y valores conservados al alternar. El guardado futuro abrió el detalle de una solicitud **Ingresado** con territorio y área persistidos; el guardado de hoy apareció en **Mis actividades**. Se inspeccionaron capturas de escritorio y, tras autorización para completar solo móvil, a 390 px en claro/oscuro: una columna y sin desbordamiento de página. Capturas locales en `design/registro-funcionario/review-desktop-futuro.png`, `review-mobile-light.png` y `review-mobile-dark.png`.

La prueba de navegador sin JavaScript se interrumpió por un timeout CDP y no se repitió; no se afirma que haya pasado. Los errores y la preservación de campos sí están cubiertos por las pruebas HTTP. No se hizo una auditoría completa de accesibilidad, zoom o todos los tamaños. El navegador de prueba no modificó la base poblada. Canvas y evaluación nativa no estuvieron disponibles por la configuración de directorio/alcance; no se atribuye aprobación nativa.

## Evidencia y seguimiento

La foto es opcional (JPG, PNG o WEBP, hasta 5 MB). Una actividad sin foto no suma a las metas; con foto queda pendiente de validación. En una solicitud futura, adjuntarla usa el envío existente y deja la solicitud **Por verificar**, sin crear una actividad cumplida ni aprobarla. Sin foto queda **Ingresado**. La revisión del delegado conserva su flujo actual.

Para una actividad propia sin foto, use **Entregar evidencia** en **Mis actividades**, tenga o no asignación del delegado. La primera foto puede enviarse después del cierre semanal: ese plazo corresponde solo al registro original de la actividad. El período de la actividad debe seguir abierto. La foto queda **Pendiente**, no aprobada, y no suma a las metas hasta la validación del delegado.

Solo el Funcionario dueño activo puede entregar; otros funcionarios, delegaciones y roles no pueden hacerlo. La foto se consulta por la ruta protegida existente, solo por su dueño o el delegado de su delegación. No se permite una segunda entrega inicial: una evidencia rechazada se reenvía con **Corregir**. Las entregas de actividades asignadas y sus resultados de conflicto conservan el flujo anterior. La pantalla de entrega ofrece el autocompletado del vínculo comunal solo cuando la actividad todavía no lo lleva; si ya tiene organización o persona de contacto guardadas, las muestra como referencia de solo lectura y no envía ids ocultos, de modo que el POST conserva el vínculo y su instantánea sin cambios.

## Compatibilidad

La URL antigua de solicitud futura redirige al ingreso único en GET para Funcionario. En POST procesa el cuerpo sin redirección: `fecha_limite` se adapta a `fecha` cuando esta no viene informada, y conserva contacto, teléfono, junta y dependencia. No evita la validación de fechas ni acepta estados de aprobación o responsables enviados por el cliente. Un dato que no puede conservarse en el destino elegido produce un error visible, no se descarta.

El Delegado conserva su formulario de solicitud, asignación y servicios; sus nuevas cargas consumen el cupo del funcionario destinatario. La aprobación y el cálculo de cumplimiento no cambian. Consulte [el seguimiento del Tubo](tubo-seguimiento.md) para continuar una solicitud.

## Verificación del cierre semanal y tope

La suite corregida pasó 640 pruebas aisladas. Se comprobó lunes inclusivo, martes cerrado, fin de semana, fecha local, entradas del Funcionario y Delegado, y conservación de solicitudes futuras/evidencias. La prueba diferencial preservó la conversión canónica de fechas y errores de validación del servicio de asignación. En Ego Lite, el mínimo fue 26-10-2026 durante la revisión del jueves 29; el domingo 25 quedó bloqueado en el control nativo y en el servidor, sin cambiar las 105 actividades del funcionario. La fecha futura siguió siendo válida. Se conservó la copia poblada y sus claves; no se migraron bases originales. No hubo capturas por ventana minimizada.

## Verificación anterior al cierre semanal

La suite aislada pasó 630 pruebas. La verificación independiente comprobó concurrencia SQLite, permisos y conservación de datos. Ego Lite verificó ambos guardados, retiro sin borrado y rechazo del octavo ingreso sin liberar cupo por retirar; quedaron siete actividades en Mis actividades y el foco en el resumen del error. Se usaron datos efímeros en memoria, no la base del equipo. Las capturas no estuvieron disponibles por ventana minimizada; no se afirma una nueva auditoría visual completa.

### Evidencia anterior al cupo y los botones

La suite de la entrega anterior pasó 612 pruebas. En Ego Lite se comprobó la fecha inicial válida del control nativo, el rechazo de ocho días de antigüedad conservando los campos y enfocando el resumen de errores, el registro sin foto y la primera entrega posterior a siete días. Formulario y Tubo se revisaron en ambos temas a 320, 390, 768 y 1280 px sin desbordamiento de página; Tab conserva foco visible. No se afirma una auditoría completa de lector de pantalla o zoom de texto. La aplicación de revisión conserva la misma base poblada y sus accesos.
