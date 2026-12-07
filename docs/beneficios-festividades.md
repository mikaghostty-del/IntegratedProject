# Registro de beneficios para infancias

Módulo `beneficios`: registra inscripciones de menores a los regalos de una festividad, controla que el mismo RUT no se inscriba dos veces entre delegaciones, asigna el trabajo al Funcionario, registra la entrega y cierra las inscripciones de cada asignación con una actividad que el Delegado revisa.

Las reglas de negocio, requisitos y casos de prueba que este documento resume están en [requerimientos de beneficios y festividades](requerimientos-beneficios-festividades.md); ese documento manda ante cualquier duda. Este describe **lo implementado**.

## Qué hace

Reemplaza el formulario externo y la planilla: la inscripción queda en el sistema con su estado, su responsable y su constancia, y el proceso es independiente del cupo diario y del cierre semanal (RN-19). Es un proceso separado porque inscribir y entregar un regalo no es una actividad de gestión: solo comparte el catálogo de actividades al crear el cierre de las inscripciones.

Las pantallas viven en `beneficios/urls.py` y la entrada **Beneficios** aparece en los cuatro menús por rol. Un despliegue que quite `beneficios` de `INSTALLED_APPS` o de `config/urls.py` rompe esa navegación.

| Pantalla | Nombre de ruta | Qué hace |
| --- | --- | --- |
| Listado | `beneficios:inscripcion_listado` | Inscripciones del alcance del actor, con filtros combinables, búsqueda por RUT o nombre y RUT enmascarado |
| Alta | `beneficios:inscripcion_crear` | Inscripción de un menor en una festividad dentro de su ventana |
| Detalle | `beneficios:inscripcion_detalle` | Datos del registro, RUT según visibilidad, acciones disponibles |
| Asignar | `beneficios:inscripcion_asignar` | Delegado asigna a un Funcionario de su delegación |
| Validar · Entregar · Anular | `beneficios:inscripcion_validar`, `…_entregar`, `…_anular` | Cambios de estado auditados |
| Cierre de inscripciones | `beneficios:cierre_listado` | Asignaciones de cierre y el cierre del Delegado |
| Cerrar asignación | `beneficios:cierre_cerrar` | Delegado cierra y el sistema sube la actividad |
| Reporte | `beneficios:reporte` | Agregados de una festividad, sin datos personales |

La ruta `beneficios:inscripcion_confirmar_puntaje` (confirmación del punto por
cada menor entregado) **se retiró**: el punto del beneficio se decide al cerrar
la asignación de inscripciones y no por inscripción. Lo ya confirmado con ese
flujo se conserva como historial de solo lectura en el detalle.

## Pantalla de inscripciones

El listado sigue la referencia visual actualizada conservando el fondo, el sidebar y el logo del sistema: usa `--bg`, `--surface`, `--line`, `--accent`, `--nav`, `--nav-2`, `--soft` y `--accent-fg` de `agenda/tema.css` y respeta ambos temas. Los degradados y los bordes translúcidos de la cabecera y del panel de detalle se componen con esos tokens (`linear-gradient` y `color-mix`), sin declarar una paleta propia ni redefinir `--bg`. La maqueta vive en `templates/beneficios/inscripcion_listado.html`, `beneficios/static/beneficios/beneficios.css` y, para el panel, `beneficios/static/beneficios/panel.js`. El estilo de la pantalla está bajo `.beneficios-pantalla` y el del contenido del detalle —compartido con la página— bajo `.beneficios-detalle`: el alta y el reporte conservan su maqueta y sus tablas.

