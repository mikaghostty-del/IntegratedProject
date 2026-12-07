# Guía visual del SGR

## Anti-slop · próximas mejoras

**Objetivo:** datos legibles y acciones obvias. Recomendaciones pendientes de aplicación, no aprobación de la preliminar.

De las capturas: tomar la cuadrícula territorial y agrupación por cargo; no copiar su bajo contraste ni convertir porcentajes de ejemplo en métricas individuales.

| Área | Criterio práctico |
|---|---|
| Texto | Quitar instrucciones obvias y párrafos repetidos. Mantener período, alcance y «Cumplimiento del cargo»; explicación extensa en «Cómo se calcula», desplegable accesible. Nunca ocultar errores importantes. |
| Jerarquía | Un `h1`, resumen, filtros y contenido. Fuentes existentes: serif para títulos, sans para datos. Resaltar lo importante, no todo en negrita. |
| Composición | Resumen horizontal compacto, no un medidor aislado en un panel enorme. Tarjetas comparables: nombre, estado, responsable si existe y cifras alineadas. Sin anidar tarjetas ni rellenar alturas. |
| Funcionarios | Agrupar por cargo si facilita comparar. Nombre y conteos legibles; el porcentaje compartido no es rendimiento individual. Usar tabla cuando resulte más útil para ordenar. |
| Filtros y botones | Una barra: período, campo, dirección y «Aplicar». «Limpiar» solo al filtrar. Máximo una acción primaria por zona; secundarias discretas, etiquetas concretas, área mínima de 44 px y foco visible. |
| Color | Tokens existentes en ambos temas; sin arcoíris ni gradientes decorativos repetidos. Estados con texto, no solo color. Contraste mínimo: 4.5:1 en texto normal; 3:1 en grande. |
| Bordes y sombras | Separar con espacio y `--line`. Sombra suave solo en interacciones reales o superposiciones; no brillos, glassmorphism ni elevación en todos los bloques. |
| Movimiento | Propuesta: 120–180 ms en color, opacidad o sombra. Sin rebotes, saltos ni contadores animados. Respetar `prefers-reduced-motion`; no retrasar tareas. |
| Móvil | Apilar filtros. Sin scroll horizontal de página; tablas con desplazamiento propio y foco visible. Nombres legibles, sin partir palabras en cada sílaba. |

**Prioridad:** contraste/texto → composición → controles → microinteracciones. Verificar ambos temas, teclado y 390 px. No cambiar métricas ni permisos para mejorar la apariencia.

Fuentes: [contraste WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) y [movimiento prescindible, WCAG 2.3.3](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html). Los tiempos son propuestas del proyecto, no requisitos WCAG. Esta guía no certifica accesibilidad.

## Decisión y alcance

El modo **claro** usa **crema, marfil y granate**; el modo **oscuro** aprobado usa **carbón cálido y granate**. No hay una variante azul y blanca para agenda. Las dos paletas se implementan con tokens explícitos, no mediante inversión automática.

Este documento define el sistema implementado en los estilos compartidos. T3 implementa mensajes persistentes en el flujo y confirmaciones con mejora progresiva a diálogo modal nativo. El usuario validó visualmente el resultado; esta aprobación manual no equivale a una auditoría automatizada de accesibilidad. No se cambian rutas, permisos ni lógica de negocio. La guía local anterior se tomó como referencia, conservando sus convenciones útiles y eliminando la excepción de identidad azul.

### Cómo usar esta guía

1. Usar la paleta objetivo y las reglas de componentes de este archivo.
2. Consultar [el inventario actual](design/system.md) para distinguir lo existente de lo propuesto. Ese inventario no es el diseño aprobado.
3. Comparar ambos temas en [el tablero local](design/system.html); completar las pruebas visuales pendientes al final de esta guía.

## Identidad y temas

- Una sola identidad granate en todos los módulos y roles.
- El cambio de tema solo cambia tokens visuales; no la navegación, contenido, acciones o jerarquía.
- `tema.css` es el propietario de los tokens; el claro recupera crema y marfil sin sobreescritura blanca.
- Azul costero se reserva para información secundaria; nunca sustituye al granate como marca o acción principal.
- No renombrar ni intercambiar todavía los valores públicos `claro` y `oscuro`, ni la preferencia `sgr-tema` almacenada en el navegador.

