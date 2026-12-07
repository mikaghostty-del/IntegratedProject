# Requisitos de octubre de 2026 adaptados al prototipo

**Estado: R1–R5, R8 y R9 implementados. La revisión independiente del puntaje está activada en la base local poblada; R8 está implementado y verificado en `feat/r8-correcciones`, todavía sin activar allí.** Código en `feat/tubo-municipal-vista`, entrega `60cbc47` y cierre `2a1fb64`. El diagnóstico histórico corresponde a `main`, commit `e2d05d67d8d9274f171c57aeb8746d48d0e4b7c7`. Se aplicó `actividades.0008_elegibilidad_puntaje` a la única `db_agenda.sqlite3` local después de un respaldo verificado. Esto no implica despliegue, push ni merge a `main`.

El **R7 revisado** —felicitaciones y reclamos asignados a un funcionario, con puntaje individual y alerta de reclamos— está implementado en la rama aislada `feat/felicitaciones-reclamos-puntaje`. Su migración `organizacion.0010_felicitacion_reclamo_funcionario_metas` no se aplicó a ninguna base activa y esta revisión no hace commit, push ni merge.

## Decisiones acordadas

Las precisiones del usuario prevalecen sobre los ejemplos iniciales y sobre la planilla. El sistema es un prototipo con historial ficticio: se usará un único conjunto de reglas para registros nuevos y existentes, sin versiones históricas del cálculo. El conjunto R1–R10 todavía no está completo. La base local ya tiene las migraciones del cupo y de elegibilidad; otras instalaciones deben aplicar sus migraciones antes de usar estas reglas.

| ID | Regla de destino |
| --- | --- |
| R1 | Máximo **7 registros por funcionario por día de carga**, incluidos los que no puntúan. No se agrupan por fecha de realización. Se permite cargar sábados y domingos. |
| R2 | La semana de realización es de lunes a domingo. La carga original permanece habilitada hasta el lunes siguiente inclusive, aunque sea feriado; desde el martes no se admiten nuevos registros de esa semana. Se conservan los períodos abiertos y el límite diario. |
| R3 | El funcionario elige un ítem compatible con su cargo y delegación. El delegado decide al revisar si corresponde puntuar. Un ítem sin meta no aporta puntaje. |
| R4 | No puntúan las gestiones cuyo usuario atendido sea el delegado, las que carezcan de nombre **o** teléfono del usuario y las tareas preparatorias: correos, coordinaciones e invitaciones. Puntúa la acción efectivamente realizada que cumpla los requisitos de validación. Se conservan los registros no puntuables. |
| R5 | El cumplimiento computable de **cada ítem** tiene un tope de **120%**. Se pueden conservar más gestiones sin aumentar su contribución al resultado. |
| R6 | El delegado registra ausencias —vacaciones, licencias, días administrativos y días libres— y ajusta las metas **manualmente**. No se incorpora por ahora una reducción automática proporcional. |
| R7 | *(histórico, superado por el R7 revisado de más abajo)* El delegado registra felicitaciones y reclamos como información de la delegación. **No suman ni descuentan puntaje**. Se registra procedencia; el respaldo adjunto se difiere por decisión posterior del usuario. Funcionario consulta su delegación; Administrador y Coordinador consultan globalmente. |
| R8 | Se permiten correcciones solicitadas por el delegado después del cierre semanal, con historial de cambios y nueva revisión antes de recuperar puntaje. No se cambia la fecha para eludir el cierre o el límite diario. |
| R9 | Las nuevas reglas de puntuación alcanzan también a los datos ficticios existentes. Los controles de admisión se aplican a nuevas cargas: no se borran registros previos por exceder el límite o estar fuera de plazo. |
| R10 | Las organizaciones comunitarias están dentro de esta etapa, pero su desarrollo e importación se abordan después. La base entregada debe verificarse antes de importar. |

La decisión del delegado en R3 no habilita excepciones a R4 ni convierte una evidencia rechazada en aprobada. Aprobar la evidencia y decidir la elegibilidad de puntaje son conceptos diferentes, aunque la implementación pueda presentarlos en la misma revisión.