- **Cabecera compacta.** Una pastilla de contexto (Beneficios / delegación / festividad), el título «Inscripciones y Entrega por Festividad» y las acciones de alta y reporte sobre el degradado del sistema, en menos de una franja de 130 px. La explicación de privacidad ya no ocupa un párrafo en la cabecera: queda como nota breve del listado, junto al título de la tabla.
- **Cuatro tarjetas de cifras.** Festividad activa con su ventana de inscripción, inscripciones totales con las altas de hoy, entregadas y validadas con el porcentaje de avance, y anuladas. Todo sale de una consulta agregada sobre el mismo queryset ya acotado al rol y a los filtros del listado. Si no hay filtro de festividad y hay varias en ventana, la tarjeta declara ese estado y aclara que las cifras suman todas las festividades del alcance; si no hay ninguna, lo dice. Sin inscripciones no se muestra porcentaje.
- **Pestañas y alcance.** Dos pestañas compactas —listado y formulario de alta cuando el rol puede crear— y el alcance de los datos a la derecha. El reporte se ofrece solo en la cabecera, según `puede_ver_reporte`, para no repetir la navegación.
- **Búsqueda y filtros.** Una tarjeta con la búsqueda por RUT normalizado o nombre y los cuatro selectores (festividad, delegación, estado y rango de edad) en una sola fila de escritorio, con la ayuda del RUT bajo el campo, el contador de resultados, `Filtrar` y `Limpiar filtros` solo cuando hay filtros reconocidos.
- **Listado de siete columnas.** Código, menor con su organización, RUT enmascarado, festividad con su delegación, rango, estado como píldora con color y texto, y el enlace `Ver detalle`. El código y el RUT no se parten; si la tabla no cabe, el desplazamiento queda confinado a `.tw`.
- **Sin selección automática.** Ninguna fila se resalta al cargar y ninguna ficha se precarga: el listado abre a todo el ancho y la persona elige la fila que quiere ver. El HTML inicial no incluye el RUT completo, el folio RSH ni el contenido del detalle, tampoco en atributos `data-`.
- **Estados vacíos.** Sin registros se explica que todavía no hay inscripciones; con filtros sin coincidencias se explica que ningún registro coincide y los filtros siguen en el formulario. El panel sigue cerrado en ambos casos.

En pantalla media las tarjetas y el panel se apilan: el detalle pasa bajo el listado y ocupa todo el ancho. En pantalla angosta los controles conservan su tamaño de toque y el desplazamiento horizontal de la tabla queda confinado a `.tw`, sin desbordar el documento.

## Panel de detalle en el listado

El detalle de una inscripción se abre en un panel lateral **dentro del listado**, sin cambiar de página. El panel está cerrado al cargar y ocupa aproximadamente el 45% del ancho cuando se abre; en pantalla angosta se apila bajo la tabla con el ancho completo.

- **Abrir.** El clic normal en `Ver detalle` de una fila pide la ficha autorizada y la muestra al lado del listado. El panel lleva el foco y se desplaza a la vista; la fila elegida queda marcada. La URL, los filtros, la página y el scroll del listado no cambian.
- **Cerrar.** `Volver al listado` dentro del panel y la tecla `Escape` cierran el panel, devuelven el foco al enlace de la fila y restauran el scroll del listado. Al cerrar, el contenido del detalle se elimina del documento de inmediato.
- **Cambiar de fila.** Elegir otra fila descarta el contenido anterior antes de la nueva respuesta, cancela la petición anterior y descarta cualquier respuesta que llegue tarde. Nunca se muestran dos fichas ni datos de la fila anterior.
- **Contenido.** Cabecera degradada con el código, la festividad y la delegación («Volver al listado» incluido); tarjeta de la persona beneficiaria con nombre, RUT según visibilidad escalonada, rango de edad, género, folio y tramo RSH, agrupación, teléfono y correo; tarjeta de festividad y entrega con los cuatro hitos reales del proceso —Inscrita, Validada, Entregada y Puntaje OK— con su fecha y su responsable, o el aviso explícito cuando la inscripción está anulada; y la tabla de auditoría con fecha, responsable y cambio. No se inventa un estado verificado de RSH: el sistema no registra ese dato. El botón «Volver al listado» vive sobre el degradado de la cabecera: su texto, borde, hover y foco se resuelven con los tokens del tema (`--accent-fg` y `color-mix`) para conservar el contraste en los temas claro y oscuro, sin tocar el fondo del documento ni la navegación.
- **Acciones.** El panel reutiliza los mismos formularios del detalle: asignar o cambiar la asignación, validar, registrar la entrega y anular, con sus campos, sus errores, su CSRF y sus permisos. La confirmación del punto por inscripción ya no existe; si la inscripción tiene un punto confirmado con el flujo anterior, el detalle lo muestra como historial. Los POST del panel se envían a las rutas de siempre y el resultado —éxito o error de validación— se muestra dentro del panel. Mientras un POST está en vuelo no se puede cerrar el panel, cambiar de fila ni reenviar el formulario. Si el resultado no se puede confirmar, el panel no repite la escritura: ofrece releer el estado guardado con un GET seguro. Un estado inesperado tampoco se interpreta como prueba de nada: con la redirección seguida el 403 puede venir del GET posterior a una escritura ya guardada y un formulario con errores también llega con 200, así que el aviso del panel declara el resultado incierto y nunca afirma «no se guardó nada». La única confirmación de un guardado es el contenido o el aviso que devuelve el servidor.
- **Lista al día.** Después de una acción confirmada, el panel relee el listado y las cifras con la URL actual —filtros y página incluidos— sin recargar la pantalla; la fila elegida sigue marcada si permanece en el listado. Si esa relectura falla, el panel lo dice de forma neutra: la lista puede mostrar datos anteriores y hay que recargarla; no se afirma un éxito ni una reversión que no consten, y los errores de validación que el servidor devolvió siguen visibles en el panel.
- **Respuestas que llegan tarde.** Cerrar o elegir otra fila invalida toda respuesta pendiente: la relectura del listado comprueba la ficha vigente antes de pedirla, después de cada espera y antes de reemplazar el listado, las cifras o el aviso. Ni un éxito ni un fallo de una relectura obsoleta tocan la ficha nueva, el listado ni el aviso de la selección vigente.

