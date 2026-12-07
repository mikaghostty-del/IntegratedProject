# SGR · inventario del sistema visual actual

Inventario de los estilos compartidos implementados, no una certificación de accesibilidad. La guía aprobada está en `design.md`. Fuentes de este inventario: `agenda/static/agenda/tema.css` (paletas y alias), `agenda/static/agenda/base.css` (tipografía y componentes), `agenda/static/agenda/delegado.css` (navegación) y `agenda/static/agenda/auth.css` (superficies de acceso). No se modificaron las fuentes.

## Paletas

Los 33 nombres siguientes existen en cada tema; los últimos siete son alias. El claro usa crema y marfil; el oscuro, carbón cálido. El CSS incluye un oscuro por preferencia del sistema sin tema explícito; `templates/base.html` establece un tema explícito, claro por defecto. Los valores comunes y los alias se heredan.

| Token | Claro | Oscuro | Uso |
|---|---|---|---|
| `--bg` | `#F6F2EA` | `#1A1413` | Fondo |
| `--surface` | `#FFFDF9` | `#251D1C` | Superficie |
| `--ink` | `#1F2A33` | `#F3ECE4` | Texto |
| `--muted` | `#4A5560` | `#B5A9A0` | Texto secundario |
| `--line` | `#E2DACB` | `#493B38` | Borde decorativo |
| `--accent` | `#7A1B1E` | `#F2A3A8` | Enlaces |
| `--action` | `#7A1B1E` | `#9B2226` | Acción principal |
| `--accent-fg` | `#FFFFFF` | `#FFFFFF` | Texto de acción |
| `--nav` | `#7A1B1E` | `#7A1B1E` | Marca |
| `--nav-2` | `#591314` | `#591314` | Marca profunda |
| `--soft` | `#F6E9E7` | `#3A2223` | Selección suave |
| `--focus` | `#7A1B1E` | `#F2A3A8` | Foco |
| `--control-border` | `#897A69` | `#A18E85` | Borde de control |
| `--faro-a` | `#7A1B1E` | `#F2A3A8` | Ilustración |
| `--faro-b` | `#0E5C68` | `#5DB4C0` | Información |
| `--faro-c` | `#1F2A33` | `#F3ECE4` | Ilustración |
| `--faro-l` | `#F6E9E7` | `#3A2223` | Fondo de ilustración |
| `--ok` | `#166534` | `#5FCB8A` | Éxito |
| `--warn` | `#92400E` | `#E5B35A` | Atención |
| `--bad` | `#991B1B` | `#F0827A` | Error |
| `--ok-bg` | `#DCFCE7` | `#16301F` | Fondo éxito |
| `--warn-bg` | `#FEF3C7` | `#33290F` | Fondo atención |
| `--bad-bg` | `#FEE2E2` | `#3A1B19` | Fondo error |
| `--ok-action` | `#166534` | `#166534` | Acción positiva |
| `--bad-action` | `#991B1B` | `#991B1B` | Acción peligrosa |
| `--trazo` | `#897A69` | `#A18E85` | Borde |
| `--granate` | `--action` | `--action` | Alias |
| `--granate-oscuro` | `--nav-2` | `--nav-2` | Alias |
| `--crema` | `--bg` | `--bg` | Alias |
| `--tinta` | `--ink` | `--ink` | Alias |
| `--tinta-suave` | `--muted` | `--muted` | Alias |
| `--azul-costero` | `--faro-b` | `--faro-b` | Alias |
| `--linea` | `--line` | `--line` | Alias |

Fuente: `agenda/static/agenda/tema.css`. El inventario contiene 26 nombres de color directo y 7 alias: 33 nombres por tema. Los valores repetidos no representan colores distintos.

## Tipografía

Fuente: `agenda/static/agenda/base.css`. `--f-display`: Fraunces, Georgia, serif; `--f-body`: Inter, system-ui, sans-serif; `--f-mono`: JetBrains Mono, ui-monospace, monospace. Los tableros autónomos usan solo los fallbacks locales. Cuerpo 15 px / 1.5; títulos 32 / 23 / 17 px / 1.15; h1 28 px hasta 480 px; ayuda 13 px; mono .92em con cifras tabulares.

## Geometría y componentes

Fuente: `agenda/static/agenda/base.css`. No hay escala geométrica centralizada: ejemplos de espaciado 4, 8, 12, 14, 16 y 24 px; radios 4, 6, 8, 12 y 99 px. Contenedor máximo 1140 px, padding 20px 16px 56px. El diálogo usa `0 12px 32px rgba(0,0,0,.28)` y fondo `var(--modal-overlay, rgba(0,0,0,.45))`; la paleta no define ese nombre y se usa el valor de respaldo.

Navegación granate, tarjetas con borde y superficie, botones primarios y secundarios, etiquetas semánticas con texto, formularios con labels y bordes de control, tablas con scroll contenido y avisos persistentes. Los controles generales apuntan a 44 px; el shell contiene excepciones de 36 px en el encabezado y 40 px en la barra lateral. `:focus-visible` utiliza contorno de 2 px con separación de 2 px; el botón del menú del delegado usa 3 px.

`base.css` también define paginación, avisos en flujo (`.swal`), diálogo nativo (`.dlg`) y selector de tema (`.tema-sw`). El shell de `agenda/static/agenda/delegado.css` presenta encabezado fijo de 56 px, barra lateral de 260 px (68 px contraída) y cajón móvil hasta 760 px.

| Token | Valor | Uso y fuente |
|---|---|---|
| `--sidebar-w` | `260px` | Barra lateral expandida · `agenda/static/agenda/delegado.css` |
| `--sidebar-w` | `68px` | Barra lateral contraída · `agenda/static/agenda/delegado.css` | La guía `design.md` añade recomendaciones de composición, contraste y movimiento reducido; no todas son declaraciones de CSS.

## Superficies de acceso

Fuente: `agenda/static/agenda/auth.css`, cargada por `templates/cuentas/base_auth.html` después de `base.css`.

La marca es el escudo de `templates/includes/_marca.html`: trazo `#B81428` sobre superficie, blanco sobre el panel granate. El panel de acceso usa `--nav` y `--nav-2`, que valen igual en ambos temas, con texto en blanco translúcido; no introduce colores fuera de los tokens. La tarjeta simple `.card.login` sigue sirviendo a las cuatro pantallas de recuperación de contraseña; el panel partido es exclusivo de `templates/cuentas/login.html` y colapsa a una franja de marca por debajo de 980 px.

La ilustración del Faro Monumental se retiró junto con `templates/includes/_faro.html`: ninguna superficie visible la usa. Los tokens `--faro-a/b/c/l` permanecen en `tema.css` porque `base.css` (avisos `.swal`), `agenda.css` y `tubo.css` los consumen, y `--azul-costero` los referencia.