### R7 revisado (regla vigente)

La fila R7 de la tabla anterior es la **regla histórica** y se conserva como evidencia; el usuario la cambió después. La regla vigente, acordada en la conversación de implementación, es:

| Aspecto | Regla vigente |
| --- | --- |
| Asignación | El Delegado asigna cada felicitación o reclamo a un **funcionario** de su delegación activa. La asignación es explícita, registro por registro. |
| Reclamo | Registra **mala atención del funcionario**. No lleva respaldo adjunto. |
| Felicitación | Exige **respaldo formal** (PDF, JPG o PNG) y procedencia; sin respaldo no cuenta. |
| Puntaje | Cada felicitación suma **10** y cada reclamo resta **30** sobre el resultado propio del funcionario, con límite **[0, 120]**. Aplica solo al funcionario con los registros: no penaliza ni premia a sus compañeros y no reemplaza la base sobre la que se aplica. |
| Metas | Meta trimestral de cantidad de felicitaciones y máximo de reclamos deseados, fijada por el Delegado. Es referencia informativa: no altera la fórmula. |
| Alerta | El Delegado informa a RRHH cuando un funcionario acumula 2 o más reclamos en el mismo trimestre o reclamos en dos trimestres consecutivos. Sin correo automático. |
| Histórico | Los registros anteriores quedan sin funcionario y sin puntaje; no se reasignan, no se les inventa respaldo y no se borran. |

El detalle de implementación está en [felicitaciones y reclamos](felicitaciones-reclamos.md), [reglas de reconocimientos](reglas-reconocimientos.md) y [cumplimiento](limite-cumplimiento.md).

### Qué operaciones consumen cupo diario

Política confirmada por el usuario al aceptar la propuesta de implementación:

| Operación | Consumo |
| --- | --- |
| Crear una actividad | Un cupo del funcionario destinatario. |
| Crear una solicitud futura | Un cupo al ingresarla, del funcionario destinatario. |
| Aprobar una solicitud y convertirla en actividad | No consume otro cupo por la misma gestión. |
| Entregar evidencia o corregir un registro existente | No consume un cupo nuevo. |
| Delegado registra o asigna para un funcionario | Un cupo del funcionario destinatario, no del delegado. |

El control debe cubrir las rutas de creación autorizadas, no solo el formulario del funcionario. Una solicitud y la actividad derivada no se cuentan como dos cargas. El conteo se basa en la carga original, no en la fecha de aprobación.

### Ejemplos de aceptación

- **Cuota diaria:** un funcionario carga hoy cuatro actividades del jueves y tres del viernes. Agotó sus siete registros de hoy, aunque alguno no puntúe. Un octavo ingreso se rechaza sin crear registros ni guardar archivos. Otro funcionario conserva su propia cuota.
- **Fin de semana:** un sábado se permiten hasta siete nuevas cargas del mismo funcionario, sujetas a las reglas de fechas aplicables. El domingo tiene su propia cuota.
- **Cierre semanal:** una actividad realizada el viernes 9 de octubre de 2026 puede cargarse el lunes 12; el martes 13 ya no puede ingresarse como nueva actividad de esa semana. El cierre se mantiene ese lunes aunque sea feriado; sábado 10 y domingo 11 pertenecen a la misma semana de realización.
- **Sin meta:** una actividad con evidencia aprobada y decisión favorable del delegado no aporta al cumplimiento si el funcionario que la registró no tiene su propia asignación de ese ítem para la fecha de la actividad.
- **Contacto incompleto:** si falta el nombre o el teléfono, la actividad no aporta puntaje aunque tenga una foto aprobada. Se conserva como gestión no puntuable.
- **Tope:** con meta 10, doce actividades elegibles alcanzan 120%; trece no elevan la contribución del ítem. No se eliminan las actividades adicionales.
- **Corrección:** una actividad observada puede corregirse por solicitud del delegado después del cierre semanal; el historial conserva el cambio y su aporte requiere nueva revisión. Esto no autoriza abrir períodos de evaluación cerrados.
- **Reconocimientos:** *(histórico)* registrar una felicitación o un reclamo modifica la información de la delegación, no el cumplimiento. El ejemplo fue superado por el R7 revisado: el registro sigue sin tocar actividades, evidencias, solicitudes ni cupos, pero ahora ajusta el **resultado individual** del funcionario asignado y puede generar una alerta para RRHH, sin cambiar el resultado compartido del cargo.