La página de detalle y el panel comparten el mismo contenido (`templates/beneficios/_detalle_contenido.html`) y la misma vista autorizada: `beneficios:inscripcion_detalle`. Con la cabecera `X-Beneficios-Panel: 1` la vista responde solo ese contenido, con los avisos flash incluidos una vez y `Cache-Control: private, no-store`; sin la cabecera responde la página completa de siempre, también sin caché. La cabecera no concede permisos: el rol, la delegación, la visibilidad del RUT y la protección CSRF se resuelven en la misma vista y las mismas rutas POST que ya existían, y por eso el panel no tiene endpoint propio.

**Sin JavaScript** nada de esto se interpone: cada fila conserva su enlace `Ver detalle` con la URL del detalle y los formularios siguen enviándose y redirigiendo como antes. El panel no se muestra, no reserva espacio y no queda un hueco vacío.

### Regresión funcional en navegador

`scripts/test_beneficios_panel.mjs` comprueba el comportamiento real del panel sobre el DOM público y las respuestas de red: abrir, cerrar y `Escape`, URL intacta, foco devuelto y contenido sensible borrado; formulario inválido con relectura del listado fallida; POST real una sola vez con una redirección que termina en 403 y relectura confirmada por un GET público independiente; relecturas obsoletas (éxito y fallo) al cambiar de fila y al cerrar; y POST en vuelo que bloquea cerrar, cambiar de fila y reenviar. No llama funciones internas del panel ni usa un framework de DOM: instrumenta `fetch` con los globales del runtime de navegador del revisor (`taskSpace`) y `node:assert`, restaura `fetch` al terminar y no reprocha el POST automáticamente.

Se ejecuta solo contra un servidor de demo aislado con base desechable recién sembrada, nunca contra la base real:

```js
// En el runtime de navegador, con una tarea ya autenticada como Delegado
// en el listado, antes de importar el módulo:
globalThis.BENEFICIOS_PANEL_TEST = {
  spaceId: 35, pageLabel: 'p1', disposable: true,
  baseUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/',
  recordUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/1/',
  otherRecordUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/4/',
};
// Reemplazar C:/ruta/SGR por la ruta absoluta del repositorio.
await import('file:///C:/ruta/SGR/scripts/test_beneficios_panel.mjs');
```

Las tres URL deben compartir el origen y apuntar a `localhost`, `127.0.0.1` o `[::1]`, y `disposable` debe ser `true`; el guion se niega a correr sin esas guardas. El fixture debe traer los dos registros «Inscrita», sin asignación y con formulario de asignación, y el principal sin entrega: el guion lo verifica con un GET público antes de escribir y falla con un mensaje claro si la base ya se usó. Solo muta ese fixture desechable (validar y asignar desde el panel), así que cada ejecución exige volver a sembrarlo; si algo falla no se crea otro espacio para «recuperar». No se define un runner nuevo ni se ejecuta en la suite de Django: la sintaxis del módulo se comprueba con `node --check`, que no reemplaza esta prueba funcional.

