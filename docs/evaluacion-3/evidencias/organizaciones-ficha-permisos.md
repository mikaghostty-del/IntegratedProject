# Ficha comunitaria y nuevos permisos: verificación actual

La ampliación está implementada y verificada funcionalmente. El usuario confirmó los casos nuevos 1–4; el caso 5 móvil falló, se reprodujo, se corrigió y su nueva presentación fue comprobada en navegador real. La suite final aprueba **835 pruebas** y ambos cortes de código están guardados y comprobados aisladamente.

## Alcance aprobado

- Administrador y Coordinador: gestión global del catálogo.
- Delegado y Funcionario: consulta global, alta/edición/activación/desactivación de organizaciones de su propia delegación, sin transferir responsabilidad.
- Siete campos opcionales: tipo, domicilio legal, socios activos, fecha de constitución, Nº REG. P.J., fecha de inscripción y REG. DIR. Nº.
- Tipos específicos: adulto mayor, deportiva, centro de madres, cultural, juvenil, comité u otra funcional; opción Sin clasificar para datos desconocidos.
- La delegación responsable existente representa el territorio. No hay importación, clasificación automática, interpretación legal de comités ni cambio de identidad global por nombre.
- Registros anteriores permanecen sin clasificar y con campos nuevos vacíos; números de registro como texto conservando ceros y letras, sin una nueva regla de unicidad.

## Evidencia observada

Base de esta ampliación: `3477ca8ee6353744318f218b37adc7e3eb253ad4`; rama `feat/eval3-organizaciones-03-ficha` en `.venv/eval3-next`.
Toda prueba de datos/migración usa SQLite aislado; ninguna base real o EC2 fue migrada.

| Comprobación | Resultado |
| --- | --- |
| RED | Tres pruebas fallaron en 0,108 s: creación de Coordinador/Funcionario denegada y ficha ausente. |
| GREEN focal del autor | 49 aprobadas en 2,583 s; check y migración dry-run limpios. |
| Repetición focal del coordinador | 49 aprobadas en 2,598 s; check limpio. |
| Suite antes del arreglo móvil | 834 aprobadas en 230,055 s, salida 0; resultado histórico de la ficha ampliada. |
| Suite final después del arreglo móvil | **835 aprobadas en 231,529 s**, salida 0; focalizadas 50 en 3,285 s y check limpio. |
| Verificación independiente | 49 aprobadas en 3,147 s; check y migración dry-run limpios. |
| Prueba independiente específica | Una aprobada en 0,084 s: Coordinador degradado a Funcionario ajeno dentro de la transacción recibe 403 al editar ficha/desactivar, sin cambiar registros. |
| Migración 0003 → 0004 | Prueba aislada preserva nombres, identidad, responsables, estados y cantidad; nuevos campos vacíos. La migración contiene solo siete AddField. |

Los registros inválidos conservan la ficha/cantidad; se comprueban campos vacíos, cero/positivos/negativos, fechas válidas/inválidas, tipos, identificadores con ceros/letras, limpieza de opcionales, permisos y CSRF. El cero se muestra con `default_if_none`; las fechas del formulario usan ISO para no perderlas al editar. No se incorporaron reglas nuevas sobre fechas futuras o su orden.

La revisión independiente no reprodujo bloqueos de seguridad causados por esta ampliación. Su ejecución no incluyó la prueba de navegador ni la suite global, que tienen evidencia separada del coordinador. MySQL y carreras simultáneas no están acreditados.

## Comprobación funcional y corrección móvil

La prueba usó una copia ficticia en `http://127.0.0.1:8877`, con SQLite en memoria, sin reutilizar la aprobación manual de v1. El usuario informó resultados concretos para estos cinco casos:

1. Coordinador: acceder al menú y editar la ficha de Organización Sur Demo sin cambiar su delegación.
2. Funcionario Norte: editar Organización Norte Demo, cambiar tipo, guardar socios activos en cero y conservar fechas y números `00012/A` y `00090/B` al abrir Ver ficha.
3. Funcionario: crear una organización con los campos nuevos vacíos; queda en Norte sin elegir otra responsable. Desactivar y activar la misma fila funciona sin eliminarla.
4. Funcionario: ver Organización Sur Demo sin controles de modificación; Organización Histórica Demo sigue sin clasificar y sin datos de ficha inventados.
5. Verificar formulario y ficha expandida en escritorio y pantalla angosta sin controles tapados ni desbordamiento de toda la página.