### Caché de los recursos del tema

`templates/base.html` y `templates/landing.html` cargan `agenda/base.css`, `agenda/tema.css` y `agenda/tema.js` con la misma versión explícita: `?v=theme-toggle-1`, después de resolver cada ruta con `{% static %}`. Esto evita reutilizar los recursos antiguos sin versión junto al botón único nuevo y conserva un `STATIC_URL` personalizado.

Cuando cambie el contrato entre el marcado del selector y su JavaScript/CSS, actualizar juntos los seis valores de versión en ambas plantillas. La versión identifica recursos, no el tema elegido: no cambia `sgr-tema`, no borra datos del navegador ni desactiva la caché.

## Colores: claro objetivo

Valores implementados en `agenda/static/agenda/tema.css`.

| Token | Valor | Uso |
|---|---|---|
| `--bg` | `#F6F2EA` | Fondo general crema |
| `--surface` | `#FFFDF9` | Tarjetas, paneles y controles marfil |
| `--ink` | `#1F2A33` | Texto principal |
| `--muted` | `#4A5560` | Texto secundario y ayudas |
| `--line` | `#E2DACB` | Separadores decorativos y bordes de tarjetas |
| `--accent` | `#7A1B1E` | Acción principal, enlaces y selección |
| `--accent-fg` | `#FFFFFF` | Texto sobre granate |
| `--nav` | `#7A1B1E` | Navegación y encabezados de marca |
| `--nav-2` | `#591314` | Variante profunda de marca |
| `--soft` | `#F6E9E7` | Selección suave y fondos de marca |
| `--faro-b` | `#0E5C68` | Información secundaria y apoyo costero |
| `--ok` / `--ok-bg` | `#166534` / `#DCFCE7` | Éxito, aprobación o cumplimiento |
| `--warn` / `--warn-bg` | `#92400E` / `#FEF3C7` | Advertencia o atención |
| `--bad` / `--bad-bg` | `#991B1B` / `#FEE2E2` | Error, rechazo o peligro |

### Reglas de color

- Consumir tokens, no colores hexadecimales sueltos por template.
- Cada color semántico lleva texto o icono con nombre accesible: no depender solo del color.
- Los estados hover, foco, activo y deshabilitado se distinguen sin alterar el significado de la acción.
- Las variantes de tema no deben convertir botones de aprobar o eliminar en botones granates genéricos.
- `--line` es decorativo. Los controles usan `--control-border` y el foco usa `--focus`, comprobados a 3:1 sobre superficie.
- No usar blanco puro como fondo general del claro; se reserva para texto sobre marca cuando corresponda.

## Oscuro aprobado y tokens de interacción

| Token | Claro | Oscuro |
|---|---|---|
| `--bg` | `#F6F2EA` | `#1A1413` |
| `--surface` | `#FFFDF9` | `#251D1C` |
| `--ink` | `#1F2A33` | `#F3ECE4` |
| `--muted` | `#4A5560` | `#B5A9A0` |
| `--line` | `#E2DACB` | `#493B38` |
| `--accent` (enlaces) | `#7A1B1E` | `#F2A3A8` |
| `--action` (relleno) | `#7A1B1E` | `#9B2226` |
| `--accent-fg` | `#FFFFFF` | `#FFFFFF` |
| `--focus` | `#7A1B1E` | `#F2A3A8` |
| `--control-border` / `--trazo` | `#897A69` | `#A18E85` |
| `--soft` / `--faro-l` | `#F6E9E7` | `#3A2223` |
| `--faro-b` | `#0E5C68` | `#5DB4C0` |
| `--ok` / `--ok-bg` | `#166534` / `#DCFCE7` | `#5FCB8A` / `#16301F` |
| `--warn` / `--warn-bg` | `#92400E` / `#FEF3C7` | `#E5B35A` / `#33290F` |
| `--bad` / `--bad-bg` | `#991B1B` / `#FEE2E2` | `#F0827A` / `#3A1B19` |