Lo que la regresión no cubre se revisa a mano: con JavaScript desactivado, el panel no aparece y cada enlace abre la ficha completa; en 390 px el panel se apila bajo el listado sin desbordar el documento; los dos temas se revisan con la captura de la ficha abierta.

El sidebar, el logo y la barra superior conservan su implementación anterior al rediseño de Beneficios. No se carga una hoja de estilos adicional para la navegación ni se cambia la identidad de la cuenta. Se mantienen el período, el tema, las alertas, el perfil, la salida por POST con CSRF y el menú móvil originales. La búsqueda funcional de beneficios permanece en los filtros del listado; el buscador visual de la barra superior no incorpora una funcionalidad nueva.

## Cierre de inscripciones

`beneficios:cierre_listado` es la pantalla del cierre. El Delegado crea la
asignación con la festividad, el cargo como plantilla, el Funcionario individual
y el ítem del cierre; ve las de su delegación con el número de inscripciones
cargadas y cierra la que corresponde. El Funcionario ve solo la suya y es la que
usa para inscribir a los menores: en el alta no elige festividad ni delegación,
salen de la asignación.

El Delegado cierra y el sistema sube la actividad (S3): se crea la `Actividad`
del asignado con el ítem de la asignación, la fecha del cierre y el resumen real
de las inscripciones cargadas, más una `Evidencia` pendiente. Nada se aprueba
automáticamente y la actividad entra a la bandeja de revisión del Delegado como
cualquier otra. El botón de cierre se deshabilita cuando la asignación ya está
cerrada y un POST repetido informa el rechazo sin crear una segunda actividad ni
una segunda evidencia.

El puntaje sigue el flujo normal de actividades, sin un circuito paralelo ni una
segunda fórmula. La actividad del cierre no tiene contacto ni teléfono del menor
y **no se inventan**: esa ausencia solo se exime para la constancia de un cierre
ya registrado, comprobando en la base que la asignación cerrada coincide en
dueño, ítem y delegación. Aprobar la evidencia no asigna puntos. El aporte es la
decisión explícita del Delegado en la revisión («Puntúa» / «No puntúa») y solo
suma una unidad con la **meta personal** del asignado para el ítem y el período:
sin `AsignacionMetaFuncionario` no aporta, y la plantilla del cargo (`MetaItem`)
no la reemplaza. El avance se lee con los selectores existentes de avance
personal, de modo que el cierre aporta como cualquier actividad aprobada y
puntuada, una sola vez por asignación. Una actividad histórica marcada como
beneficio, sin esa asignación cerrada, conserva la exigencia normal de contacto y
teléfono.

El cierre exige un período de evaluación abierto que contenga su fecha, la misma
que después pide la revisión. Sin él se rechaza con el mensaje que ya usa el
registro de actividades —«La fecha debe caer dentro de un período abierto.»—
antes de crear la actividad, la evidencia o la auditoría: la asignación queda
abierta, sin archivos en el almacenamiento, y el Delegado puede reintentar
cuando el período esté abierto. La guarda de la revisión no se relaja: aprobar
una evidencia sigue exigiendo un período abierto para la fecha de la actividad.

La constancia se escribe antes de su fila y el servicio anota el nombre exacto
que creó. Si la base revierte el cierre —también cuando falla la auditoría
después de guardar el cierre— la transacción se deshace y el servicio borra solo
esa constancia; los archivos que ya existían no se tocan y un fallo al borrar no
reemplaza el error original.

La pantalla no muestra datos del menor: solo la festividad, el Funcionario, el
cargo, el número de inscripciones y el estado del cierre con el código de la
actividad. La entrada se ofrece en la cabecera del listado para el Delegado y el
Funcionario, sin agregar pestañas ni cambiar el menú lateral.

## Entidades

