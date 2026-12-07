# Requerimiento: registro de beneficios para infancias por festividad

Planificación del requerimiento que hoy vive en un formulario externo y una planilla. Documento de alcance y diseño; **no hay implementación**.

## 1. Origen y evidencia

Fuente: `Copia INACAP 3ER COMPAÑIAS MATRIZ SGR TRIMESTRE 2026 REV (1).xlsx`, primera pestaña `REGALOS NIÑOS`.

La pestaña está casi vacía: solo cinco celdas y cuatro imágenes. El contenido real son las capturas de un formulario de Google titulado **«INSCRIPCIÓN BENEFICIARIOS ACTIVIDAD FIN DE AÑO - INFANCIAS 2026»**.

| Celda | Contenido | Lectura |
|---|---|---|
| I1, I2, I3 | `NAVIDAD`, `DIA DEL NIÑO`, `ANIVERSARIO` | El proceso se repite por festividad; no es un evento único |
| H4 | `RUT= UNA VEZ INGRESADO QUE SEÑALE.....RUT YA` | Necesitan avisar cuando el RUT ya fue registrado: hoy no hay control de duplicados |
| B5 | `RUT DEL MENOR` | El beneficiario es un menor, no el funcionario que carga |

Campos del formulario, **todos obligatorios**:

1. Correo electrónico de quien ingresa la solicitud.
2. Unidad municipal que ingresa la solicitud, desde una lista: Delegación Las Compañías, La Pampa, La Antena, Rural, Avenida del Mar, Centro, Gabinete, DIDECO, Departamento de la Familia, Otro. **Decisión del equipo: solo delegaciones.** Gabinete, DIDECO, Departamento de la Familia y «Otro» quedan fuera del alcance.
3. Nombre del menor beneficiario.
4. RUT del menor, sin puntos, con guion; si tiene menos de 8 dígitos, con cero al inicio.
5. Rango de edad: 0-2, 3-5, 6-8, 9-10 u Otro.
6. Género del menor: masculino o femenino.
7. N° de folio de la Cartola RSH donde está registrado el menor.
8. Tramo del RSH, expresado como porcentaje en la cartola.
9. JJ.VV. o agrupación que solicita.
10. Teléfono de contacto de nueve dígitos.

## 2. Problema actual

- La inscripción no queda en el sistema: se carga a mano en una planilla.
- **Nada impide inscribir dos veces al mismo menor**, y el propio archivo deja anotado que necesitan detectarlo.
- No hay estado del beneficio: no se sabe si el regalo se entregó, a quién y cuándo.
- **Un mismo menor puede quedar inscrito por dos delegaciones distintas**, y nadie lo detecta porque cada una lleva su planilla.
- No hay puntaje asociado: el trabajo de inscribir y entregar no se refleja en las metas, salvo que se anote aparte.
- No hay permisos: cualquiera con el enlace puede cargar datos de menores.
- No hay reportes por unidad, agrupación ni festividad.
- El tramo del RSH se escribe como texto libre, lo que hace imposible comparar o filtrar.

## 3. Alcance propuesto

### Entidades

| Entidad | Campos | Notas |
|---|---|---|
| Festividad | Nombre, año, fecha del evento, apertura y cierre de inscripción, cupo opcional, activa | Reemplaza las tres etiquetas de la planilla; debe permitir crear una nueva sin tocar código |
| Inscripción de beneficiario | Festividad, delegación, nombre del menor, RUT, rango de edad, género, folio RSH, tramo RSH, agrupación, teléfono, correo de quien registra, código, fecha y hora, usuario creador, **funcionario asignado**, quién asignó y cuándo | Creación limitada a Administrador, Coordinador y Delegado; el delegado la asigna a un funcionario |
| Entrega y puntaje | Inscripción, estado, fecha, responsable, ítem asignado, punto confirmado por el delegado | Marca de entregado; sin archivo ni foto |
| Catálogos | Rangos de edad, tramos RSH | Valores fijos, no texto libre |
| Agrupación | Nombre, unidad, activa | Reutilizar organizaciones comunitarias y juntas de vecinos existentes |
| Menor beneficiario | Referencia al maestro de personas existente: nombre y RUT validado | No crear un maestro paralelo; depende de la rama de identidad en curso |
| Cupo | Festividad y delegación, cada uno con su límite opcional | Ambos niveles conviven; se bloquea el que se agote primero |

