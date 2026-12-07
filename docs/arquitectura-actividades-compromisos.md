# Arquitectura de Actividades y Compromisos

## Base: T1 (S1–S4)

El ingreso HTTP conserva las rutas y permisos actuales. `FormularioIngreso` elige el destino por fecha; la vista arma una entidad con `destino.save(commit=False)` y entrega la foto opcional al comando correspondiente. Ninguno de los dos `ModelForm` redefine `save()` ni tiene relaciones muchos-a-muchos que guardar después.

- `registrar_actividad` revalida el plazo semanal antes de consumir cupo. Guarda la actividad y su evidencia original (si se adjunta) en la misma operación atómica.
- `registrar_compromiso` usa `Solicitud`, no una entidad nueva. Delega el alta y el envío opcional de foto a `gestion_solicitudes`, conservando sus reglas de identidad, cupo, revisión y movimientos. Si falla el envío, la transacción exterior revierte el alta.
- La vista conserva el manejo de `ValidationError`, los mensajes y las redirecciones. No cambian el esquema, los permisos ni el puntaje.

```mermaid
flowchart LR
    F[Funcionario] --> A([Registrar actividad realizada])
    F --> C([Registrar compromiso futuro])
    F --> E([Adjuntar foto opcional])
    E -.-> A
    E -.-> C
```

| Contrato verificado en SQLite | Prueba |
| --- | --- |
| Registro directo, cupo compartido, evidencia pendiente y foto de solicitud por verificar; reversión si la foto es inválida | `test_servicio_registro.py` |
| Mensajes, redirecciones, compatibilidad de POST y restricciones de entrada | `test_ingreso_funcionario.py` |
| Plazo semanal y revalidación antes del cupo y de escribir archivos | `test_cierre_semanal.py` |
| Límite diario y exclusiones vigentes | `test_cupo_diario.py` |

## T2: entradas separadas de actividad y compromiso (S2–S6)

- **Registrar actividad realizada** (`actividad_realizada`): formulario para funcionarios, con fecha hasta hoy (validada en servidor) y publicación opcional en El Tubo.
- **Nuevo compromiso** (`compromiso_nuevo`): guarda una `Solicitud` con `fecha_limite`. El funcionario registra a su nombre y puede adjuntar foto; el delegado conserva el formulario de asignación acotado a su delegación.
- Ambas entradas reutilizan el autocompletado comunal existente, el cupo compartido y los servicios actuales. No cambian los registros, el esquema ni el puntaje.
- `/nueva/` y `/solicitudes/nueva/` (relativas a la app) conservan sus contratos anteriores, incluido el despacho de POST ISO por fecha. `test_ingresos_separados.py` cubre las entradas y su compatibilidad.

- Inicio, perfil, Mis actividades, menú del funcionario y El Tubo enlazan a `actividades:actividad_realizada` para registrar actividades. Los accesos de alta de compromisos en El Tubo y en la modalidad de asignación territorial, así como la ayuda de Mis actividades, enlazan a `actividades:compromiso_nuevo`.
- La navegación marca la sección correspondiente tanto en las URLs nuevas como en las anteriores. El cambio de enlaces no modifica el destino de los formularios existentes ni sus permisos.

El **ítem medible** es la única clasificación de la actividad. Se reutiliza el catálogo de ítems y su alcance por cargo y delegación. Servicio, tipo y subtipo son requisitos obsoletos: no se agregan campos, catálogos ni migraciones para ellos. Esta decisión no cambia las exclusiones de puntaje que debe aplicar la revisión.

### Pantalla guiada compartida (S5)

Solo en `compromiso_separado`, el alta de compromiso usa el mismo diseño guiado del ingreso de actividad: cabecera con migaja de vuelta a El Tubo, píldora del cupo diario real (`resumen_cupo_diario`) que provee `_alta_compromiso`, tarjetas numeradas en el mismo orden (1 fecha/ítem/descripción, 2 datos de la solicitud con el vínculo comunal y su ícono, 3 evidencia solo cuando hay foto disponible) y resumen lateral compartido.

El resumen lateral vive en el parcial reutilizable `templates/actividades/partials/resumen_ingresos.html` (filas reales de responsable, delegación, ítem y evidencia; la fila de evidencia solo cuando el registro admite foto) y los campos usan el parcial existente `ingreso_campo.html`, que ahora acepta `ayuda`/`requisito` opcionales para textos propios del alta (por ejemplo «Puede superar el período actual.») sin alterar el comportamiento del ingreso de actividad. La fila de botones reutiliza `.acts` con un único destinatario «Ingresar compromiso» y el regreso a El Tubo; no introduce `accion_guardado` ni éxito por doble destino. El script `ingreso.js` sigue cargando: si no hay campo `fecha`, omite la lógica de destino y conserva el resumen en vivo y el foco tras un rechazo.