| Entidad | Contenido | Notas |
| --- | --- | --- |
| `Festividad` | Nombre, año, fecha del evento, apertura y cierre de inscripción, cupo opcional, activa | Nombre único por año. La fecha del evento puede quedar después del cierre |
| `CupoDelegacion` | Festividad, delegación y límite | Convive con el cupo global; no consume cupo diario |
| `RangoEdad` | Nombre, `valor` (edad mínima) y activo | Catálogo cerrado, sin texto libre |
| `TramoRSH` | Nombre, `valor` (porcentaje) y activo | Catálogo cerrado, sin texto libre |
| `Inscripcion` | Festividad, delegación, persona, rango de edad, género, folio RSH, tramo RSH, agrupación, teléfono, correo, código, actor y fecha de alta, asignación de cierre, Funcionario asignado, quién asignó y cuándo, estado, entrega, actividad derivada y confirmación del punto (historial) | No guarda RUT propio: el RUT vive en `organizacion.Persona` |
| `IntentoDuplicado` | Festividad, delegación del intento, RUT enmascarado, actor y fecha | Constancia del alta rechazada; no crea inscripción ni persona |
| `AsignacionCierre` | Festividad, delegación, cargo (plantilla), Funcionario individual, ítem del cierre, quién y cuándo la creó, cierre (fecha, responsable y actividad) | Una por Funcionario y festividad. Al cerrar deja una sola actividad con evidencia pendiente |

Reutiliza, sin duplicarlas: `organizacion.Delegacion` (solo delegaciones activas, RN-13), `organizacion.OrganizacionComunitaria` (la agrupación o JJ.VV.), `organizacion.Persona` (el menor, con RUT normalizado y único, RN-24), `actividades.Actividad` (la actividad derivada del punto confirmado) y `organizacion.RegistroAuditoria` (los cambios de estado).

## Reglas principales

- **Duplicado (RN-01, RN-15).** Un RUT no se inscribe dos veces en la misma festividad, aunque lo intente otra delegación: la unicidad `(festividad, persona)` está en la base y responde «RUT ya ingresado» sin revelar dónde está el registro. El intento rechazado deja un `IntentoDuplicado` con el RUT enmascarado. El mismo RUT sí puede inscribirse en otra festividad.
- **Ventana (RN-08).** La ventana y la festividad activa condicionan solo la creación. Asignar, validar y entregar ocurren cerca o después del evento y no se bloquean por el cierre.
- **Cupo (RN-11).** Puede fijarse por festividad, por delegación o en ambos niveles; se bloquea el que se agote primero y se informa cuál. El conteo y el bloqueo ocurren en la misma transacción del alta.
- **Catálogos (RN-03, RN-04, RN-05).** Rango de edad, tramo RSH y teléfono se validan contra el catálogo y sus reglas. Al editar solo se revalida lo que la edición cambia (T3c), porque un catálogo puede retirarse después del evento sin invalidar el registro histórico.
- **Estados y entrega (RN-12, RN-23).** `inscrita` → `validada` → `entregada`; `anulada` se alcanza desde `inscrita` o `validada`. `entregada` y `anulada` son finales. La entrega es una marca con fecha y responsable, sin archivos, y todo cambio de estado queda auditado con usuario y fecha/hora. No queda rastro de datos del menor en la auditoría.
- **Cierre por asignación (RN-14, RN-20, RN-22).** El Delegado crea una asignación de cierre por festividad con el cargo como plantilla, un Funcionario individual y el ítem del cierre; el asignado registra a los menores solo bajo esa asignación abierta. Al cerrarla, el sistema crea **una** `Actividad` con `origen='beneficio'` a nombre del asignado y una evidencia **pendiente** con el resumen real de las inscripciones cargadas, sin contacto, sin teléfono del menor y sin datos personales. El límite `(festividad, funcionario)` y el vínculo único `actividad` impiden un segundo cierre o una segunda actividad, también ante un POST repetido. La actividad no consume cupo diario ni entra al Tubo, y el puntaje se decide en la revisión normal: con la meta personal del asignado y la decisión explícita del Delegado aporta **una** unidad; sin meta propia no aporta. La falta de contacto y teléfono solo se exime para esa constancia, y nunca para una actividad que solo se declare de beneficio.
- **Historial del punto por inscripción.** La confirmación por inscripción se retiró. Los campos `actividad_derivada`, `punto_confirmado_por` y `punto_confirmado_en` se conservan con los registros que ya los tenían: lo confirmado se sigue leyendo en el detalle, en la auditoría «Puntaje confirmado» y en el aporte a la meta, sin cambios; ninguna inscripción nueva los escribe.
- **Reportes (REQ-12).** Inscritos, validados, entregados, pendientes y anuladas de una festividad, por delegación, agrupación, rango de edad y género, más los intentos de duplicado rechazados. Las cifras se calculan con una consulta agregada por desglose y coinciden con el listado; no exponen RUT, folio RSH, teléfono ni nombre del menor.