### Reglas de negocio

| ID | Regla |
|---|---|
| RN-01 | Un mismo RUT no puede inscribirse dos veces en la misma festividad, **en ninguna delegación**. El intento se rechaza con el mensaje «RUT ya ingresado» y no crea registro. Al funcionario se le informa solo que existe en otra delegación; el detalle de dónde y cuándo lo ve su delegado y Administración. |
| RN-02 | El RUT se valida con dígito verificador y se normaliza sin puntos y con guion. Se guarda normalizado y **no se repone el cero inicial** que pedía el formulario: no cambia la identidad de la persona. |
| RN-03 | El rango de edad se elige del catálogo activo. El RUT chileno no codifica la edad, así que no se valida coherencia con él: si el municipio necesita esa verificación, debe registrarse la fecha de nacimiento del menor. |
| RN-04 | El tramo RSH es un valor del catálogo, expresado en porcentaje; no texto libre. |
| RN-05 | El teléfono debe tener nueve dígitos y comenzar con 9. |
| RN-06 | La unidad municipal se elige del catálogo; no se escribe a mano. |
| RN-07 | La agrupación debe existir en el catálogo o registrarse antes, con su unidad. |
| RN-08 | No se inscribe fuera de la ventana de la festividad ni con la festividad cerrada. La ventana **solo condiciona la creación**: asignar, validar y entregar pueden ocurrir después del cierre, porque la entrega ocurre cerca o después del evento. |
| RN-09 | Un beneficiario no puede recibir dos regalos en la misma festividad, aunque cambie la unidad que lo inscribe. |
| RN-10 | Una inscripción con entrega registrada no se edita; se corrige con un registro de ajuste y queda auditado. |
| RN-11 | El cupo puede definirse por festividad, por delegación o en ambos niveles. Al agotarse cualquiera de los aplicables se bloquean nuevas inscripciones y se informa cuál se agotó. |
| RN-12 | Todo cambio de estado queda auditado con usuario, fecha y hora. |
| RN-13 | La delegación se elige entre las **delegaciones activas** del sistema. No se aceptan unidades internas ni texto libre. |
| RN-14 | El beneficio **no puntúa automáticamente**. El cierre de las inscripciones lo registra el Delegado y el sistema sube una actividad con evidencia pendiente; el aporte del beneficio a la meta es una decisión del Delegado en la revisión de actividades. Con la meta personal del asignado y la decisión explícita, el cierre aporta **una** unidad a su avance; sin meta propia no aporta. La actividad del cierre no tiene contacto ni teléfono del menor y esa ausencia solo se exime para la constancia de un cierre ya registrado (ver la actualización, sección 10). |
| RN-15 | Cuando el delegado confirma el punto, se respetan las exclusiones vigentes: no puntúa sin entrega registrada, ni si el beneficiario es el delegado, y el aporte queda sujeto al tope del 120 %. |
| RN-16 | El RUT, el folio RSH y el teléfono se conservan mientras la festividad está activa y **doce meses** después de su cierre, con el plazo configurable. Al vencer se eliminan y quedan los agregados. **No hay excepciones**: ningún registro se conserva más allá del plazo, ni siquiera por un reclamo. |
| RN-17 | **Crear** una inscripción requiere rol Administrador, Coordinador o Delegado. El funcionario no crea inscripciones. |
| RN-18 | El delegado **asigna** cada inscripción a un funcionario de su delegación. Queda registrado quién asignó y cuándo, y la asignación puede cambiarse mientras no haya entrega. |
| RN-19 | La inscripción es un **proceso aparte**: no consume el cupo diario de siete registros ni queda sujeta a la ventana de cierre semanal. Su única ventana es la de la festividad. |
| RN-20 | Un mismo beneficio no puede contabilizarse dos veces, como actividad y como beneficio. Si ya aportó por una vía, la otra lo rechaza. |
| RN-21 | El criterio para elegir beneficiarios cuando faltan regalos **no lo decide el sistema**: se gestiona fuera y el sistema solo registra el resultado. |
| RN-22 | El punto confirmado acredita **siempre al funcionario asignado**, aunque la entrega la registre el delegado u otra persona autorizada. |
| RN-23 | La entrega se registra solo con la marca de entregado, fecha y responsable. No se adjuntan fotos ni documentos de entrega. |
| RN-24 | El menor se registra contra el maestro de personas existente, sin tabla propia de menores. Si el RUT ya existe en ese maestro, se reutiliza el registro. |