Ambos temas mantienen `--nav:#7A1B1E`, `--nav-2:#591314`, `--ok-action:#166534` y `--bad-action:#991B1B`, con etiquetas blancas. `--faro-a` sigue accent y `--faro-c` sigue ink. Los alias landing apuntan a los tokens, no a otra marca.

La prueba `agenda.test_visual_system` calcula luminancia sRGB y contraste WCAG: ink/bg, muted/surface, accent/surface y etiquetas/action deben alcanzar 4.5:1; focus/surface y control-border/surface, 3:1. Los pares semánticos también alcanzan 4.5:1. No equivale a certificación de todos los estados renderizados. El overlay modal conserva `rgba(0,0,0,.45)`; las sombras no definen límites esenciales.

## Tipografía

Se conserva la familia tipográfica existente; no se incorporan nuevas dependencias.

| Uso | Familia y fallback | Tamaño | Peso / interlineado |
|---|---|---|---|
| Título de página, único `h1` | Fraunces, Georgia, serif | 28 px móvil; 32 px escritorio | 600 / 1.15 |
| Título de sección, `h2` | Fraunces, Georgia, serif | 23 px | 600 / 1.15 |
| Subsección, `h3` | Fraunces, Georgia, serif | 17 px | 600 / 1.2 |
| Cuerpo | Inter, system-ui, sans-serif | 15 px | 400 / 1.5 |
| Controles y tablas | Inter, system-ui, sans-serif | 14 px | 400–600 / 1.5 |
| Ayudas y etiquetas | Inter, system-ui, sans-serif | 13 px | 400–600 / 1.5 |
| Códigos y cifras alineadas | JetBrains Mono, ui-monospace, monospace | 13–14 px | 400–500 / 1.5 |

No usar Fraunces en párrafos largos. Las cifras comparables usan números tabulares. Reservar mayúsculas y espaciado de letras para etiquetas cortas; nunca para instrucciones extensas. Las fuentes remotas actuales deben tener fallbacks funcionales: una falla de red no debe impedir leer o usar la aplicación.

## Geometría y composición

Valores objetivo para unificar las variaciones existentes:

| Propiedad | Regla |
|---|---|
| Espaciado | Escala 4, 8, 12, 16, 24, 32 y 48 px |
| Contenedor general | Máximo 1140 px; agenda de datos puede usar 1280 px |
| Margen lateral | Mínimo 16 px en móvil |
| Separación de secciones | 24 px; entre elementos relacionados 8–12 px |
| Tarjeta | Padding 16 px móvil / 24 px escritorio; radio 8 px |
| Controles y botones | Radio 6 px; alto mínimo 44 px, admitiendo varias líneas |
| Modal | Radio 12 px; ancho máximo 520 px; contenido desplazable |
| Etiquetas de estado | Radio de píldora; texto visible sin recortes |
| Sombras | Discretas en tarjetas; mayor elevación solo para overlays |

No fijar alturas de bloques de contenido. Las cuadrículas deben poder reducirse al ancho disponible: usar mínimos limitados por `100%`, no columnas rígidas que desborden.

### Anatomía de pantalla

1. Navegación consistente por rol, con ubicación actual visible.
2. Encabezado con contexto, `h1`, descripción breve y acción principal.
3. Filtros cuando correspondan, separados de las acciones del contenido.
4. Resumen, tabla, tarjetas o formulario según la tarea.
5. Paginación y acciones de cierre o retorno.
6. Pie institucional discreto.

No exigir un banner granate grande en cada pantalla. Usarlo cuando aporte contexto; para pantallas operativas simples alcanza un encabezado limpio.

## Catálogo de componentes

