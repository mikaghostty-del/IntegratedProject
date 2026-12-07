# Navegación de la mesa de delegación

El menú lateral incluye Revisión para acceder a la lista de actividades por revisar y seguir. Mi perfil, el tema y la salida usan los controles compartidos de la cuenta; salir continúa siendo un formulario POST con CSRF.

El menú lateral conserva los destinos de agenda, asignaciones, historiales, funcionarios, metas e ítems.

## Cabecera y menú móvil (<=760px)

La cabecera permanece sticky y compacta en una sola línea: botón «Menú» de 44×44, búsqueda compacta, píldora del período (texto truncado) y controles de alertas y tema. «Mi perfil» y «Salir» son los mismos controles de siempre (misma sesión y mismo CSRF): en móvil se acomodan al pie del menú y en escritorio vuelven a la cabecera.

El ancho de la cabecera no se parte: tema, alertas y disparador conservan su tamaño, y la píldora del período es lo único que cede ancho. En pantallas de hasta 360px (por ejemplo 320px) el disparador queda sólo con icono —mantiene su `aria-label` y el rótulo sigue en el marcado— y la píldora conserva icono, `title` y su texto con ellipsis: el período nunca se oculta. Tema, alertas, perfil y salida no se eliminan en ningún ancho.

El botón «Menú» (`#delegado-menu-btn`) declara `aria-expanded` y `aria-controls="delegado-sidebar"`; abre el cajón desplazable y mueve el foco al botón de cierre. Ese foco se aplica cuando el cajón ya es enfocable: la clase lo abre de inmediato, pero `visibility` la resuelve el navegador, así que se espera al primer cuadro pintado en lugar de forzar un `focus()` que el navegador descartaría. La espera se cancela si el cajón se cierra, si cambia el punto de corte o si el usuario ya movió el foco a otro control. Al cerrar con `Escape` o con la capa el foco vuelve al disparador; al elegir un destino el cajón se cierra y la navegación sigue su curso, sin reasignar el foco porque se carga otra página. El escritorio conserva el riel colapsable y su preferencia guardada.

Sin JavaScript el cajón no se activa: la lista de destinos queda visible y desplazable en horizontal, por lo que la navegación sigue siendo usable.

El período de la píldora es el que la vista puso en el contexto (revisión o agenda, cerrado incluido) o, si no hay ninguno, el único período abierto real; con varios abiertos o ninguno la cabecera lo dice explícitamente en lugar de mostrar un rótulo fijo.

## Versión de recursos

`delegado.css` y `delegado.js` se sirven con la versión `delegado-movil-2`. Al cambiar la hoja o el comportamiento móvil hay que subir esa versión en `templates/base.html` y en `cuentas/tests/test_header_movil.py` para invalidar la caché de los navegadores.
