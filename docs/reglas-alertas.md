# Reglas de alerta globales

Las reglas iniciales calculan avisos de solicitudes por vencer (siete días, advertencia) y vencidas (crítica). Son globales y únicas por tipo; no crean notificaciones persistentes ni envían correos. La migración inicializa ambas en la base destino; su aplicación debe coordinarse y verificarse en una base aislada antes del despliegue.

`cargar_configuracion()` lee una instantánea inmutable por consulta de pantalla, sin caché global ni escrituras. `clasificar()` y `condiciones_plazo()` comparten la frontera: antes de hoy vencida, desde hoy hasta el último día inclusive por vencer; una solicitud realizada siempre queda como realizada. `aviso_plazo()` entrega metadatos y mensaje solo cuando la regla correspondiente está activa. Desactivar o retirar una regla no cambia la condición real; si falta la regla por vencer se usan siete días para clasificar y no se emite su aviso.

El Tubo y el detalle calculan los avisos al consultar con una instantánea por pantalla. Las tarjetas, filtros y clasificación describen el plazo operativo incluso si la regla está desactivada; en ese caso muestran «Aviso desactivado» sin mensaje ni decoración de alerta. La prioridad activa determina la severidad visual. Los avisos de la mesa del delegado no se modifican. No cambia solicitudes, metas ni puntajes.

Solo una cuenta Administrador activa puede consultar o administrar las reglas en **Reglas de alerta**. La configuración es global, sin variantes por delegación. El listado permite buscar por nombre y filtrar por estado; muestra quién realizó la última modificación y cuándo.

Las reglas iniciales ocupan los tipos Por vencer y Vencida. Solo puede existir una regla por tipo, incluso si está inactiva: edite o reactive la existente. El tipo no cambia al editar. La anticipación es un número entero no negativo; para Vencida debe ser cero. La prioridad es Advertencia o Crítica.

El formulario rechaza intentos de cambiar el tipo o enviar campos protegidos de estado, auditoría, delegación o privilegios. Para desactivar o activar una regla, use la confirmación del listado. Estas acciones usan POST y la protección CSRF nativa; rechazan campos adicionales y no eliminan la regla. Desactivarla no modifica la fecha, el estado ni la condición real de vencimiento de las solicitudes. El servidor asigna la identidad del administrador y la fecha de modificación.