## Permisos por rol

| Rol | Alcance | Operaciones |
| --- | --- | --- |
| Funcionario | Solo las inscripciones que le asignaron o que registró bajo su asignación de cierre | No crea inscripciones en general (rechazo también por URL directa), salvo bajo su asignación de cierre abierta. Valida y registra la entrega de las suyas; consulta solo las propias |
| Delegado | Su delegación | Crea, asigna a un Funcionario de su delegación, valida, entrega, anula, crea asignaciones de cierre y las cierra. Ve su reporte y no el de otra delegación |
| Coordinador | Todo el proceso | Crea y consulta; ve el reporte global y puede acotarlo a una delegación |
| Administrador | Todo el proceso | Lo mismo que Coordinación; ve además los intentos de duplicado rechazados, desglosados por delegación |

El RUT completo solo lo ven Administración, el Delegado de la delegación del registro y quien lo inscribió; los demás ven el RUT enmascarado. El listado muestra siempre el RUT enmascarado y no expone el folio RSH. El reporte no expone datos personales a ningún rol.

## Retención de datos

El folio RSH, el teléfono y el correo se conservan **doce meses** después del cierre de inscripción de la festividad. Cumplido el plazo se eliminan y quedan los agregados.

| Aspecto | Comportamiento |
| --- | --- |
| Plazo | `BENEFICIOS_RETENCION_MESES` en `config/settings.py`, configurable por esa variable de entorno. Por defecto `12`. Se lee en un solo lugar: `beneficios.retencion.plazo_meses` |
| Criterio de vencimiento | `cierre_inscripcion + plazo` en meses calendario, calculado con la fecha local (`timezone.localdate`), no con la del evento. Cumplida esa fecha los datos se eliminan; el día anterior todavía están disponibles |
| Qué se elimina | Folio RSH, teléfono y correo de la inscripción: quedan vacíos |
| Qué se conserva | Festividad, delegación, estado, rango de edad, tramo RSH, género, agrupación, código, actor y fecha del alta, asignación, entrega, actividad derivada y confirmación del punto. Por eso los agregados del reporte se siguen calculando igual |
| Vínculo del menor | La inscripción deja de apuntar a la persona original y apunta a una persona anonimizada, **marcada como preservada y sin RUT**. Es propia de cada registro, porque la unicidad `(festividad, persona)` impediría compartir una sola entre varias inscripciones de la misma festividad |
| Maestro de personas | No se modifica. El RUT vive en `organizacion.Persona`, compartido con las organizaciones: la persona original conserva nombre, RUT y contactos. La limpieza no lo borra (L50) |
| Idempotencia | Un registro ya vinculado a una persona preservada sin RUT no se vuelve a limpiar ni se cuenta otra vez: esa marca es la constancia de la limpieza |

**No hay excepción por reclamo** (decisión del equipo, L46). Todo registro vencido se limpia, aunque exista un reclamo abierto. Consecuencia asumida: un reclamo posterior al plazo queda sin respaldo en el sistema; la atención debe resolverse con la constancia que la persona usuaria conserve. Si el municipio necesita cubrir reclamos formales de largo plazo, se cambia el plazo en configuración —no en código— y se documenta la decisión.

La limpieza **no** crea, edita ni borra datos de `organizacion`: solo agrega la persona anonimizada y deja de referenciar a la original. No hay botón en pantalla; es una tarea de operación.

## Comandos disponibles

```bash
python manage.py purgar_beneficios            # limpia y cuenta los registros vencidos
python manage.py purgar_beneficios --dry-run  # solo cuenta, sin modificar nada
```

| Comando | Qué hace | Salida |
| --- | --- | --- |
| `purgar_beneficios` | Limpia los registros cuyo plazo venció. Todo ocurre en una sola transacción | `Registros vencidos limpiados: N.` |
| `purgar_beneficios --dry-run` | Informa cuántos registros se limpiarían, sin escribir | `Registros que se limpiarían: N. No se modificó ningún registro.` |

El conteo es el de los registros que efectivamente se limpian en esa ejecución, así que una segunda ejecución informa `0`. Con `BENEFICIOS_RETENCION_MESES` inválido (cero, negativo o no numérico) el comando se detiene con `CommandError` antes de escribir, porque un plazo en cero borraría los datos apenas se cierra la festividad. Es adecuado programarlo (cron o tarea diaria) sin `--dry-run`; conviene ejecutar `--dry-run` antes de un cambio de plazo.

