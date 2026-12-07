# Registro de beneficios para infancias por festividad

Objetivo: registrar inscripciones de menores para regalos por festividad, con control de duplicado entre delegaciones, asignación al funcionario, entrega y puntaje confirmado por el delegado. Espécimen completo de reglas y casos en `docs/requerimientos-beneficios-festividades.md` (25 REQ, 24 RN, 23 CP): ese documento manda ante cualquier duda y no debe contradecirse.

Rama `feat/beneficios-festividades`, worktree `.worktrees/beneficios-festividades`, base `main` en `d9c7530`. Reutiliza `organizacion.Persona` (RUT normalizado, único, `buscar_por_rut`) y `organizacion.validadores.normalizar_rut`.

## Specs

S1. Requerimiento tomado del Excel: «la primera pestaña que dice regalos niños revisa las imagenes del excel y planifica los requerimientos de este». El origen es el formulario de infancias: nombre del menor, RUT, rango de edad, género, folio y tramo RSH, JJ.VV. o agrupación, teléfono.

S2. «acotemos a solo las delegaciones»: la inscripción pertenece a una delegación activa del sistema. No se modelan Gabinete, DIDECO, Departamento de la Familia ni texto libre.

S3. «la idea es evitar la duplicidad y la inscripcion del mismo beneficiado en varios delegaciones»: un RUT no se inscribe dos veces en la misma festividad, aunque lo intente otra delegación.

S4. «puede que sume puntos una vez finalizado la actividad deberia tener un item asignado pero esto depende del delegado si asigna el punto»: el puntaje no es automático y lo confirma el delegado con un ítem.

S5. «la creacion de la inscripcion es del administrador, coordinador y delegado»: el funcionario no crea inscripciones.

S6. «es un proceso aparte, podria ser que el delegado asigna a que funcionario asignar las inscripciones»: no consume cupo diario ni cierre semanal; el delegado asigna a un funcionario.

S7. «1. correcto. 2.al funcionario.»: el funcionario ejecuta lo asignado y el punto acredita siempre al funcionario asignado, aunque otro registre la entrega.

S8. «1. el sistemda debe permitir ambos.»: el cupo puede definirse por festividad, por delegación o en ambos niveles.

S9. «2. solo marca entegado.»: la entrega se registra con marca, fecha y responsable, sin archivos.

S10. «4.si.»: el menor se registra sobre `organizacion.Persona`; no se crea un maestro paralelo.

S11. «opcion a»: RUT, folio RSH y teléfono se conservan doce meses después del cierre, configurables, con excepción cuando hay reclamo abierto.

## Tasks

T1 | S1-S2 | worker | done | App `beneficios`: Festividad con ventana y cupo, cupo por delegación, catálogos de rango de edad y tramo RSH, migración inicial; 31 pruebas GREEN, sin deriva y check limpio; commit 2ddfb77.
T2 | S1-S3, S5, S10 | worker | done | Inscripción sobre `Persona` con unicidad `(festividad, persona)` en base, ventana, teléfono y catálogos validados, permisos por rol con 403 por URL directa y pantalla de alta; 35 pruebas nuevas (66 en total) GREEN; commit pendiente de registrar.
T2b | S8 | worker | done | Cupo en ambos niveles al inscribir, con bloqueo de festividad y conteo en la misma transacción; 20 pruebas nuevas (86 en total); mensaje del nivel agotado y conflicto de contienda sin reintentos.
T3a | S6 | worker | done | Campos de asignación, servicio del Delegado con 403 por rol y delegación, y detalle con alcance por rol; 20 pruebas nuevas (106 en total).
T3b | S7, S9 | worker | done | Entrega con marca, fecha y responsable; validar y entregar para Delegado y Funcionario asignado; estados `inscrita/validada/entregada/anulada` con secuencia obligatoria; auditoría en `organizacion.RegistroAuditoria`; ventana y festividad activa solo en el alta; 41 pruebas nuevas (147 en total).
T3c | S9, RN-12 | worker | done | `clean()` compara con lo guardado y revalida solo el campo que cambia; el alta mantiene todas las exigencias; 17 pruebas nuevas (164 en total).
T4a | S4, S7 | worker | done | `Actividad.origen` inmutable, derivación a nombre del asignado, evidencia aprobada por el Delegado, auditoría y bloqueo de doble conteo; fuga de cupo diario corregida; 25 pruebas nuevas (189 en total).
T4b | S4, S7 | worker | done | Tarjeta de puntaje en el detalle con selector de ítems válidos, confirmación POST y 403 al resto de los roles; 21 pruebas nuevas (211 en total).
T5 | S3, S8 | worker | done | Listado con filtros combinables, búsqueda por RUT normalizado y nombre sin tildes, alcance por rol y enmascarado del RUT en el listado; entrada «Beneficios» en los cuatro menús; 35 pruebas nuevas (246 en total).
T6a | S11 | worker | done | Reportes agregados por festividad (inscritos, validados, entregados, pendientes, anuladas) con desglose por delegación y agrupación, distribución por edad y género, y registro de intentos de duplicado rechazados con RUT enmascarado; alcance Admin/Coordinador global y Delegado su delegación; 24 pruebas nuevas (271 en total).
T6b | S11 | worker | done | Plazo configurable en `BENEFICIOS_RETENCION_MESES`, comando `purgar_beneficios` con `--dry-run`, limpieza sin excepción por reclamo con persona anonimizada por registro, y documentación en `docs/beneficios-festividades.md`; 15 pruebas nuevas (286 en total).