| Componente | Reglas de apariencia y comportamiento |
|---|---|
| Navegación | Marca granate, enlaces legibles, estado actual con indicador y `aria-current`; usuario, rol y salida agrupados. En móvil, sin superposición ni pérdida de enlaces. |
| Encabezado | Un solo `h1`; acción principal evidente; acciones secundarias con menor peso. |
| Botón primario `.btn` | Granate con texto blanco; etiqueta que describa la acción. No usar enlaces vacíos o `href="#"` para acciones pendientes. |
| Botón secundario `.btn.sec` | Superficie transparente, texto y borde granate; misma geometría que el primario. |
| Botón sobre marca `.btn.lt` | Fondo crema y texto granate profundo. |
| Aprobar `.btn.ok` / peligro `.btn.bad` | Verde / rojo semántico, sin sobreescritura global del tema. Confirmación explícita cuando la operación sea destructiva. |
| Botón compacto `.btn.sm` | Menor padding visual, conservando área interactiva mínima de 44 px. |
| Tarjeta `.card` | Superficie marfil, borde decorativo, contenido relacionado; no hacerla interactiva sin destino real. |
| KPI `.kpi` | Cifra destacada, etiqueta, período o unidad si aplica. No depender de verde/rojo para interpretar su valor. |
| Filtros | Labels visibles, selección persistente, Filtrar y Limpiar junto al grupo; botón alineado al control, no al label. |
| Formulario | Label asociado, ayuda, requerido indicado y errores junto al campo; conservar valores tras validación. Grupos largos con `fieldset` y `legend`. |
| Controles | Estados normal, hover, foco, error y deshabilitado; placeholder no reemplaza al label; checkbox y radio no heredan ancho completo. |
| Tabla | Cabeceras semánticas, texto a la izquierda, cifras a la derecha, acciones agrupadas; wrapper de scroll propio en móvil. |
| Paginación | Página actual visible con `aria-current`; anterior/siguiente con estados accesibles; conservar filtros. |
| Estados `.st` / `.sem` | Texto breve y fondo semántico; mismo significado en todos los módulos y temas. |
| Progreso `.bar` / `.cum` / `.meter` | Porcentaje o valor legible con unidad; alternativa textual y nombre accesible. |
| Alertas | Error y advertencia persistentes hasta cierre; éxito puede ser temporal solo si no contiene información indispensable. Sin robo de foco. |
| Modal / confirmación | Título, descripción, acción explícita y cancelar; foco inicial y retorno al disparador; teclado y cierre accesibles. |
| Pestañas / filtros tipo píldora | Selección inequívoca; semántica de enlace para navegación y de pestañas solo si controlan paneles. |
| Avatar / persona | Iniciales legibles, nombre y rol visibles; no incluir datos privados innecesarios. |
| Archivos / evidencia | Tipos y límites visibles, estado seleccionado, errores y acción de quitar; carga usable sin arrastrar. |
| Árbol de delegación | Nombres y cargos legibles, zoom y navegación accesibles; no dejar información disponible solo mediante arrastre. |
| Selector de tema | Un único botón alterna entre claro y oscuro. Muestra solo el icono del tema activo: sol en claro, luna en oscuro; SVG locales de 20 px en un área mínima de 44 × 44 px. Nombre accesible estable “Modo oscuro”, `aria-pressed` verdadero solo en oscuro y `title` actualizado con el tema actual y la acción siguiente. SVG decorativos con `aria-hidden="true"` y `focusable="false"`; CSS sincroniza el icono con `data-theme` sin destellos. Un include para portada y navegación; conservar `claro` / `oscuro` y `sgr-tema`, y el cambio local aunque se bloquee el almacenamiento. |

## Mensajes, alertas y modales

### Qué componente usar

| Necesidad | Componente | Comportamiento |
|---|---|---|
| Resultado de una operación completada | Mensaje de éxito / toast | No bloquea ni toma el foco. |
| Información que afecta a una sección | Aviso contextual / banner | Dentro del flujo, próximo al contenido afectado. |
| Dato inválido | Error junto al campo y resumen si hay varios | Conserva los valores y explica cómo corregir. |
| Error general o advertencia importante | Alerta persistente | Visible hasta cierre explícito o resolución; nunca depende de un toast temporal. |
| Decisión necesaria antes de actuar | Modal de confirmación | Interrumpe únicamente para una decisión concreta. |
| Formulario breve relacionado con la pantalla | Modal de tarea | Conserva contexto; tareas extensas van a una página propia. |

No mostrar la misma notificación simultáneamente como toast, banner y modal. Un éxito rutinario no requiere un modal ni pulsar “OK”. Un aviso nunca sustituye la validación del servidor o los permisos.

