# Períodos: búsqueda, filtros y corrección del nombre

La pantalla de Períodos permite combinar búsqueda por nombre y estado abierto/cerrado,
y corregir nombres sin editar fechas ni alterar el estado. Esta unidad no completa toda la Evaluación 3.

## Uso

1. Como Administrador activo, ingresar a **Períodos**.
2. Escribir parte del nombre, elegir **Todos**, **Abierto** o **Cerrado** y pulsar **Filtrar**.
   **Limpiar** restablece la consulta; sin coincidencias se muestra un aviso.
3. Desplegar **Cambiar nombre de…**, corregir el texto y pulsar **Guardar nombre**.
   El nombre es obligatorio, admite hasta 60 caracteres y descarta espacios en sus extremos.
   El guardado conserva la búsqueda y el filtro de estado.
4. Crear, abrir y cerrar siguen disponibles con sus validaciones anteriores.
   Abrir/cerrar mantiene la confirmación y su opción de cancelar.

## Límites y preservación

- La edición escribe únicamente `nombre`; campos de fechas o estado enviados junto al renombrado no se aplican.
- Las fechas de registros existentes no se editan desde esta pantalla. Las fechas del alta siguen disponibles.
- No se incorporó retiro, eliminación, migración ni modificación de metas o actividades.
- Las actividades se relacionan con períodos por su fecha, no por una FK. Por eso la edición de fechas
  requiere una unidad futura que proteja también altas concurrentes y las ventanas anterior y propuesta.
- El alcance permanece restringido al Administrador activo, sin ampliar permisos.

## Verificación local

Destino: `.venv/eval3-next`, rama `feat/eval3-base-actualizada`.
Las comprobaciones usan SQLite en memoria y datos ficticios, no bases compartidas ni EC2.

- RED: siete métodos nuevos, con siete fallos reportados antes de implementar; los fallos incluyen subcasos.
- Primera ejecución posterior: 17 pruebas, un fallo del propio test al consultar un mensaje ya consumido
  por la comprobación de redirección. Se corrigió para comprobar la respuesta seguida del POST.
- Reejecución focalizada: **17 pruebas aprobadas en 7,831 s**.
- `manage.py check`: sin problemas. Suite completa: **805 pruebas aprobadas en 422,756 s**, salida 0.
  Estas verificaciones corresponden al destino actualizado y a esta unidad; no acreditan EC2.
- Navegador delegado: búsqueda y estado combinados, renombrado a «Gestión histórica» conservando consulta,
  fechas y estado cerrado; nombre de solo espacios rechazado con HTTP 400 y sin modificar lo guardado;
  limpieza de filtros; formularios de nombre sin fechas y alta separada; cancelar apertura/cierre sin cambios.
- Comprobación estructural de navegador: sin IDs duplicados ni desbordamiento horizontal a 1400 y 390 px.
  No es una auditoría visual completa y no se generaron capturas nuevas. No se envió el alta desde el navegador.
- Evaluación nativa en el destino: no evaluable por archivos sin seguimiento que requieren declaración explícita.
  No hay dictamen de revisión, linaje ni aprobación nativa. El plan devuelto mantiene la autoverificación
  funcional y no exige verificador independiente para este alcance acotado.

## Decisión de alcance

Solicitud original:

> sigamos con la evaluacion 3

Tras detectar las asociaciones históricas y el alcance concurrente de editar fechas, el usuario seleccionó:

> Primero filtros y nombre; fechas sin editar (recomendado)

La edición de fechas queda pospuesta. No se autorizó publicar, desplegar ni modificar EC2.