## Log

L1. Pedido textual: «dalto un requerimiento que sale en el excel "C:\Users\aleja\Downloads\Nuevos Requerimientos Octubre 2026-20261029\Copia INACAP 3ER COMPAÑIAS MATRIZ SGR TRIMESTRE 2026 REV (1).xlsx" la primera pestaña que dice regalos niños revisa las imagenes del excel y planifica los requerimientos de este».

L2. Pedido textual: «1. acotemos a solo las delegaciones,2. que recomiendas la idea es evitar la duplicidad y la inscripcion del mismo beneficiado en varios delegaciones. 3. puede que sume puntos una vez finalizado la actividad deberia tener un item asignado pero esto depende del delegado si asigna el punto.»

L3. Pedido textual: «desde el funcionario hace la inscripcion. Eso lo maneja el funcionario, nuestro sistema solo registra, y la creacion de la inscripcion es del administrador, coordinador y delegado. es un proceso aparte, podria ser que el delegado asigna a que funcionario asignar las inscripciones».

L4. Respuesta del equipo: «1. correcto. 2.al funcionario.»

L5. Respuesta del equipo: «1. el sistemda debe permitir ambos. 2. solo marca entegado. 3.no entinedo explica mejor. 4.si.»

L6. Respuesta del equipo: «opcion a».

L7. Autorización de implementación: «vamos con el desarrollo de esta actividad».

L8. Análisis: la pestaña del Excel tiene solo cinco celdas (NAVIDAD, DÍA DEL NIÑO, ANIVERSARIO, nota «RUT ya ingresado» y rótulo «RUT DEL MENOR») y cuatro capturas del formulario. Diagnóstico y plan en `docs/requerimientos-beneficios-festividades.md`.

L9. Base: `main` avanzó de `34f9756` a `d9c7530` e incorporó `organizacion.Persona` con RUT normalizado y único, lo que desbloquea S10. Rama y worktree propios para no mezclar la documentación de Evaluación 3.

L10. Decisión técnica de este corte: app nueva `beneficios` con FKs a `organizacion.Delegacion` y `organizacion.Persona`, sin tocar modelos existentes. Se descarta extender `indicadores` o `actividades` para no cargar procesos distintos con reglas propias.

L11. T1 commiteado en `2ddfb77`. Interpretaciones aceptadas por el controlador: la fecha del evento puede quedar después del cierre de inscripción; `RangoEdad.valor` es la edad mínima y `TramoRSH.valor` el porcentaje; la unicidad de festividad es por nombre normalizado y año, sensible a mayúsculas; la delegación activa se valida al crear o cambiar el cupo y los cupos históricos se conservan.

L12. Riesgo asumido en T1: `bulk_create` o `QuerySet.update` sobre `CupoDelegacion` no pasan por `clean()`. Las demás reglas tienen constraint en base. Revisar cuando existan cargas masivas.

L13. T2: RN-03 corregida en el documento de requerimientos. El RUT chileno no codifica la edad, así que la coherencia rango/RUT no era implementable; queda exigir un rango del catálogo y, si el municipio quiere verificar edad, registrar fecha de nacimiento.

L14. Observación de T2 para revisar: `organizacion.validadores.normalizar_rut` normaliza el cuerpo con `int()` y descarta ceros iniciales. No afecta la identidad de la persona, pero si la cartola o el municipio exigen el formato de ocho dígitos, el cero debe reponerse al mostrar, no al guardar.

L15. Pendiente de T2 detectado por el controlador: el control de cupo al inscribir (RN-11, ambos niveles) no quedó asignado a ninguna tarea. Se implementa como T2b antes de T3.

L16. Decisión del equipo sobre el cero inicial del RUT: «no hace falta agregar el 0». RN-02 se ajusta: se normaliza sin puntos y con guion, y el cero no se repone; no cambia la identidad. Se descarta tocar `organizacion.validadores`.