### Lenguaje de los mensajes

Estructura: **qué ocurrió + qué implica + qué puede hacer la persona**, omitiendo lo que no aporte. Usar español claro, sin culpar al usuario, jerga técnica ni códigos internos como única explicación.

| Tipo | Ejemplo de título | Ejemplo de contenido / acción |
|---|---|---|
| Éxito | Actividad guardada | Los cambios quedaron registrados. / Ver actividad |
| Información | Sin resultados | No hay actividades que coincidan con estos filtros. / Limpiar filtros |
| Advertencia | Hay cambios sin guardar | Si salís de esta pantalla, perderás los cambios. / Seguir editando o Salir sin guardar |
| Error de validación | Revisá los campos indicados | Ingresá una fecha válida para continuar. |
| Error de operación | No se pudo guardar la actividad | Tus datos siguen en el formulario. Intentá guardar nuevamente. |
| Confirmación | ¿Desactivar este ítem? | Identificar el ítem y explicar el efecto real de desactivarlo. / Cancelar o Desactivar ítem |

Los ejemplos son patrones de redacción: no afirmar que se guardaron datos, se conservaron valores o se puede reintentar si el comportamiento real no lo garantiza. No exponer trazas, contraseñas ni datos privados en mensajes.

### Apariencia compartida

- Superficie `--surface`, texto `--ink`, descripción `--muted`; radio 8 px y padding 16 px.
- Icono y acento semántico: éxito `--ok`, advertencia `--warn`, error `--bad`, información `--faro-b`. Los fondos suaves correspondientes acompañan, sin reemplazar etiquetas.
- Título en Inter, 15 px y peso 600; descripción de 14 px con interlineado 1.5. No usar títulos ornamentales para mensajes operativos.
- Cierre con nombre accesible “Cerrar aviso”, área de al menos 44 × 44 px y foco visible; no depender de una cruz sin etiqueta.
- Textos largos pueden envolver. Nunca truncar el motivo del error o una consecuencia importante.
- El oscuro mantiene significado y jerarquía mediante los pares semánticos definidos; el comportamiento accesible queda para T3.

### Toasts y mensajes del sistema

- En escritorio, ubicación inferior derecha, separados 16 px de los bordes; ancho máximo 380 px y nunca mayor que el viewport menos 32 px.
- En móvil, mantener margen de 16 px y no tapar acciones principales, teclado o navegación. Si no hay espacio, preferir un mensaje dentro del flujo.
- Éxitos no esenciales pueden cerrarse a los 8 segundos, pausando el tiempo con hover o foco dentro del aviso. Si no se puede garantizar esa pausa, usar cierre manual.
- Errores, advertencias, mensajes con acciones y contenido indispensable no se cierran automáticamente.
- La implementación compartida usa el flujo para todos los mensajes, sin límite ni descarte: evita tapar acciones y conserva información importante incluso con más de tres avisos. Todos usan cierre manual; sin JavaScript permanecen visibles.
- Cerrar un aviso solo lo oculta: no revierte la operación ni implica que un error quedó resuelto.
- Mensajes de Django: `success` → éxito, `info` → información, `warning` → advertencia, `error` → error; los restantes usan presentación informativa, no un éxito falso.

### Errores en formularios y avisos contextuales

- Asociar el error al control mediante `aria-describedby` y marcar el campo con `aria-invalid="true"` cuando corresponda.
- En un envío rechazado con varios errores, mostrar un resumen con enlaces a los campos; mover el foco al resumen tras ese envío, no durante la escritura.
- Mantener el error junto al campo hasta corregirlo; un cierre global no debe ocultar la causa de validación.
- Ubicar avisos de sección antes del contenido afectado, sin posición flotante. Si la condición persiste, debe poder encontrarse aunque se cierre una notificación complementaria.

### Modales y confirmaciones

