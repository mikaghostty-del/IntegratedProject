# Decidir el puntaje de una actividad

La aprobación de evidencia y la decisión de puntaje son independientes. Una actividad histórica con decisión favorable pero sin las confirmaciones requeridas no aporta. No se reescriben su decisión, evidencia ni historial.

## Camino de revisión

1. El delegado abre **Cola de validación → Actividades aprobadas pendientes de decisión de puntaje** y decide si puntúa.
2. Para puntuar, el delegado confirma **ejecución final** y **atención no delegada**. Una actividad con decisión previa se puede volver a revisar desde su ruta directa de puntaje, sin aprobar de nuevo la evidencia. La nueva decisión y sus confirmaciones quedan en el historial. Solo se admite dentro de un período abierto; una pantalla desactualizada debe recargarse. Si dos revisiones coinciden o hay contención de SQLite, se muestra un conflicto 409: recargue y compruebe la decisión antes de reintentar.

Las actividades ordinarias con evidencia aprobada y una decisión histórica favorable aparecen como **Revisión de puntaje pendiente** si falta alguna confirmación y no consta un criterio excluyente ni falta contacto. Se incluyen en la cola y el conteo de decisiones solo si hay un período abierto y no se espera una corrección solicitada o enviada. El detalle del compromiso informa la revisión pendiente sin contarla como aporte ni habilitar un formulario. Una decisión negativa o una exclusión conocida no se ofrece como confirmación pendiente.

Los criterios no se capturan en el ingreso ni en la entrega y no forman parte de la clasificación por ítem. Solo se confirman en la revisión; no se deducen de declaraciones anteriores. Los conteos operativos de evidencia aprobada siguen incluyendo actividades no puntuables.

## Qué hace puntuable a una actividad

Una actividad aporta al avance solo cuando el funcionario que la registró tiene su **asignación propia** (`AsignacionMetaFuncionario`) con el ítem de la actividad y un período que cubra la fecha de la actividad, y esa fila sigue perteneciendo a su cargo y delegación **vigentes** (la misma comparación contra la fila actual del usuario que usa la API de asignaciones).

- La plantilla por cargo (`MetaItem`) no habilita el puntaje. Sigue siendo la referencia compartida de pautas y metas.
- La asignación de otro funcionario no aporta, aunque sea el mismo ítem y período.
- Una asignación de un período que no cubre la fecha de la actividad no aporta.
- Una asignación de un alcance anterior no aporta después de un traslado de cargo o delegación: queda como historial.
- Sin asignación propia el aporte es cero: no se usa la plantilla como respaldo ni se reparte la meta entre compañeros.

Además se requiere evidencia aprobada, decisión favorable, ambas confirmaciones y ausencia de corrección activa. El nombre y el teléfono deben contener datos después de quitar espacios en blanco. Solo la constancia de un cierre real de Beneficios, vinculada con el mismo dueño, ítem y delegación, está exenta de contacto; las demás reglas siguen vigentes.

La ausencia de asignación no borra nada: las actividades, sus evidencias, la decisión de puntaje, los contadores y el historial quedan guardados tal como estaban; solo dejan de aportar mientras no exista la meta propia.

En una solicitud futura asignada por el delegado, el funcionario responsable envía la foto sin declarar tipo ni beneficiario: los criterios ya no se capturan (S3). Los valores históricos de solicitudes y actividades anteriores se conservan tal como están y no se deducen del texto: nada nuevo se completa antes de decidir.