### Permisos

| Rol | Alcance |
|---|---|
| Funcionario | No crea inscripciones. Ejecuta las que le asigna su delegado: **valida y registra la entrega** de las suyas, y consulta solo las propias |
| Delegado | Crea inscripciones de su delegación, las **asigna a un funcionario**, **valida y registra la entrega**, y confirma el ítem y el punto. El punto acredita al asignado |
| Coordinador | Crea y consulta en su alcance; vista global del proceso |
| Administrador | Creación, vista global, detalle de duplicados entre delegaciones y exportaciones auditadas |

### No objetivos

- No se implementa un algoritmo de selección ni un ranking de beneficiarios: la priorización se maneja fuera y el sistema solo registra.
- No se admite autoservicio del vecino: la inscripción la abre un rol autorizado.
- No se modelan unidades internas como Gabinete, DIDECO o Departamento de la Familia.

### Recomendación sobre los datos de menores

El objetivo es evitar duplicidad sin repartir datos de niños entre delegaciones. Propuesta:

1. **RUT completo y folio RSH** visibles solo para el funcionario que registró, el delegado de esa delegación y Administración.
2. **En listados, reportes y exportaciones** el RUT va enmascarado y el folio RSH no aparece.
3. **Otras delegaciones nunca ven el detalle**: si intentan inscribir el mismo RUT, el sistema responde «RUT ya ingresado en otra delegación», sin nombre ni fecha.
4. **Exportar RUT** requiere rol Administrador, queda auditado y es una acción puntual, no un botón permanente.
5. **Capturas de evidencia** no incluyen RUT completo ni cartola RSH.
6. **Retención:** es el plazo durante el cual el sistema conserva el RUT, el folio RSH y el teléfono después del cierre de la festividad. Al vencer, esos datos se eliminan y quedan solo los totales. Ver las opciones abajo.

### Qué significa el plazo de retención

La inscripción guarda datos que identifican a un niño: nombre, RUT, folio y tramo RSH, teléfono. Sirven para acreditar la entrega y responder reclamos. Pero **conservarlos para siempre multiplica el riesgo**: una filtración de hace cinco años sigue exponiendo a esos niños.

Opciones, con su consecuencia:

| Opción | Qué implica | Riesgo |
|---|---|---|
| A. Doce meses tras el cierre | Alcanza para el cierre administrativo, una auditoría del año y reclamos tardíos razonables | Equilibrado; es la recomendación |
| B. Cinco años | Cubre reclamos formales de largo plazo | Más datos expuestos por más tiempo, sin uso operativo |
| C. Sin plazo | Nada se elimina nunca | Máximo riesgo, sin beneficio operativo |
| D. Al mes del cierre | Se borra apenas termina el evento | Mínimo riesgo, pero un reclamo posterior queda sin respaldo |

Decidido: **A**, doce meses con plazo configurable y **sin excepción por reclamo**. El plazo se ajusta desde configuración, no en código. Consecuencia asumida: un reclamo posterior al plazo no tendrá respaldo en el sistema.

### Reportes

- Inscritos, validados, entregados y pendientes por festividad.
- Desagregado por unidad municipal y por agrupación.
- Intentos de duplicado rechazados, para detectar doble postulación.
- Rango de edad y género, solo agregados, sin datos personales.

## 4. Requisitos funcionales