## Límites conocidos

- **El maestro conserva el RUT.** Por diseño (L50) la limpieza no borra la persona original. Si el municipio exige eliminar también el RUT del maestro, hay que decidirlo con `organizacion`, porque ese registro se comparte con las organizaciones comunitarias.
- **Un registro anonimizado no se vuelve a guardar desde el formulario de edición**: folio, teléfono y correo vacíos ya no cumplen las exigencias del alta (REQ-04). Pasado el plazo el registro se consulta en agregados y en el detalle, no se edita. Es intencional.
- **Cada limpieza agrega una persona anonimizada al maestro** (una por registro), sin nombre real, sin RUT y sin contactos.
- **No hay marca de fecha de la limpieza.** La constancia es la persona preservada sin RUT. Si se necesita historial de cuándo se limpió cada registro, hay que agregar un campo y su migración.
- **Dos ejecuciones simultáneas** pueden crear dos personas anonimizadas para el mismo registro: la última escritura gana y queda una fila anonimizada sin uso. Ejecutar el comando desde una sola tarea programada.
- **`IntentoDuplicado` conserva el RUT enmascarado indefinidamente.** RN-16 no lo alcanza; si el municipio lo pide, es un cambio aparte.
- **Escrituras masivas** (`bulk_create`, `QuerySet.update` fuera de este módulo, `loaddata`) no pasan por `clean()` ni por el control de cupo.
- **El punto del beneficio se decide en la revisión, no al cerrar.** Cerrar deja la actividad con evidencia pendiente y sin puntaje; aprobar la evidencia tampoco puntúa. El aporte requiere la decisión explícita del Delegado y la meta personal del asignado para el ítem y el período. La exención de contacto y teléfono alcanza solo a la constancia del cierre ya registrado: no hay una excepción general para los beneficios ni se recalculan puntos históricos. La plantilla del cargo no habilita el aporte por sí sola.
- **La constancia del cierre es una imagen generada, no una foto.** `Evidencia.archivo` es obligatorio y el respaldo real del cierre es el resumen agregado de la evidencia y la revisión del Delegado; el archivo no acredita la entrega de ningún regalo.
- **Cierre y alta compiten por los mismos datos.** El cierre bloquea la festividad y después la asignación, en el mismo orden que el alta de la inscripción; con MySQL la contienda se resuelve con `SELECT … FOR UPDATE` y con SQLite se informa como conflicto sin reintentar. La prueba de dos procesos reales no corre en esta suite (base de pruebas en memoria y un solo proceso): aquí se comprueba el contrato serializado, no una carrera real.
- **La revisión de la evidencia del cierre exige un período abierto**, como cualquier actividad del flujo normal, y el cierre lo exige antes de escribir: sin un período abierto que contenga la fecha del cierre, el POST se rechaza con el mensaje del registro de actividades y no queda actividad, evidencia, auditoría ni archivo. Si el período se cierra después del cierre, aprobar la evidencia ya no es posible hasta que exista uno que contenga esa fecha: es la misma regla de siempre, no una excepción del beneficio.
- **Atomicidad entre base y almacenamiento.** La constancia se escribe antes de su fila; si la transacción del cierre revierte (por ejemplo, al fallar la auditoría después de guardar el cierre), el servicio borra **solo** el archivo que ese intento creó, después de deshacer la base, sin tocar los archivos previos y sin reemplazar el error original. Límite conocido: la compensación cubre los fallos de la propia transacción del cierre; si el servicio se invoca dentro de una transacción externa que revierte más tarde, el archivo ya escrito no puede reclamarse desde aquí, y un fallo del almacenamiento al borrar deja el archivo huérfano sin ocultar el error que provocó la reversión.
- **Delegación desactivada.** El servicio y el modelo permiten entregar y confirmar, pero la pantalla responde 403 antes de llegar al modelo, porque `organizacion.actor_vigente` exige delegación activa (L32).
- **Datos del menor en pantallas.** El detalle muestra el RUT según la visibilidad escalonada y el folio RSH a quien tiene alcance; las capturas de evidencia del proyecto no deben incluir esos datos.