L17. Limpieza: la carpeta temporal que dejó T2 fuera del worktree ya no existía al verificarla; no hubo nada que borrar.

L18. T2b: control de cupo en `beneficios/cupos.py`, invocado dentro de la transacción de `Inscripcion.save()` en la rama de creación. Bloquea la festividad antes de contar, comprueba primero el cupo global y después el de la delegación, y no consume cupo al editar.

L19. Riesgo de T2b documentado: en SQLite el bloqueo se obtiene con una escritura neutra (`update(nombre=F('nombre'))`), que no debe chocar con campos auto-actualizados si algún día se agregan a `Festividad`. La rama MySQL (select_for_update y conteo por lectura actual) no corre en la suite local y requiere verificación contra MySQL. `bulk_create`, `update` y `loaddata` no controlan cupo.

L20. Orden de comprobación del cupo decidido por el worker: festividad primero, delegación después; con ambos agotados se informa el de la festividad.

L21. T2b commiteado en `fcee8b0`. T3 se parte en dos para que cada corte quepa en una revisión: T3a asignación y detalle, T3b entrega, estados y auditoría.

L22. Transiciones de estado decididas por el controlador para T3b, a confirmar por el equipo: `inscrita` → `validada` → `entregada`, y `anulada` desde `inscrita` o `validada`, nunca desde `entregada`; sin retrocesos. Se derivan de la matriz de permisos, que separa validar de registrar entrega.

L23. Decisión del equipo sobre los estados: «ambos pueden validar y entregar». Validar y entregar quedan disponibles para el Delegado y para el Funcionario asignado. Confirmar el punto sigue siendo del Delegado. Riesgo asumido: sin separación de funciones, el funcionario puede validar y entregar su propio registro; la auditoría debe mostrar quién hizo cada paso.

L24. Defecto detectado en T3a: `Inscripcion.save()` revalida la ventana de inscripción en cada edición, así que asignar después del cierre quedaba bloqueado. RN-08 se ajusta: la ventana condiciona solo la creación. T3b lo implementa.

L25. T3b: transiciones en `beneficios/entregas.py` con bloqueo y auditoría en la misma transacción. `inscrita → validada|anulada`, `validada → entregada|anulada`; `entregada` y `anulada` son finales.

L26. Anular queda exclusivo del Delegado de la delegación: la decisión del equipo habló de validar y entregar. Ampliarlo a Administrador o Coordinador es una línea, si el equipo lo pide.

L27. La comprobación de festividad activa también quedó limitada a la creación, por el mismo argumento que la ventana: una festividad desactivada después del evento no debe congelar la entrega.

L28. Auditoría reutiliza `organizacion.RegistroAuditoria` con `accion='modificacion'` y detalle de estados; no se agregó una acción nueva para no tocar organizacion. El detalle nunca guarda datos del menor.

L29. Respuestas distintas y deliberadas: transición inválida vuelve al detalle con mensaje de error; falta de rol o de alcance responde 403, incluso por URL directa.

L30. Defecto abierto detectado en T3b, mismo patrón que L24: `Inscripcion.clean()` sigue exigiendo delegación activa y catálogos vigentes en cada guardado. Si la delegación se desactiva o un tramo RSH se retira después del evento, validar y entregar quedan bloqueados. Se corrige en T3c.

L31. T3c: `Inscripcion.clean()` lee una vez los valores guardados y valida únicamente los campos modificados; al crear se exige todo. La unicidad de RUT y la coherencia entrega-estado se siguen comprobando siempre.

L32. Límite conocido y fuera del alcance de beneficios: `organizacion.actor_vigente` exige delegación activa, así que con la delegación desactivada el Delegado y el Funcionario reciben 403 antes de llegar al modelo. El servicio y el modelo sí funcionan en ese escenario y quedan cubiertos por pruebas. Llevarlo a la pantalla obliga a decidir sobre `organizacion/comunitarias.py`.

L33. Decisión pendiente antes de T4: cómo entra el punto confirmado en la meta del funcionario. Ver la conversación: registro propio sumado por agenda, o actividad derivada. Afecta el cálculo y el reporte, no solo beneficios.

L34. Decisión del equipo para T4: la confirmación deriva una `Actividad` marcada con `origen='beneficio'`, no un registro de puntaje paralelo. Reutiliza tope del 120 %, exclusiones y cálculo existentes.

L35. Desvío aceptado: `Actividad.clean()` omite la exigencia de período abierto solo cuando `origen='beneficio'`, para que la confirmación no dependa de un período vigente. Las actividades normales conservan la regla y hay prueba que lo fija.