| ID | Requisito | Criterio de aceptación |
|---|---|---|
| REQ-01 | Crear y administrar festividades | Se puede crear una festividad con ventana de fechas; sin código nuevo |
| REQ-02 | Uso de delegaciones existentes | Solo se ofrecen delegaciones activas; no se cargan unidades internas ni texto libre |
| REQ-03 | Catálogos de rango de edad y tramo RSH | Valores administrables, sin texto libre en el alta |
| REQ-04 | Inscripción de un menor | Todos los campos obligatorios validados en servidor |
| REQ-05 | Validación y normalización de RUT | Rechaza DV inválido y normaliza el formato guardado |
| REQ-06 | Detección de duplicado | Segundo intento en la misma festividad se rechaza con mensaje claro y sin crear registro |
| REQ-07 | Ventana de inscripción | Fuera de plazo no se inscribe y no se altera ningún dato |
| REQ-08 | Edición controlada | Se edita mientras no haya entrega; después queda auditado |
| REQ-09 | Registro de entrega | Se marca entregado con fecha y responsable; no se puede duplicar |
| REQ-10 | Consulta y filtros | Por festividad, unidad, agrupación, estado y rango de edad |
| REQ-11 | Búsqueda por RUT o nombre | Devuelve la inscripción si el usuario tiene alcance sobre ella |
| REQ-12 | Reportes agregados | Cifras coinciden con los registros filtrados |
| REQ-13 | Permisos por rol y delegación | Acceso denegado fuera del alcance, comprobado en servidor |
| REQ-14 | Auditoría | Cada cambio de estado deja usuario y fecha |
| REQ-15 | Duplicado entre delegaciones | El segundo intento desde otra delegación se rechaza igual, sin revelar datos del menor |
| REQ-16 | Cierre de inscripciones | El delegado crea la asignación de cierre con cargo plantilla, funcionario individual e ítem, y la cierra; el sistema sube una actividad con evidencia pendiente que se revisa por el flujo normal de actividades. El aporte a la meta personal del asignado se decide en esa revisión y requiere su asignación de meta individual (sección 10) |
| REQ-17 | Retención de datos | Cumplido el plazo, se eliminan RUT, folio RSH y teléfono de todos los registros vencidos, sin excepciones, y se conservan los agregados |
| REQ-18 | Creación restringida | Solo Administrador, Coordinador y Delegado crean inscripciones; el funcionario recibe rechazo también por URL directa |
| REQ-19 | Asignación a funcionario | El delegado asigna la inscripción a un funcionario de su delegación y el cambio queda auditado |
| REQ-20 | Proceso independiente | La inscripción no consume cupo diario ni ventana semanal; solo respeta la ventana de la festividad |
| REQ-21 | Sin doble conteo | El sistema impide que el mismo beneficio aporte como actividad y como beneficio |
| REQ-22 | Acreditación al asignado | El punto va al funcionario asignado, sin importar quién registró la entrega |
| REQ-23 | Cupo en dos niveles | Se puede fijar cupo por festividad y por delegación; al agotarse uno, se bloquea e informa cuál |
| REQ-24 | Entrega sin archivo | Marcar entregado no exige ni permite adjuntar archivos de entrega |
| REQ-25 | Reutilización del maestro de personas | Un menor se vincula al registro existente por RUT; no se crea un maestro paralelo |

## 5. Casos de prueba propuestos

