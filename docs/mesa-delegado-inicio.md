# Inicio de delegación

El resumen reutiliza los selectores de agenda para el período abierto y el equipo activo. Las decisiones y alertas consultan actividades de la delegación de la identidad activa releída, entre períodos; únicamente las decisiones de períodos abiertos son accionables. Las alertas de períodos cerrados enlazan al historial, no a una acción.

Las decisiones se ordenan por ingreso a la etapa pendiente, luego por identificador de actividad. Para reenvíos se usan los eventos de historial y versiones de corrección; para puntaje pendiente, la fecha de validación. Si existe un rechazo sin reenvío posterior comprobable, se muestra fecha histórica desconocida y se ordena al final. Nunca se usa la fecha de actividad como fecha de ingreso. La lista muestra hasta ocho elementos; la cantidad de decisiones no está limitada. Los informes analíticos periódicos quedan fuera de este inicio.

`actividades.selectores_mesa.pendientes_delegado(usuario, limite=8)` devuelve `(revisiones, alertas, cantidad)`. Cada entrada contiene `stage`, `id` de actividad, `url`, `pending_since`, `trustworthy`, `closedperiod`, `motive`, `activity`, `owner` y `action`. Rechaza identidades no activas, no delegadas o sin delegación.
