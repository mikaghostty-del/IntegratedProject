# Ítems y Metas

**Estado: unidad verificada localmente con 798 pruebas Python, 10 pruebas JavaScript y recorridos reales de navegador.**
La revisión independiente aprobó el cierre de la interacción y del riesgo de foco/concurrencia dentro
del alcance descrito. Las 791 pruebas anteriores siguen siendo un antecedente, no la evidencia de esta interfaz.
Ver [evidencia de cierre y límites](evaluacion-3/evidencias/panel-items-metas.md).

La pantalla Ítems y Metas reúne el catálogo y la pauta del cargo. El Administrador elige una delegación activa; el Delegado trabaja siempre en su propia delegación. Ambos eligen cargo y, cuando corresponde, período. Cambiar de contexto carga otra página y no conserva borradores del contexto anterior.

Dentro de **Ítems y Metas**, la sección de asignaciones individuales muestra la meta propia de una persona por vez; el destino independiente **Asignaciones** ya no existe en la navegación (cantidad exigida y ponderación individual), con la pauta del cargo como simple plantilla de partida y siempre por la API pública de `indicadores.asignaciones`. Esta pantalla, sus rutas y su contrato de panel (`X-Metas-Panel`) no cambian: la pauta sigue siendo compartida por cargo y delegación, y sus columnas de cargo no se reemplazan por valores personales.

Agrega un ítem o edita su nombre en el panel sin salir de la pantalla. El cargo y la delegación son de solo lectura; el historial no se mueve. Un ítem nuevo no tiene meta hasta que se ingresen su objetivo y ponderador y se pulse **Guardar metas**. Activar y desactivar requiere confirmación; no borra el historial. Las rutas anteriores del catálogo siguen disponibles.

Los valores de metas sin guardar permanecen en memoria al abrir o cancelar el panel y al actualizar la tabla tras una operación de catálogo. También se conserva el borrador de un ítem desactivado para una eventual reactivación en la misma pantalla. No se guarda automáticamente ni se conserva al cambiar de página. Un ítem inactivo no envía campos editables: su meta histórica y ponderación guardada permanecen fijas y cuentan para el total. Hay un único **Guardar metas** para el grupo; los ponderadores deben sumar 100 % y no se redistribuyen automáticamente.

Sin período seleccionado se puede gestionar el catálogo, sin inventar metas ni avances. Un período cerrado permite consultar sus metas y gestionar ítems, pero no editar ni guardar metas.

Si falla la carga del panel, se puede intentar abrirlo nuevamente. Si no se puede confirmar el resultado de una operación, no se repite automáticamente: verifica el catálogo y recarga antes de volver a operar. Si la operación tuvo éxito pero falló la actualización de tabla, el mensaje lo indica; conserva primero los valores de metas pendientes antes de recargar.

## Comprobación

Con `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`, `DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1` y `DJANGO_MAIL_MODE=console`:

- `python manage.py check`: sin incidencias.
- `python manage.py test indicadores.tests.test_items_metas_panel --verbosity 1`: 7 pruebas correctas con instantáneas de datos y contadores.
- `node --test indicadores/tests/test_items_metas_ui.cjs`: 10 pruebas correctas de helpers y handlers reales.
- `node --check indicadores/static/indicadores/items-metas.js`: correcto.
- `python manage.py test --verbosity 1`: suite completa de 798 pruebas aprobada en 230,215 s.

## Historial y cierre de la validación

La primera entrega fue parcial: una ejecución agrupada agotó 30 segundos y no se repitió; las pruebas
iniciales solo cubrían seis casos HTTP y dos helpers. La primera revisión independiente tampoco acreditó
la interacción completa. El usuario autorizó después cerrar esas pruebas en una unidad nueva.

Se reprodujo un fallo de foco tras sustituir el botón abridor, se corrigió y se fijó con una regresión RED/GREEN.
La cobertura actual ejercita los handlers de apertura, cancelación/Escape, guardado, estados, refresco
diferido, doble envío y resultados inciertos. Los casos HTTP comparan los efectos sobre ocho modelos,
incluyendo actividad, evidencia y cupo sembrados mediante las vías del dominio.

El coordinador repitió los 10 tests Node y 7 HTTP, ejecutó la suite completa y comprobó el flujo real
con Administrador y Delegado en un servidor temporal con SQLite en memoria. Se probaron escritura
durante una respuesta demorada, cancelación y foco, duplicados, altas sin meta, pesos históricos,
reactivación, fallos de carga y de refresco, POST guardado con respuesta perdida sin repetición,
guardado explícito y conservación de delegación/cargo/período.

Una nueva verificación independiente de esta unidad repitió 10 tests Node y 7 HTTP en copia aislada
(HTTP en 0,530 s) y aprobó cerrar el riesgo dentro del alcance. No se repitieron comprobaciones por
la sola actualización de estos documentos.

Las capturas no estuvieron disponibles porque la ventana estaba minimizada; no se declara auditoría
visual, móvil o de contraste. La revisión nativa no produjo dictamen por archivos sin seguimiento.
El navegador de pruebas y el servidor temporal se cerraron; no se modificaron bases reales ni EC2.