| Caso | Tipo | Qué comprueba |
|---|---|---|
| CP-01 | Positivo | Inscripción completa válida y código generado |
| CP-02 | Negativo | RUT con dígito verificador incorrecto |
| CP-03 | Negativo | Mismo RUT, misma festividad, segunda unidad: rechazo |
| CP-04 | Positivo | Mismo RUT en otra festividad: se permite |
| CP-05 | Límite | Inscripción el último día de la ventana y el día siguiente |
| CP-06 | Negativo | Teléfono de ocho dígitos o sin 9 inicial |
| CP-07 | Negativo | Tramo RSH fuera del catálogo |
| CP-08 | Permisos | Funcionario de otra delegación no ve ni edita el registro |
| CP-09 | Estado | Entrega duplicada rechazada; registro posterior inmutable |
| CP-10 | Cupo | La inscripción que excede el cupo se rechaza sin efectos |
| CP-11 | Reporte | Totales por delegación coinciden con los registros |
| CP-12 | Duplicado entre delegaciones | Alta en una delegación y reintento en otra: rechazo sin crear registro ni revelar el nombre |
| CP-13 | Puntaje | Beneficio cerrado sin decisión del delegado no suma; aprobar la evidencia tampoco suma. Con la decisión explícita y la meta personal del asignado el cierre aporta una unidad, y sin meta propia no aporta (sección 10) |
| CP-14 | Retención | Al superar el plazo, el RUT deja de estar disponible y el agregado se conserva |
| CP-15 | Permisos de creación | Un funcionario no puede crear una inscripción, ni por URL directa |
| CP-16 | Asignación | El delegado asigna a un funcionario de su delegación; asignar a otra delegación se rechaza |
| CP-17 | Proceso aparte | Inscribir un beneficio con el cupo diario agotado se permite; no altera el contador diario |
| CP-18 | Sin doble conteo | Un beneficio ya puntuado no puede volver a aportar como actividad, y al revés |
| CP-19 | Acreditación | El delegado registra la entrega de una inscripción asignada y el punto acredita al funcionario asignado, no a quien la registró |
| CP-20 | Cupo por delegación | Con cupo global disponible y el de la delegación agotado, la inscripción se rechaza indicando el nivel agotado |
| CP-21 | Entrega simple | Marcar entregado solo pide fecha y responsable; no hay carga de archivos |
| CP-22 | Persona existente | Un RUT ya presente en el maestro de personas se reutiliza, sin duplicar el registro del menor |
| CP-23 | Sin excepción | La limpieza borra RUT, folio y teléfono de todos los registros vencidos, sin excepción, y los agregados siguen disponibles |

Cada caso debe registrar precondiciones, perfil, datos, pasos, resultado esperado y obtenido, evidencia y defecto asociado, como exige la pauta.

## 6. Decisiones abiertas

Resueltas por el equipo:

1. **Alcance de unidades:** solo delegaciones. Se descartan Gabinete, DIDECO, Departamento de la Familia y «Otro».
2. **Duplicidad:** se controla por RUT único en toda la festividad, sin importar la delegación, con visibilidad escalonada según la recomendación de la sección 3.
3. **Puntaje:** el beneficio puede aportar a la meta, pero solo si el delegado asigna el ítem y confirma el punto al cerrar la festividad.
4. **Quién inscribe:** no hay autoservicio del vecino. La inscripción la crea un rol autorizado y el delegado la asigna a un funcionario.
5. **Selección de beneficiarios:** la maneja el funcionario fuera del sistema; el sistema solo registra.
6. **Cupo diario y cierre semanal:** es un proceso aparte; no consume el cupo de siete ni la ventana semanal.
7. **Permisos de creación:** el funcionario **ejecuta** lo que el delegado le asigna y no crea inscripciones. Crean Administrador, Coordinador y Delegado.
8. **Acreditación del punto:** el punto confirmado acredita siempre al funcionario asignado, aunque la entrega la registre otra persona.
9. **Cupo:** el sistema permite cupo por festividad, por delegación o en ambos niveles.
10. **Entrega:** solo marca de entregado, con fecha y responsable. Sin foto ni firma.
11. **Maestro de personas:** se reutiliza el maestro existente; el menor no tiene tabla propia.
12. **Plazo de retención:** doce meses desde el cierre, configurable, con excepción para reclamos abiertos.

**Todas las decisiones de producto de este requerimiento están cerradas.** Lo que falta es implementación y depende de que aterrice la rama de identidad y personas para reutilizar el maestro de RUT.

## 7. Riesgos