El contexto accesorio de solicitud (`nueva` de delegado, `separado=False`) conserva su interfaz cableada anterior (`.ui-panel--form` con la navegación de asignación). El POST heredado ISO, los permisos, los campos, sus límites y validaciones no cambian. `test_ingresos_separados.py` añade `DisenoCompromisoSeparado` para las dos entradas y la pantalla accesoria. No se agregaron valores de color nuevos: la pantalla reutiliza los tokens existentes de `ingreso.css`.

### Verificación de navegación y compatibilidad

Resultado: 54 pruebas aprobadas en SQLite en memoria; `git diff --check` sin observaciones.

```sh
DJANGO_DB_NAME=:memory: PYTHONUTF8=1 python manage.py test actividades.tests.test_navegacion actividades.tests.test_ingresos_separados agenda.tests.test_seguimiento agenda.tests.test_tubo_composicion agenda.tests.test_tubo_delegacion agenda.tests.test_tubo_pestanas --noinput
git diff --check
```

## T2b: correcciones de la entrada separada y detalles completos (S5)

Tarjetas de corrección (T2). La entrega separada de evidencia queda pendiente: ver «Pendiente».

- **Registrar actividad separada sin Tubo:** la página de la entrada separada (`actividad_realizada`) termina exactamente en dos acciones: «Guardar actividad» y «Volver». Se retiró el botón tipo «Guardar e ingresar al Tubo» y la casilla condicional de publicación de agenda; el resumen de errores ya no ofrece ambos. Un POST que todavía trae `accion_guardado=tubo` no conserva el comportamiento antiguo: guarda la actividad común sin publicarla y redirige a Mis actividades. La ruta heredada `/nueva/` conserva su contrato completo con los dos botones y su despacho por fecha (verificado en `test_acciones_tubo.py`), de modo que solo la entrada separada cambia.
- **Arqueo completo de la actividad:** el parcial nuevo `templates/actividades/partials/arqueo_actividad.html` alimenta la ficha ampliada de Mis actividades («Ver detalle completo» por fila, con la descripción íntegra, acción, contacto declarado, teléfono, territorio y vínculo comunal) y la misma ficha de la Mesa del Delegado. La conciliación del vínculo muestra la instantánea guardada junto al nombre vigente del catálogo cuando difieren; sin vínculo no inventa valores. El modo lista (recorte, búsqueda, paginación), el alcance por delegación y los roles globales no cambian: la ficha usa solo datos que el rol autorizado ya consee en la misma página.
- `test_detalle_completo.py` cubre los dos detalles, la conciliación y el alcance delegacional; `test_ingreso_diseno.py` añade la clase de las dos acciones exactas en la ruta separada (incluido el re-render rechazado) y `test_ingresos_separados.py` equilibra el POST con el botón retirado.

## T4: primera extracción de la revisión de puntaje (S1–S4, S6)

`actividades/puntajes.py` contiene el comando `revisar_puntaje`. La vista sigue llamando a `Actividad.revisar_puntaje`, un adaptador que conserva la firma histórica y delega las confirmaciones al servicio. La vista conserva sus permisos, mensajes, redirecciones y el tratamiento de los bloqueos de SQLite como HTTP 409.

El servicio relee al actor y a la actividad, bloquea el período abierto y actualiza la decisión solo si la revisión aún coincide, la evidencia sigue aprobada y no hay corrección pendiente. La actualización, la resolución de correcciones aprobadas y el historial comparten una transacción. No cambian las reglas de aporte ni los datos históricos; el ítem medible sigue siendo la única clasificación.

## T4: elegibilidad canónica (S2–S5, S7)

La revisión usa los campos existentes `tipo_confirmado` y `beneficiario_confirmado`. El formulario compartido envía confirmaciones explícitas al servicio, que las guarda en la misma escritura condicional que la decisión y añade un evento al historial. El ingreso y la clasificación no cambian.

`Actividad.puntuables` aplica las confirmaciones también a las decisiones históricas, sin reescribir datos. El vínculo real de la constancia de Beneficios conserva la exención de contacto y teléfono en la consulta y en la revisión. La ruta directa permite revisar de nuevo una decisión favorable en período abierto.

### Estados de revisión

Una decisión histórica favorable sin confirmaciones suficientes se muestra como pendiente de revisión, no como evidencia rechazada. La bandeja y el contador comparten el criterio; los bloqueos por período cerrado o corrección conservan su prioridad.

```mermaid
flowchart LR
    F[Funcionario] --> A([Registrar actividad ejecutada])
    F --> C([Registrar compromiso])
    D[Delegado] --> E([Revisar evidencia])
    D --> P([Revisar puntaje])
    E -->|Evidencia aprobada| P
    H[Decisión histórica sin confirmar] --> P
    P -->|Confirmaciones y contacto válidos| M[Puede aportar al ítem]
    P -->|Exclusión confirmada| N[No aporta al ítem]
```

