# Solicitud de corrección R8

Implementado en `feat/r8-correcciones`; requiere `actividades.0009_correccion_actividad`. La base poblada y el servidor actual siguen en `0008`: esta entrega no los migra ni activa R8. La activación requiere un paso separado con respaldo verificado.

El delegado activo de la misma delegación puede solicitar una corrección de una evidencia aprobada, con motivo obligatorio y durante un período de evaluación abierto. El cierre semanal no impide esta solicitud. La evidencia aprobada y su foto se conservan; el puntaje se suspende inmediatamente. La solicitud aparece en el historial y en Mis actividades.

El formulario envía `motivo` y la `revision` vigente. Una revisión obsoleta, una solicitud activa, evidencia no aprobada o un período cerrado produce conflicto (409); datos inválidos producen 400, roles no autorizados 403 y actividades ajenas 404. La foto anterior solo se entrega al responsable o delegado de la misma delegación mediante una ruta protegida. Una sesión inactiva se cierra y recibe 403 al solicitar la corrección.

El funcionario responsable puede corregir descripción, acción, contacto, teléfono y declaraciones, con o sin nueva foto. Fecha, ítem, responsable y código son inmutables. El reenvío pone la evidencia en revisión incluso si se conserva la foto. Si se rechaza, el funcionario puede volver a corregir; cada versión se conserva y sus fotos se consultan mediante enlaces protegidos en el historial.

La aprobación de la evidencia no recupera por sí sola el puntaje: el delegado debe emitir una nueva decisión, respetando las exclusiones y la meta. Una decisión negativa también cierra la corrección. Todos estos pasos requieren un período abierto.

El reenvío usa `POST /actividades/<pk>/correccion/` con `revision`, los datos editables y `foto` opcional. La validación de una corrección usa el `revision` del formulario de evidencia; solicitudes obsoletas producen 409. Las validaciones ordinarias anteriores conservan su interfaz sin token. Las fotos archivadas usan las rutas protegidas `correccion/<pk>/foto/` y `correccion/version/<pk>/foto/`.

## Verificación de la entrega

- Suite completa: 728 pruebas aprobadas, incluidas 16 de R8.
- Verificación independiente: ciclo HTTP con CSRF después del cierre semanal, dos rondas de rechazo, reenvío sin cambiar foto, inmutabilidad de fecha/ítem/responsable/código y acceso privado a cada versión.
- Períodos cerrados y solicitudes obsoletas o no autorizadas se rechazaron sin modificar datos de negocio, historial, archivos ni cupos. Las aprobaciones anteriores no recuperaron puntaje sin una decisión nueva.
- Migración sobre copia poblada: filas y esquemas anteriores conservados; ninguna corrección ni versión inventada para el historial existente. Solicitudes concurrentes, doble reenvío y solicitud contra decisión de puntaje devolvieron conflictos seguros.
- Compatibilidad: el mismo recorrido público de los flujos anteriores produjo stdout, stderr y códigos de salida idénticos en la base y en esta entrega.

No se modificó la base activa, no se hizo una revisión visual nueva y estas verificaciones no equivalen a una aprobación de revisión nativa. Evidencia: `odd/tasks/r8-correcciones.md`.