- **Datos sensibles de menores:** RUT, folio y tramo RSH identifican a un niño. Requieren acceso mínimo, minimización y no exponerse en reportes ni en capturas de evidencia.
- **Duplicidad entre delegaciones:** es el riesgo central. Se controla con unicidad por festividad en el RUT normalizado, no con avisos manuales, porque dos delegaciones trabajan en paralelo y nadie ve la planilla de la otra.
- **Puntaje sin respaldo:** confirmar el punto sin entrega registrada inflaría metas. La confirmación del delegado debe exigir entrega previa.
- **Doble conteo:** si el beneficio se registra además como actividad, el funcionario cobra dos veces por el mismo hecho. Requiere bloqueo explícito, no una convención.
- **Proceso fuera del cupo:** al no consumir el cupo diario ni la ventana semanal, el beneficio queda como vía paralela. Debe auditarse igual que una actividad.
- **Duplicación de estructuras:** crear un maestro de personas paralelo al que ya está en desarrollo generaría dos fuentes de verdad.
- **Alcance frente al plazo:** este requerimiento no figura en la lista mínima de la pauta vigente. Sumarlo compite con lo pendiente para el 26 o 30 de noviembre.

## 8. Orden de implementación sugerido

1. Festividad y acotación a delegaciones existentes.
2. Creación restringida, asignación al funcionario e inscripción con detección de duplicado entre delegaciones, que es el dolor explícito de la planilla.
3. Consulta, filtros y búsqueda por RUT.
4. Entrega, estados y confirmación de puntaje por el delegado.
5. Reportes agregados, auditoría, bloqueo de doble conteo y limpieza por plazo de retención.

Sin los pasos 1 y 2 el resto no aporta: la planilla ya cubre la captura, lo que falta es control.

## 9. Relación con la Evaluación 3

Este requerimiento toca varias áreas de la pauta: catálogos y delegaciones (PI-02), registro con validaciones (PI-03), estados y bloqueo posterior (PI-05), metas y confirmación de puntaje (PI-04), búsqueda y filtros (PI-08) y permisos con datos sensibles (PI-18). Es buen material para demostrar reglas de negocio reales, pero **solo debe sumarse si el equipo confirma que alcanza el plazo**; no reemplaza lo pendiente de la pauta.

Ver también [pendientes de la Evaluación 3](evaluacion-3/pendientes-proyecto-integrado.md) y [requerimientos de octubre](requerimientos-octubre-2026.md), que no cubren este caso.

**Seguimiento:** registrado en el tablero como issue #28, con prioridad P2.

## 10. Actualización: cierre por asignación

Decisión del equipo (L1-L4): el punto del beneficio **es uno solo y se decide al
terminar las inscripciones**, no por cada menor entregado. El Delegado crea la
inscripción de la festividad y la asigna a un cargo o empleado individual, que
completa las inscripciones y entrega la actividad finalizada; después el Delegado
la revisa y decide el punto igual que en el flujo de actividades.

Lo implementado:

- Asignación de cierre por festividad, con el cargo como plantilla y un
  Funcionario individual, sin bolsa compartida por cargo.
- El Funcionario asignado registra a los menores solo bajo su asignación abierta;
  la ventana, el cupo y el duplicado por RUT se aplican igual que en el alta
  directa, que conserva su comportamiento para Administración, Coordinación y
  Delegación.
- Al cerrar, el sistema sube **una** actividad por asignación con evidencia
  pendiente, sin datos del menor ni contacto o teléfono inventados, y sin
  aprobación automática; la revisión es la del flujo normal de actividades.
- La confirmación del punto por cada inscripción se retira. Lo ya confirmado se
  conserva como historial de solo lectura y su aporte queda intacto.
- La actividad del cierre se integra al avance personal sin una fórmula nueva: la
  falta de contacto y teléfono se exime solo para la constancia de un cierre ya
  registrado, cuya asignación coincide en dueño, ítem y delegación. La aprobación
  de la evidencia no puntúa; el Delegado decide explícitamente y el aporte —una
  unidad— requiere la meta individual del asignado para el ítem y el período. Sin
  meta propia no aporta y la plantilla del cargo no la reemplaza.

Límite conocido: la prueba con dos procesos reales sobre una base compartida
queda pendiente; la suite comprueba el contrato serializado, no una carrera real.