| Regla | Prueba |
| --- | --- |
| No aportar hasta confirmar; mantener evidencia y decisiones históricas | `actividades/tests/test_puntaje_simplificado.py` |
| Bandeja, contador y detalle de compromiso coherentes; respetar período y corrección | `actividades/tests/test_puntaje_pendiente.py` |
| Conservar el caso especial de contacto de una constancia legítima de Beneficios | `actividades/tests/test_revision_cierre_cobertura.py` |

## T4: cierre de un compromiso aprobado (S2–S5)

`gestion_solicitudes.revisar` conserva los permisos, el reclamo de revisión y las decisiones de rechazo o aprobación. Tras aprobar, `cierres.persistir_cierre_aprobado` valida la solicitud, crea la actividad del funcionario con la fecha local de aprobación y conserva los vínculos y datos del ingreso. Reutiliza la ruta protegida de la foto sin escribir otro archivo y usa la aprobación canónica de evidencia, con sus validaciones y efectos existentes.

La aprobación de evidencia precede al enlace de la actividad y al cambio a `Realizado`; el movimiento de cierre se registra al final. Todo comparte la transacción del reclamo de revisión. No hay otro consumo de cupo ni cambios de puntaje. `test_cierre_compromiso.py` cubre por HTTP el cierre, la repetición con revisión obsoleta, la reversión por período cerrado y el cupo sin cambios.

## T5: cierre fuera de plazo en Agenda Colectiva (S2–S5)

El listado, la ficha y el detalle muestran «Cerrado fuera de plazo» al responsable y al delegado autorizado solo cuando el compromiso está `Realizado` y la fecha registrada de su actividad vinculada es estrictamente posterior a la fecha límite. Esa fecha representa la aprobación en el flujo histórico, no necesariamente la ejecución. Si falta el vínculo o una fecha, no se muestra la etiqueta; nunca se sustituye por la fecha de hoy.

`actividades/alertas.py` comparte la regla de lectura entre seguimiento y detalle. El listado carga la actividad vinculada con el ORM junto con los resultados paginados. La etiqueta no cambia el estado, las alertas de vencimiento, los filtros de urgencia ni los agregados globales. No añade filtros, escrituras ni migraciones.

`agenda/tests/test_cierre_fuera_de_plazo.py` verifica fechas anteriores, iguales y posteriores al plazo, compromisos sin cierre, filtros y visibilidad por rol.

## T6: reprogramación acotada (S5, S8)

Desde el detalle protegido, `actividades:solicitud_reprogramar` recibe POST con CSRF. El comando tipado `gestion_solicitudes.reprogramar` relee al delegado activo, verifica el alcance de su delegación y reclama la revisión esperada. Solo admite compromisos `Ingresado`, `Pendiente` o `En proceso` sin foto enviada; una foto rechazada que aún se conserva también impide reprogramar. La fecha debe ser distinta de la anterior y no anterior a hoy (fecha local), con motivo obligatorio.

La revisión, el cambio de plazo y la adición al historial comparten una transacción. `MovimientoSolicitud` no tiene campo de acción: se documenta el prefijo `Reprogramación` en `detalle`, seguido del plazo ISO anterior y nuevo, el estado anterior y nuevo (idénticos) y el motivo. El actor y la marca temporal se guardan en sus campos existentes. No hay migración ni cambios de reasignación, cupo o puntaje; las alertas canónicas leen el nuevo plazo. `test_reprogramar_compromiso.py` cubre el flujo y las denegaciones sin cambios parciales.

## Verificación en ambos motores

Las 19 pruebas focalizadas de entradas separadas, revisión pendiente de puntaje, cierre, reprogramación y cierre fuera de plazo pasaron en un contenedor MySQL 8.4 temporal (job-39). Las regresiones correspondientes también se probaron en SQLite. No se ejecutó la suite completa en MySQL ni se usó la base de datos en operación.

MySQL emitió `models.W036` para `CorreccionActividad`: no crea la restricción única condicional que protege una corrección activa por actividad en motores compatibles. La prueba focalizada no acredita ese invariante ante concurrencia en MySQL.

## Pendiente

La reasignación basada en ausencias esperará a la integración de `feature/modulo-ausencias` en la base común. La regla acordada permite al Delegado reasignar dentro de su delegación si la ausencia registrada cubre hoy o la fecha comprometida. Coordinación conserva la vista agregada. No se fusionaron las ramas ni se duplicó el modelo.

La separación restante de evidencia y la comprobación de concurrencia de correcciones en MySQL quedan pendientes.

En T2b queda pendiente (fuera de las superficies autorizadas de esa unidad) la tarjeta de corrección sobre la entrega de evidencia: cuando la actividad ya guarda el vínculo comunal (organización, contacto y territorio), la pantalla «Entregar evidencia» vuelve a mostrar el autocompletado del vínculo; la selección pertenece al alta de la actividad y no a la subida de evidencia. La corrección toca `templates/actividades/entregar.html` y `actividades/tests/test_vinculos_entrega.py` (ContratoVinculoTubo), archivos ajenos a la lista de superficie de la unidad, así que se reporta al coordinador sin implementar. La selección de organización sigue fijada en la tarjeta de alta.
