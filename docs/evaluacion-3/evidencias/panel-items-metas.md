# Cierre de pruebas de la pantalla Ítems y Metas

**Unidad cerrada localmente: 798 pruebas Python, 10 tests JavaScript, navegador funcional y revisión independiente aprobados dentro del alcance.**
Esta evidencia corresponde al worktree `eval3-next`, rama `feat/eval3-base-actualizada`,
con la pantalla unificada y la corrección de foco. No acredita EC2, MySQL ni datos reales.

## Alcance autorizado

Solicitud de cierre, textual:

> dale cierra esas pruebas

Se verificó la interacción pendiente del panel y sus efectos, no se agregaron funcionalidades nuevas.
La autorización de esta unidad permite completar la prueba que había quedado parcial; no convierte
las 791 pruebas anteriores en evidencia de la interfaz nueva.

## Corrección reproducida y pruebas deterministas

El foco quedaba en un botón desconectado después de guardar un ítem y sustituir la tabla.
La regresión reprodujo ese fallo antes de la corrección: cinco pruebas Node, una fallida.
La corrección busca el nuevo abridor por su `data-open-panel` cuando corresponde devolver el foco.

- **10 pruebas Node aprobadas**, ejecutando handlers registrados del JavaScript real con fixtures
  explícitas de eventos/DOM y respuestas diferidas; no son solo comprobaciones de helpers.
- **7 pruebas HTTP aprobadas**, con instantáneas ORM que incluyen ítems, metas, actividades,
  evidencias, cupos, usuarios, cargos y delegaciones. Se sembraron actividad/evidencia/cupo por
  las vías de dominio sobre almacenamiento efímero.
- Cambios válidos: solo alta de ítem, nombre o estado previsto. Rechazos por duplicado, permisos,
  CSRF y ámbito conservan datos y contadores. Se preservan las respuestas normales sin modo panel.
- Casos sin período y período cerrado; las metas inactivas quedan fijas y no reciben campos editables.
- Coordinador repitió los 10 tests Node y los 7 HTTP: salida 0; HTTP en 0,432 s.

```sh
node --test indicadores/tests/test_items_metas_ui.cjs
node --check indicadores/static/indicadores/items-metas.js
python manage.py test indicadores.tests.test_items_metas_panel --verbosity 1
```

Entorno Python: `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`,
`DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1`, `DJANGO_MAIL_MODE=console`.

**Regresión completa:** `python manage.py check && python manage.py test --verbosity 1`
terminó con **798 pruebas aprobadas en 230,215 s, salida 0** y comprobación del sistema limpia.
Este resultado es posterior a la corrección de foco. No se repitió el comando agrupado de la unidad
anterior que había agotado 30 s: se conserva como antecedente, no como aprobación.

## Navegador real

Ego Lite, espacio de tarea 5, servidor temporal en `127.0.0.1:8874`, SQLite en memoria y datos
ficticios. El hasher rápido se configuró solo en el proceso de fixture, no en código productivo.
El espacio y el servidor se cerraron al terminar. El espacio anterior entregado al usuario no se tocó.

| Caso | Resultado observado |
| --- | --- |
| Abrir y cancelar / Escape | Conserva 73 %/25 y devuelve el foco al botón Agregar; misma URL. |
| Nombre duplicado | Error dentro del panel, conserva nombre y borradores, sin abandonar la tabla. |
| Crear ítem con respuesta de tabla demorada | Mientras la respuesta esperaba, se editaron valores a 74 %/37; sobrevivieron al reemplazo y se conservó el foco del input. |
| Ítem recién creado | Sus campos de peso/objetivo quedaron vacíos, sin crear meta automáticamente. |
| Ausencia de autosave | Un GET independiente todavía mostraba los valores guardados originales 80 %/10, pese a los borradores 74 %/37. |
| Editar nombre | Vuelve el foco al botón reemplazado y conserva borradores y URL. |
| Fallo de carga del panel | Mensaje correcto, panel cerrado y borradores conservados; luego se pudo abrir normalmente. |
| Cancelar desactivación | Cero POST de estado y borrador sin cambios. |
| Desactivar y reactivar | Inactivo muestra su meta guardada 80 %/10 sin inputs; al reactivar reaparece el borrador 74 %/37. |
| POST exitoso y GET de tabla fallido | Informa que el ítem se guardó, conserva los valores y bloquea una nueva operación: un solo POST adicional. |
| Resultado de POST incierto | El servidor guardó el alta, pero se simuló perder la respuesta; un nuevo clic no reenvió. Un GET público confirmó una única fila. |
| Guardar metas explícitamente | Tras una recarga intencional de recuperación, se guardó 80 %/25 y se conservó el histórico inactivo 20 %/5; se reinició el borrador de página. |
| Administrador en otra delegación | Alta en Sur mantuvo `delegacion=2&cargo=1&periodo=1`, mostró solo el ítem de ese grupo, sin meta y con foco en el nuevo botón Agregar. |

Los fallos y demoras se inyectaron envolviendo `window.fetch` únicamente en la página de prueba;
los handlers y formularios de la aplicación fueron los reales. No hay flags ni rutas de prueba
agregados al producto. El caso incierto ejecutó el POST real antes de simular el error de respuesta,
para comprobar que el cliente no duplicara una operación ya guardada.

## Incidencias y límites

- Una captura falló porque la ventana estaba minimizada. No se reintentó ni se incorporaron imágenes inexistentes.
  Los casos DOM sí se ejecutaron. Esto no es una auditoría visual, móvil o de contraste.
- Una llamada de snapshot usó CSS donde Ego exigía una referencia; las aserciones de los casos ya habían
  aprobado. Se corrigió la observación sin reenviar sus formularios.
- Una referencia de botón quedó obsoleta después de mostrar un mensaje. Se inspeccionó el estado y se
  usó el selector estable del botón en la siguiente acción, sin repetir una mutación incierta.
- La revisión nativa no pudo evaluar el candidato por archivos sin seguimiento; no produjo aprobación.
  No se confunde ese resultado con el veredicto independiente descrito debajo.
- Sin migraciones sobre bases reales, cambios de dependencias, commits, publicación o despliegue.

## Revisión independiente de cierre

Una verificación independiente en copia aislada aprobó el cierre del riesgo de concurrencia y foco,
sin bloqueadores reproducidos. Ejecutó **10/10 tests Node** y **7/7 HTTP** (0,530 s), ambos con salida 0,
y confirmó que el estado del worktree permaneció igual antes y después.

Verificó la lectura viva después de las esperas, restauración de foco, caché de filas inactivas,
guardas de envío pendiente/incierto y efectos exactos sobre los datos mediante las pruebas.
La suite de 798 y el navegador son evidencia del coordinador, no ejecuciones del verificador.
La sugerencia adicional de un caso combinado de foco fue asesoría, no un bloqueo; no se agregó
una nueva ronda de pruebas ajena al alcance.

Ver [uso de la pantalla](../../items-metas-unificados.md).