## Primera entrega implementada

- [Cupo diario](cupo-diario.md): R1 y política de operaciones confirmada, con contador transaccional y sin doble cargo al convertir solicitudes.
- [Ingreso](ingreso-funcionario.md): botones **Guardar actividad** y **Guardar e ingresar al Tubo**, sin duplicar registros.
- [Retiro del listado](tubo-seguimiento.md#retirar-una-actividad-del-listado): solo el funcionario responsable, sin borrar actividad, evidencia o historial ni devolver cupo o modificar puntaje.
- Comprobación: 630 pruebas aisladas aprobadas, verificación independiente de concurrencia/permisos y prueba funcional Ego Lite. Capturas no disponibles por ventana minimizada; no hay nueva auditoría visual completa.
- Esta evidencia pertenece a la primera entrega. Los cambios posteriores de cierre semanal y tope se detallan a continuación; no se declara implementado el conjunto R2–R10.

## Ampliación: cierre semanal y tope del 120%

- R2 reemplaza la ventana móvil: semana lunes–domingo, plazo hasta el lunes siguiente inclusive, sin prórroga por feriados. Funcionario y Delegado no pueden eludirla por otra entrada de actividad original. No limita solicitudes futuras, conversión de solicitudes ni entrega/corrección de evidencia existente.
- R5 usa el [tope del 120% por ítem](limite-cumplimiento.md), antes del ponderador, en Agenda, Metas y resúmenes. Denominadores y suma de ponderadores siguen en 100%; los umbrales del semáforo no cambian. Barras y anillo usan escala 0–120 con etiquetas reales.
- No hay nuevas migraciones ni recálculo escrito en la base: el resultado se calcula desde las evidencias aprobadas existentes. Aquella ampliación no incluyó la decisión adicional de puntuación (R3/R4) ni el circuito R8; ambas entregas posteriores se describen a continuación.
- La regla diaria de siete registros sigue contando por fecha real de carga, no por fecha de realización. Ver [ingreso actual](ingreso-funcionario.md) y [límite diario](cupo-diario.md).
- Verificación final: 640 pruebas aisladas aprobadas, revisión independiente con diferencial contra la base y recheck dirigido de la regresión de fechas corregida; Ego Lite verificó bloqueo semanal sin crear registros y escala accesible 120. La copia poblada se reinició conservando 16.581 actividades, 16.094 evidencias, 332 usuarios y sus claves. Sin capturas por ventana minimizada ni cambios en bases originales.

## Ampliación: elegibilidad y transición del puntaje

- [Revisión de puntaje](elegibilidad-puntaje.md): evidencia aprobada y decisión de puntuar son independientes. El cálculo comparte un único filtro de elegibilidad; los conteos operativos de aprobaciones se conservan.
- El funcionario declara ejecución/preparación y beneficiario; el delegado confirma al revisar. Las solicitudes futuras asignadas por el delegado permiten completar la declaración al entregar la foto.
- Las actividades aprobadas existentes quedan sin puntaje hasta una revisión explícita del delegado. No se infieren clasificaciones a partir del texto libre, no se inventan decisiones ni se borran evidencias o historial. Esta transición requiere la migración aditiva, ya aplicada a la base local poblada. No se asignaron decisiones positivas automáticamente.
- No puntúan preparación, beneficiario delegado o contacto sin nombre o teléfono; sin meta aplicable tampoco hay aporte. La confirmación puede corregir una declaración, pero no eludir estas exclusiones. Se conserva el tope del 120%.
- Las revisiones concurrentes o desactualizadas responden con conflicto 409 sin duplicar decisiones. La validación independiente reprodujo y comprobó la corrección del conflicto SQLite; no implica aprobación de revisión nativa ni publicación.
- P4 y P5 se resolvieron con las opciones «Funcionario declara; delegado confirma» y «Revisión del delegado (recomendado)». Evidencia de código: `odd/tasks/score-eligibility-app-structure.md`.
- Activación local: respaldo previo verificado, migración `0008` aplicada e integridad/relaciones correctas. Se conservaron los valores originales de 24 tablas de dominio, incluidos usuarios, contraseñas, evidencias, historial y cupos; 16.583 actividades históricas quedaron pendientes de decisión de puntaje.
- Verificación independiente: autenticación y navegación reales de los cuatro roles; circuito funcionario–delegado con CSRF sobre una copia poblada aislada, sin agregar gestiones de prueba a la base activa. Las sesiones y `last_login` pueden cambiar por los accesos; las contraseñas y los datos de dominio no cambiaron. Evidencia: `odd/tasks/activate-score-eligibility.md`. No se realizó revisión visual ni una nueva ejecución de la suite de código de 712 pruebas, porque esta entrega solo activó la migración ya probada.

## Ampliación: correcciones solicitadas por el delegado (R8)

- [Circuito R8](correcciones-r8.md): el delegado solicita con motivo una corrección de una evidencia aprobada; el aporte al puntaje se suspende inmediatamente sin borrar la aprobación anterior.
- El responsable corrige descripción, acción, contacto, teléfono, clasificación y foto opcional. Fecha, ítem, responsable y código quedan fijos. Corregir no crea otra actividad ni consume otro cupo.
- Se conservan las fotos originales e intermedias mediante referencias privadas y enlaces protegidos en el historial. Las solicitudes futuras convertidas mantienen su foto original.
- Tras reenviar hacen falta nueva aprobación de evidencia y nueva decisión de puntaje. El rechazo permite otra corrección; una decisión de puntaje negativa puede cerrar el circuito sin sumar. El cierre semanal no impide corregir, pero el período de evaluación debe seguir abierto en cada transición.
- Verificación: 728 pruebas aprobadas, migración sobre copia poblada sin alterar filas existentes, tres carreras CAS y circuito HTTP independiente con CSRF, privacidad, historial y rechazos sin efectos secundarios. El diferencial de rutas anteriores dio stdout, stderr y códigos de salida idénticos contra la base.
- Entrega aislada en `feat/r8-correcciones`, encadenada desde `d239db2`. La migración `actividades.0009_correccion_actividad` todavía no se aplicó a la base activa. El servidor local sigue usando la versión con `0008`; activación, push y merge son pasos separados. No se realizó revisión visual nueva. Evidencia: `odd/tasks/r8-correcciones.md`.

## Diagnóstico base antes de la primera entrega

Esta tabla conserva el diagnóstico histórico de la base `main` anterior a las dos entregas, no el estado actual. El cierre semanal, el período de evaluación y el límite diario son reglas distintas.

| Área | Implementación en `main` | Adaptación necesaria |
| --- | --- | --- |
| Ingreso único | `actividades/formularios_ingreso.py:15-57`: hoy y hasta siete días atrás crean actividad; una fecha futura crea solicitud en el Tubo. Usa `timezone.localdate()`. | Incorporar cuota por día real de carga y sustituir la ventana móvil por el cierre semanal acordado. No eliminar las solicitudes futuras. Actualizar mensajes, ayuda y mínimo del control de fecha. |
| Períodos | `actividades/models.py:40-57` e `indicadores/models.py:7-11`: actividades dentro de un período abierto. | Mantener esta frontera separada del cierre semanal. La excepción de corrección semanal no implica reabrir períodos. |
| Solicitudes futuras | `actividades/solicitudes.py:14-38`: ingresado, pendiente, en proceso, por verificar y realizado. `actividades/gestion_solicitudes.py:76-107`: al aprobar se crea una actividad con fecha de aprobación y evidencia aprobada. | Aplicar la elegibilidad de puntaje también a esta conversión. Consumir cuota en la carga original, sin volver a consumirla al convertir. Mantener explícita la diferencia entre fecha límite, fecha de aprobación y realización. |
| Metas y cálculo | `agenda/selectores.py:76-120` cuenta evidencia aprobada. `agenda/cumplimiento.py:18-35` limita cada ítem al 100%. El avance vigente se comparte por cargo; no debe describirse como una suma exclusivamente individual. | Incorporar elegibilidad y tope 120% en el cálculo canónico, sin fórmulas distintas entre tablero, perfil y resumen. |
| Ítems y metas | `actividades/formularios.py:11-35` limita los ítems por cargo y delegación. `indicadores/ponderaciones.py:80-130` permite al delegado gestionar objetivos y ponderadores; sin meta no hay aporte. | Reutilizar la gestión existente. Resolver cómo un ajuste por ausencia de una persona se representa sobre metas actualmente compartidas por cargo. |
| Evidencia y revisión | Hoy se aprueba o rechaza evidencia; no existe una decisión independiente de puntuar una actividad válida. | Extender la revisión para conservar actividades válidas no puntuables y los motivos de exclusión. No quitar la evidencia protegida. |
| Correcciones e historial | `actividades/models.py:155-216`: corrección de evidencia rechazada y reenvío pendiente; decisión restringida por período abierto. `actividades/historial.py:13-47` y `actividades/senales.py:77-90`: historial append-only. | Ampliar el flujo existente para solicitudes de corrección del delegado; no crear un historial paralelo ni permitir autoaprobación del funcionario. |
| Ausencias y reconocimientos | No se identificaron flujos específicos para ausencias, felicitaciones o reclamos. | Incorporar registro por el delegado de su delegación y ajuste manual de metas; reconocimientos separados de la aritmética. |
| Tubo y privacidad | `agenda/lectura_tubo.py:10-18`: listado de la delegación. Funcionario abre solo detalles y fotos propios; delegado conserva gestión local. Roles globales reciben agregados. | Mantener la diferencia entre ver una fila y poder abrir evidencia o modificarla. No ampliar accesos privados por agregar estos requisitos. |
| Organizaciones comunitarias | Junta de vecinos es texto opcional en solicitudes (`actividades/solicitudes.py:28`). No equivale a un catálogo estructurado de organizaciones. | Diferir el catálogo y la depuración/importación, sin retirar el texto existente ni crear nuevos roles de acceso por cada cargo del descriptor. |

La zona horaria actual es `America/Santiago`, con `USE_TZ=True` (`config/settings.py:134-138`). La cuota diaria debe usar una fecha local coherente con el sistema, no la fecha editable de la actividad ni la del dispositivo del usuario.

## Decisiones todavía abiertas

Estas cuestiones son pendientes de producto, no requisitos ya aprobados. No bloquean esta documentación, pero sí la implementación de sus respectivas reglas.

| ID | Decisión necesaria | Motivo |
| --- | --- | --- |
| P3 | Alcance del ajuste manual de meta: funcionario, cargo/ítem o delegación, y período al que afecta. | Las metas actuales se comparten por cargo. Registrar una ausencia individual no debe cambiar inadvertidamente las metas de compañeros. |

La frase del documento sobre resultados equilibrados del equipo se conserva como orientación. No se ha autorizado una nueva fórmula de equilibrio, premio o penalización.

## Orden sugerido para lo pendiente

1. Preparar la activación controlada de R8, con respaldo de la base y aplicación de `0009` solo cuando se autorice; su implementación ya está terminada en la rama aislada.
2. Resolver P3; registrar ausencias y ajuste manual de metas reutilizando la gestión del delegado.
3. *(histórico)* Incorporar felicitaciones y reclamos informativos sin alterar el cálculo. Superado por el R7 revisado: la información se asigna a un funcionario y ajusta solo su resultado individual, sin alterar el resultado compartido del cargo.
4. Retomar organizaciones comunitarias dentro de esta etapa, previa validación de la planilla.

Este orden no autoriza implementación, migraciones, borrado de datos ni publicación. Cada cambio de comportamiento deberá incluir pruebas de sus reglas y de los flujos existentes que comparta.

## Fuentes y precedencia

Carpeta seleccionada por el usuario: `C:\Users\aleja\Downloads\Nuevos Requerimientos Octubre 2026-20261029`.

| Archivo | Uso y límites |
| --- | --- |
| `Nuevo Requerimientos Octubre 2026.docx` | Reglas de atención, puntuación y calendario. Se complementa y corrige con los acuerdos de esta conversación. |
| `Copia de DESCRIPTOR DE FUNCIONES.docx` | Responsabilidades de cargos; no autoriza por sí solo módulos completos de compras, transporte o inventario ni nuevos roles de acceso. |
| `Copia INACAP 3ER COMPAÑIAS MATRIZ SGR TRIMESTRE 2026 REV (1).xlsx` | Referencia de indicadores y operación. Sus menciones de 150% y bonos/descuentos no prevalecen sobre 120% por ítem y reconocimientos sin impacto en puntaje. |
| `base datos JJVV sin verificar.xlsx` | Insumo pendiente de depuración; no se importó. |

Precisiones del usuario que resuelven contradicciones, conservadas literalmente:

> ahora cambio el requerimiento las felicitaciones y reclamos son un item, se asocian a un funcionario, tambien tienen un puntaje y meta. el delegado asigna la felicitacion o reclamo a un funcionario.

> Los reclamos deben ser por mala atención del funcionario, los reclamos no puede exceder mas de 2 trim. seguidos (Inf a RRHH) puede ser una alerta. los reclamos restan 30%,
> Cada felicitacion vale un 10%.

> el limite es diario no segun la fecha de la actividad.
> las actividades se pueden subir en fin de semana.
> en correccions sigue la recomendacion.

> los 7 registros incluye sin puntajes,

> el ajuste de metas dejomoslo manual por ahora,
> las felicitaciones y reclamos no afectan al puntaje, solo se idica en la delegacion.
> gestiones sin puntajes el delegado al revisar una actividad deside si asignar el puntaje, y el funcionario elige el item si el item no tiene metas no suma puntaje.

> *La frase anterior sobre felicitaciones y reclamos corresponde a la regla histórica R7 y se conserva como evidencia; el R7 revisado la reemplaza.*

> en organizaciones comunitarias si es para esta etapa pero dejomos lo para despues.

> que las nuevas reglas apliquen para todo desde ahora

> el sistema es un prototipo, el historial de la base de datos es solo ficticio.

La aclaración posterior sobre día de carga sustituye la primera mención de fecha de realización para el límite de siete. La aplicación global sobre datos ficticios sustituye la propuesta anterior de conservar reglas de cálculo históricas. No se fija el 1 de noviembre: aquella fecha fue solo un ejemplo, no un acuerdo.

Precisión posterior para R2: el usuario eligió «Mantener el cierre el lunes (recomendado)» para una semana de realización de lunes a domingo, con plazo hasta el lunes siguiente inclusive sin excepción por feriados. Esto resuelve P1.

## Alcance de esta revisión

La investigación original fue documental y estática. La primera entrega ejecutó 630 pruebas aisladas y comprobación funcional en Ego Lite sobre datos efímeros. La ampliación tiene su evidencia propia en `odd/tasks/weekly-close-120-cap.md`; no confundirla con aquella suite ni con la implementación de todos los requisitos de octubre. Las guías de [ingreso actual](ingreso-funcionario.md) y [Tubo actual](tubo-seguimiento.md) distinguen la evidencia por entrega.

La integración del R7 revisado tiene su evidencia en `agenda/tests/test_reconocimientos_integracion.py`, `cuentas/tests/test_alertas_reconocimientos.py`, `agenda/tests/test_tope_cumplimiento.py` y `organizacion/tests/test_felicitaciones_reclamos.py`, ejecutadas con base en memoria y sin aplicar migraciones a una base activa.
