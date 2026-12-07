# Organizaciones comunitarias v1: verificación funcional local completada

Esta evidencia corresponde a la **versión inicial**. La ampliación de ficha y los nuevos permisos del Coordinador/Funcionario están en [verificación de la ampliación](organizaciones-ficha-permisos.md); sus resultados no se deducen de esta prueba histórica.

El mantenedor está implementado, verificado y guardado localmente mediante pruebas HTTP, comprobación independiente y recorrido de navegador completado con prueba manual del usuario. No existe aprobación nativa de revisión; esto no completa toda la Evaluación 3 ni activa la migración en bases reales.

## Alcance implementado

- Catálogo común con nombre único global y delegación responsable.
- Administrador: administra todo; Delegado: consulta todo y administra sus organizaciones; Funcionario: solo consulta.
- Alta, búsqueda, filtros de delegación/estado, edición y desactivación/reactivación sin eliminar registros.
- Identidad normalizada que ignora mayúsculas y espacios sobrantes, también entre delegaciones y registros inactivos.
- Sin importación ni vínculos nuevos a solicitudes o actividades; la selección en gestiones queda para otra unidad.
- Uso y límites en [guía del mantenedor](../../organizaciones-comunitarias.md).

## Evidencia observada

Destino: `.venv/eval3-next`, base `6dddb93`, con cambios previos preservados.
Pruebas sobre SQLite en memoria, sin migrar bases compartidas ni EC2.

| Comprobación | Resultado |
| --- | --- |
| Primera implementación | RED: cinco fallos de rutas ausentes; no representa RED individual de cada regla. |
| Cobertura ampliada | Pruebas de comportamiento existente; sin RED de producto inventado. |
| Focalizadas del autor | 41 aprobadas en 3,075 s. |
| Repetición del coordinador | 41 aprobadas en 2,973 s; `manage.py check` sin problemas. |
| Suite completa | **826 aprobadas en 299,391 s**, salida 0. |
| Verificación independiente aislada | 41 aprobadas en 4,081 s; check y migración dry-run sin cambios. |
| Restricción UNIQUE real | HTTP con prevalidación obsoleta simulada rechaza duplicado en SQLite; sin nuevas filas y la siguiente alta válida funciona. No demuestra una carrera simultánea de dos solicitudes. |

La revisión independiente corroboró las guardas y la identidad; no demostró un acceso indebido o una falla de unicidad.
Su observación sobre campos extra `activa` ignorados no se admitió como bloqueo: no existe un requisito de rechazar campos desconocidos y las pruebas conservan que el estado cambia solo por sus acciones específicas.

## Navegador: evidencia y prueba pendiente

- Primer servidor ficticio no arrancó por validación de similitud de contraseña; no llegó a probar la aplicación.
- Nueva unidad aislada autorizada por el usuario, con fixture corregida: acceso del Administrador, navegación, rechazo de nombre en blanco, alta y renombrado aprobados.
- Filtros combinados y limpieza aprobados; cancelar desactivación conserva estado y confirmar desactiva sin borrar la fila.
- Filtro de inactivos aprobado y confirmación de activación mostrada.
- La siguiente ejecución del navegador terminó por timeout de 40 s sin salida: **no se conoce su resultado**. No se repitió ni se reclamó éxito de acciones posibles tardías.
- Faltan observación de reactivación final, rechazo de duplicado en navegador, recorrido de Delegado/Funcionario y estructura a 1400/390 px. Esas reglas tienen pruebas HTTP, pero no reemplazan la evidencia de navegador pendiente.
- TaskSpace 7 quedó sin finalizar por error; el servidor ficticio de aquella ejecución fue detenido. No se modificaron datos reales.

## Prueba manual guiada autorizada

El usuario eligió «vamos con la prueba manual». Se prepara una fixture nueva en `http://127.0.0.1:8876`, con SQLite en memoria y servidor limitado a 30 minutos; no es la base real ni reutiliza las mutaciones de la automatización anterior.

Resultados **confirmados explícitamente por el usuario**, en respuesta a los cinco casos de la guía:

1. Administrador: activar `Club Histórico`; la misma fila cambia de Inactiva a Activa.
2. Administrador: intentar crear `  JUNTA   SUR  ` con responsable Norte; mostrar `Ya existe una organización con ese nombre.` sin agregar otra organización.
3. Delegado Norte: ver organizaciones de Norte y Sur, con controles de edición/estado solo en las de Norte; no poder elegir otra responsable al crear.
4. Funcionario: consultar la lista sin Nueva organización, Editar, Activar o Desactivar.
5. Revisar la pantalla a 1400 y 390 px: controles utilizables, sin superposición o desbordamiento horizontal de la página; la tabla puede desplazarse dentro de su contenedor.

Respuesta del usuario, textual: «1 ok, 2 ok, 3 ok, 4 ok, 5 ok.»

Los cinco casos se dan por comprobados mediante esa prueba manual. No se atribuyen al agente capturas, medidas exactas del DOM o automatización adicionales. El servidor ficticio fue detenido al recibir los resultados.

## Límites de entrega

MySQL, carrera simultánea de dos solicitudes, importación, selección en gestiones y EC2 no verificados ni ejecutados.
La evaluación nativa sigue sin dictamen por el alcance con archivos sin seguimiento; no hay linaje, aprobación o recibo.
El usuario eligió `feature-branch-chain`, sin PR, push ni publicación. `main` se verificó como rama principal remota; no se hizo fetch, pull, rebase o merge. Se conserva la base de integración actualizada `6dddb93`, sin mezclar cambios previos en los cortes de M7.

| Corte local | Commit | Comprobación del árbol comprometido aislado |
| --- | --- | --- |
| Catálogo, permisos e identidad | `f7158d9e4436e1fa7b2904e944e68b812382a6c5` | 39 pruebas focalizadas aprobadas en 2,471 s; check y migración dry-run limpios. |
| Navegación, dos pruebas y evidencia | `cf639a0ce013509e2a514013f36003666bc1295b` | 41 pruebas focalizadas aprobadas en 2,233 s; check y migración dry-run limpios. |

Ramas locales: tracker `feat/eval3-organizaciones` → `feat/eval3-organizaciones-01-catalogo` → `feat/eval3-organizaciones-02-navegacion`. El corte de catálogo conserva sus guardas y pruebas HTTP juntas: 610 líneas cambiadas, 590 sin la migración generada. No se omitió cobertura para alcanzar el tamaño orientativo de 400.

Ambos rangos comprometidos solicitaron evaluación nativa; se devolvió alcance no evaluable por archivos sin seguimiento, sin `reviewDue`, ruta START ni dictamen. No se abrió ni reconoció un linaje. La comprobación independiente y funcional sí está completa; no se presenta como una aprobación nativa.

386 archivos rastreados ajenos a M7 conservan sus hashes iniciales y los tres menús conservan íntegros sus cambios previos además del nuevo enlace. El documento de selección permanece con las demás fichas anteriores sin seguimiento: no se añadió todo ese trabajo previo a los commits de este mantenedor.
La verificación funcional ya está completa. La prueba de navegador automatizada quedó parcial históricamente; la prueba manual explícita completa los cinco casos restantes, no inventa un resultado del lote que terminó por timeout.