- Superficie `--surface`, borde `--line`, radio 12 px, ancho máximo 520 px y margen exterior mínimo 16 px; altura máxima limitada al viewport y contenido desplazable.
- Encabezado con título, cuerpo con contexto y pie de acciones separado; padding 16 px móvil y 24 px escritorio.
- El fondo atenuado usa un token de overlay: referencia existente `rgba(0,0,0,.45)`. Validar contraste de capas al definir el oscuro.
- Usar diálogo modal nativo cuando corresponda, con nombre mediante `aria-labelledby` y descripción breve mediante `aria-describedby`. Una alerta flotante no es un diálogo modal.
- Al abrir, colocar el foco dentro y mantenerlo en el diálogo; al cerrar, devolverlo al disparador o a un destino lógico si ya no existe.
- En confirmaciones destructivas, foco inicial en Cancelar; nunca confirmar por foco predeterminado en la acción peligrosa.
- Escape equivale a Cancelar, no a confirmar. No cerrar al pulsar el fondo en confirmaciones importantes o formularios con datos sin guardar.
- Si hay cambios sin guardar, cancelar o cerrar requiere resolver su descarte explícitamente; no perder datos silenciosamente.
- Pie con Cancelar y una acción concreta: “Desactivar ítem”, no “Sí” o “Aceptar”. Color rojo solo si la consecuencia realmente es destructiva.
- Durante un envío, indicar progreso y evitar duplicados. Ante error, mantener abierto, conservar los datos y permitir recuperación segura.
- No apilar modales ni abrir un modal para anunciar el resultado de otro. Mostrar el resultado en el contexto original cuando corresponda.

### Accesibilidad y verificación de feedback

- Éxitos e información rutinaria se anuncian con `role="status"` o una región `aria-live="polite"`; no usar ambos mecanismos de forma redundante.
- Reservar `role="alert"` para errores urgentes; no anunciar cada pulsación ni todas las notificaciones como interrupciones.
- Insertar el anuncio una sola vez, sin duplicarlo en varias regiones vivas; los mensajes no modales no roban el foco.
- Comprobar teclado, Escape, recorrido y retorno del foco, lector de pantalla, texto largo, varios mensajes y viewport móvil.
- Respetar movimiento reducido; ninguna transición debe ser necesaria para percibir o cerrar un aviso.

### Estados transversales

- **Vacío:** explicar qué falta y ofrecer acción válida cuando el rol tenga permiso.
- **Sin resultados:** distinguirlo de una lista vacía y permitir limpiar filtros.
- **Carga:** indicar qué está ocurriendo; evitar acciones duplicadas sin bloquear una recuperación tras error.
- **Error:** mensaje útil, conservar contexto y permitir corregir o reintentar cuando corresponda.
- **Deshabilitado:** distinguirlo del activo y explicar la causa cuando no sea evidente.

## Responsive y accesibilidad

- Verificar 320, 390, 768 y 1280 px de ancho y zoom de texto al 200%.
- No permitir desplazamiento horizontal de toda la página; las tablas y árboles pueden tener scroll contenido.
- Al faltar espacio, apilar columnas y permitir acciones multilínea. No esconder información indispensable sin alternativa accesible.
- Objetivo WCAG AA: texto normal 4.5:1; texto grande 3:1; foco y límites necesarios de controles 3:1.
- Foco visible de al menos 2 px, separado del control; no comunicar selección solo mediante color.
- Operación completa con teclado; orden de encabezados, labels, mensajes asociados y nombres accesibles.
- Respetar `prefers-reduced-motion`; animación decorativa nunca necesaria para comprender o completar una tarea.

## Organización prevista para la implementación

T2 extrae estructura y componentes a `base.css`; `tema.css` conserva solo tokens. Landing, cuenta y metas cargan CSS específico después del común. Los estilos dinámicos de progreso permanecen en el HTML.

- `templates/base.html`: estructura global y carga de estilos comunes, sin grandes bloques CSS.
- `templates/includes/`: componentes compartidos; conservar navegación y visibilidad según rol.
- `templates/<modulo>/`: composición específica de cada pantalla.
- CSS común: tokens, base, componentes y temas con responsabilidades separadas.
- `agenda/static/agenda/agenda.css`: solo componentes y composición específicos de agenda; eliminar duplicación al intervenirlo.
- Un único propietario de cada componente; evitar reglas genéricas de tema que sobreescriban variantes semánticas.
- Antes de retirar templates aparentemente duplicados, rastrear vistas, rutas y pruebas que los consumen.