L36. La constancia de la actividad derivada es un PNG mínimo generado, porque `Evidencia.archivo` es obligatorio. La aprobación la firma el Delegado que confirma el punto, con `validada_en` y fila de `Validacion`. Revisar si el municipio prefiere una constancia sin imagen.

L37. Fuga de cupo detectada por el worker y corregida por el controlador: `actividades/cupos.py::admitir` contaba las actividades derivadas al recalcular el día, así que la primera entrega restaba un cupo. Ahora excluye `origen='beneficio'`. Prueba RED observada antes del arreglo.

L38. Límites conocidos de T4a: un Delegado todavía puede usar `revisar_puntaje` sobre la actividad derivada; la actividad queda fuera del Tubo (`ingresa_agenda=False`); y un registro manual paralelo por la misma entrega no es detectable.

L39. T4b: el universo de ítems confirmables se define una sola vez en `puntajes.items_confirmables` y lo consumen el formulario, el contexto y el servicio, para que el selector y el rechazo no puedan divergir.

L40. Interpretación de T4b: la guarda de «sin ítems disponibles» se evalúa antes del formulario también en el POST, así que una inscripción entregada sin asignación informa el motivo real en vez de un error de opción inválida.

L41. Detalle menor conocido: si el ítem confirmado se desactiva después, un POST repetido informa «no hay ítems activos» en lugar de «ya confirmado». La acción sigue rechazada y sin efectos.

L42. T5: el filtrado y la búsqueda viven en `beneficios/consultas.py` y el enmascarado en `beneficios/privacidad.py`, para que el listado y el detalle no puedan divergir. En el listado el RUT va siempre enmascarado y el folio RSH no aparece.

L43. Cambio de comportamiento esperado: el Coordinador ya no ve el RUT completo en el detalle salvo que haya registrado la inscripción. Se alinea con la recomendación de datos de menores del documento.

L44. Navegación autorizada por el controlador: entrada «Beneficios» en los cuatro menús por rol. Sin ella el listado solo existía por URL, así que forma parte del alcance y no de una tarea aparte.

L45. Riesgos de T5: la búsqueda por nombre recorre los nombres del alcance en Python para ignorar tildes, y el RUT incompleto no busca por prefijo. Los menús compartidos exigen `beneficios` en `INSTALLED_APPS` y en `config/urls.py`; un despliegue sin la app rompería la navegación de esos roles.

L46. Decisión del equipo sobre la retención: «sin excepción de reclamo». A los doce meses se eliminan RUT, folio RSH y teléfono de todos los registros vencidos, sin bloqueo por reclamo abierto. Se quitaron de RN-16, REQ-17 y CP-23 la excepción que yo había propuesto. Consecuencia asumida: un reclamo posterior al plazo queda sin respaldo.

L47. T6 se parte: T6a reportes agregados e intentos de duplicado rechazados; T6b limpieza por plazo y documentación del módulo.

L48. T6a: la constancia del intento de duplicado la escribe solo `beneficios.duplicados`, fuera de la transacción que se deshace, para que el rechazo no pierda su registro. El RUT se guarda enmascarado y el reporte publica solo conteos.

L49. Interpretación de T6a: «anuladas» no cuenta como inscrita ni pendiente y se informa aparte; «validados» incluye las entregadas, porque el estado es unidireccional.

L50. Decisión de diseño para T6b: el RUT vive en `organizacion.Persona`, compartido con organizaciones. La limpieza **no** borra datos del maestro: vacía folio RSH, teléfono y correo de la inscripción, y la vincula a una persona anonimizada marcada como preservada, sin RUT. Así no quedan datos del menor y los agregados siguen calculándose.

L51. T6b: criterio de vencimiento `cierre_inscripcion + plazo` en meses calendario, contado con la fecha local; se limpia el día que se cumple. Idempotencia por la marca de persona preservada sin RUT. La limpieza usa `QuerySet.update`, no `save()`, porque el alta exige folio, teléfono y correo.

L52. Interpretación de T6b: la persona anonimizada es una por registro, no compartida. La unicidad `(festividad, persona)` impediría que dos inscripciones de la misma festividad apunten a la misma persona. Efecto conocido: el maestro acumula personas anonimizadas.

L53. Límites de T6b: no hay campo `anonimizada_en`, así que la constancia es la persona preservada sin RUT; un registro anonimizado ya no se puede editar por el formulario; dos ejecuciones simultáneas del comando podrían crear dos personas anonimizadas para el mismo registro, por lo que conviene una sola tarea programada; y el RUT sigue en el maestro de personas porque es compartido con organizaciones.