Respuesta original del usuario: «1 ok, 2 ok, 3 ok, 4 ok, 5 en movil la lectura no se entiende», con captura seleccionada `Captura de pantalla 2026-11-02 134030.png`. Casos 1–4 aprobados por el usuario; el caso 5 se corrigió después, no se registra falsamente como aprobación humana.

### Móvil: reproducción y comprobación real

- Antes, a 390 px: primera celda de 72 px, fila expandida de 607 px y acciones hasta x=444 px; nombres y etiquetas se fragmentaban.
- Corrección limitada al listado: hoja CSS propia, mismas filas/formularios/IDs/condiciones de permisos. A ≤700 px se apilan datos, delegación, estado y acciones a ancho útil; escritorio mantiene tabla.
- RED estructural: una prueba falla por falta del recurso; GREEN focal: una aprobada y combinación de 50 pruebas aprobada. No se presenta esa prueba estructural como suficiente evidencia visual.
- Tras recarga normal de la fixture se verificó CSS real con HTTP 200 y nuevos hooks, sin inyectar estilos ni DOM. La fixture anterior había servido la plantilla en caché; no se confundió esa recarga con un resultado válido.
- Después, a 390 px: celda/ficha de 324 px, fila expandida de 340 px, botones hasta x=163 px. A 320/540 px: anchos de 254/474 px; sin desbordamiento de documento.
- A 1400 px: tabla/cabecera/fila conservan su presentación nativa, tabla de 1074 px; tres registros, dos diálogos propios, sin IDs duplicados ni controles para el registro ajeno.
- Capturas antes/después inspeccionadas por el coordinador. TaskSpace 8 finalizó una sola vez; no se reutilizó ni operó el antiguo espacio con error 7.
- No se repitieron mutaciones en esa comprobación de diseño; los casos 1–4 y la verificación independiente de seguridad se conservaron, porque el arreglo no cambió backend ni permisos.

[Antes](organizaciones-movil-antes.png) · [Después](organizaciones-movil-despues.png)

La fixture se recargó únicamente para cargar plantilla/recursos nuevos y reiniciar sus datos ficticios. El monitor temporal actual es job 12, con límite de 30 minutos; no corresponde a una base real.

## Límites

Sin importación del Excel, asignación de datos reales, vínculos a actividades/solicitudes, despliegue ni migración compartida. La captura aportada se usó únicamente como referencia de columnas.
La evaluación nativa sigue no disponible por archivos sin seguimiento; no hay linaje, dictamen, aprobación o recibo de esta ampliación.
La prueba funcional de la ampliación y el arreglo móvil está completa. Los commits de v1 se conservan sin modificar.

| Corte | Commit | Comprobación del árbol comprometido aislado |
| --- | --- | --- |
| Ficha opcional y permisos | `bd52ac4dbe1bde0490c15803daee8d2e73556b32` | 49 pruebas aprobadas en 3,092 s; check y migración dry-run limpios. |
| Corrección móvil y capturas | `8e6eec0dca07042318fd1a114c37081dab627107` | 50 pruebas aprobadas en 2,702 s; check y migración dry-run limpios. |

Cadena local: `feat/eval3-organizaciones-02-navegacion` → `feat/eval3-organizaciones-03-ficha` → `feat/eval3-organizaciones-04-movil`. Cortes de 328 y 240 líneas de texto, con pruebas/documentación de cada comportamiento, sin arrastrar el historial agregado anterior al alcance de revisión. Las capturas contienen únicamente datos ficticios.

Los dos rangos comprometidos solicitaron evaluación nativa y ambos quedaron no evaluables por archivos sin seguimiento, sin `reviewDue` ni ruta START. No se pidió ni fabricó consentimiento, linaje o aprobación. La verificación independiente de permisos y la comprobación funcional sí están completas.

Se preservaron 391 archivos rastreados de la base que no cambiaron por esta ampliación; los 13 archivos fuente/guía de la ampliación y el arreglo móvil coinciden con lo guardado. Los demás cambios previos siguen sin staging y la ficha general de selección continúa junto a las otras fichas previas sin seguimiento.

La vista temporal de `8877` puede usarse mientras siga activo el monitor acotado del coordinador; no representa una base real ni una activación persistente. Sin publicación, importación, push/PR/merge ni migración real.