## Criterios para empezar y cerrar la implementación

### Antes de implementar

- [x] Claro definido como crema, marfil y granate, sin identidad azul alternativa.
- [x] Tipografía, geometría, componentes y reglas UX documentados.
- [x] Paleta y estados del nuevo oscuro definidos con comprobación automática de contraste.
- [x] Validación visual manual del resultado: el usuario confirmó “ya valide visualmente esta correcto”.
- [x] Dirección visual aprobada: crema/granate y carbón cálido/granate.
- [ ] Comparación en navegador con el tablero actualizado.

### Verificación posterior

- [ ] Todas las pantallas usan los mismos tokens y jerarquía en ambos temas.
- [ ] Aprobar y eliminar conservan su semántica visual.
- [ ] Formularios, navegación, filtros y acciones siguen funcionando por rol.
- [ ] Teclado, contraste, zoom y responsive comprobados.
- [x] Suite Django final: 522 pruebas aprobadas con base efímera, sin modificar la base compartida; 14 pruebas focalizadas del tema también aprobadas.
- [x] Revisión independiente de navegación por rol, payloads POST y contratos de estilos; regresión de foco de portada corregida y revalidada.
- [x] Aprobación visual manual del usuario tras el cambio a botón único con icono activo.
- [ ] Auditoría automática completa de interacción nativa y accesibilidad: no realizada; no se presenta como cubierta por la aprobación visual.

La suite inicial falló por una expectativa obsoleta de alerta modal y porque faltaba la carpeta temporal `.venv` del worktree. Ambas causas fueron corregidas antes del resultado de 519 pruebas aprobadas. La matriz automática de temas y tamaños no se considera pasada: el navegador expiró al enviar un clic. Después, el usuario validó visualmente el resultado de forma manual, sin reintento de la herramienta.

## Agenda · El Tubo

La pantalla conserva los temas aprobados y carga `agenda/tubo.css?v=agenda-screen-1` después del CSS de agenda. Los estilos quedan dentro de `.agenda-tubo`: filtros en cuadrícula adaptable, acciones alineadas, tablas con desplazamiento propio y estados con texto y tokens semánticos. La tabla local agrupa descripción, ítem y código; los detalles nativos conservan acción, contacto y teléfono sin JavaScript.

Los parámetros `item`, `estado`, `funcionario`, `periodo` y la paginación de 20 filas mantienen sus contratos. Limpiar filtros aparece solo al filtrar y conserva el período, descartando los filtros y la página. Sin resultados se distingue de una agenda vacía. Funcionario y delegado conservan alcance y enlaces protegidos; coordinador y administrador solo reciben agregados, nunca datos personales ni imágenes.

Comprobación funcional: 26 pruebas focalizadas (`agenda.test_tubo_ui`, `agenda.tests` y `agenda.test_complementos.TuboPaginadoTests`) aprobadas; 263 pruebas de Agenda, Actividades, Indicadores y Organización aprobadas en base efímera; `manage.py check` sin problemas. EC2 no se repitió por decisión del usuario y no se afirma que la suite completa del proyecto haya pasado. La comprobación de navegador no devolvió evidencia y se detuvo; queda pendiente la revisión visual manual de ambos temas, teclado, detalles, zoom y anchos de 320, 390, 768 y 1280 px. Las aserciones renderizadas no prueban ausencia de desbordamiento visual.

## Siguiente paso

La base visual compartida y el botón único tienen validación visual manual previa; la nueva composición de Agenda aún requiere aprobación visual. El botón único conserva el tema en el navegador y actualiza el icono activo; sus pruebas cubren ambas direcciones, clics desde el SVG y almacenamiento bloqueado. Mensajes y confirmaciones conservan POST y CSRF. La revisión independiente de la base compartida y las 522 pruebas Django pasaron. No se publicaron cambios. Una auditoría adicional de lector de pantalla, zoom y matriz completa de tamaños sigue fuera de la evidencia obtenida; no se afirma que esas comprobaciones automáticas hayan pasado.
