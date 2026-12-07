# Felicitaciones y reclamos por delegación

## Alcance aprobado

Solicitud: «si, el respaldo para despues y funcionarios tambien pueden ver.»

- Un registro por delegación: tipo, fecha, asunto, descripción y procedencia; autor y fecha de carga asignados por el servidor.
- El Delegado registra únicamente en su delegación activa. Delegado y Funcionario consultan la propia; Administrador y Coordinador tienen consulta global, sin alta.
- Alta, listado con búsqueda/paginación y detalle. No se agregaron edición, eliminación, vínculo a un funcionario, archivos ni notificaciones.
- Los registros no afectan puntaje, actividades, solicitudes ni cupos.

## Comprobaciones observadas

- RED previo a la implementación: alta de cada tipo devolvía 404 en vez de 302. **No se capturó RED previo para cada regla restante**; las pruebas posteriores no se presentan como evidencia histórica de RED.
- Escritor: 12 pruebas focalizadas y 47 de regresión aprobadas. Diferencial de 40 casos HTTP representativos contra `6658426`, sin diferencias normalizadas, subprocesos con salida 0 y stderr vacío. No fue un recorrido exhaustivo de todas las rutas.
- Verificador independiente: 59 pruebas y 3 probes aprobados; 28 comparaciones adicionales de estados/redirecciones coincidentes con la base. Probó delegación y permiso vigentes dentro de la serialización, falsificación de autoridad, rechazo sin cambios, 404 fuera de ámbito y rollback posterior al insert. Sin bloqueos concretos.
- Padre: suite completa de **900 pruebas aprobadas en 247,236 s, salida 0**; check limpio y sin deriva de migraciones. Después incorporó dos probes como regresiones permanentes y verificó **14 focalizadas aprobadas en 1,063 s**. La ejecución global de 900 precede a esos dos tests nuevos; no se afirma una suite global de 902.
- Migraciones históricas y provisión: tabla nueva y permisos nuevos; se conserva la revocación de permisos anteriores y los grupos ajenos. No se modificó la migración previa de grupos.

## Límites de entrega

Pruebas sobre bases aisladas. No se migró la base activa, no se modificó EC2 ni se publicó código. Requiere `organizacion.0006_felicitacion_reclamo` y `cuentas.0005_permisos_felicitaciones_reclamos` antes de activar el flujo en otra base.

## Navegador aislado

SQLite en memoria, seis cuentas ficticias y dos delegaciones en `127.0.0.1:8891`; ningún dato de la base activa. El Delegado creó ambos tipos sin archivo y consultó su listado/detalle. El Funcionario vio los dos registros propios, sin botón de alta ni archivos; detalle ajeno 404 y alta 403. Se comprobó la consulta global sin alta para Administrador y Coordinador.

Captura móvil inspeccionada a 390 px: [consulta de un Funcionario](felicitaciones-funcionario-movil.png). El respaldo sigue diferido. El espacio de navegador terminó y el servidor aislado fue detenido.

## Corte local

`9e1ce94` en `feat/eva3-felicitaciones-reclamos`, sobre `6658426`: 607 líneas autorales incluyendo pruebas y documentación, con un único comportamiento coherente. ASSESS nativo sobre ese rango devolvió riesgo medio y `reviewDue=false` (`under_budget`); la elevación por seguridad mantuvo la verificación independiente ya satisfecha. No se inició revisión nativa ni se afirma aprobación o consumo de autoridad nativa. Sin push ni cambios de la base activa.

Ver [uso](../../felicitaciones-reclamos.md) y [seguimiento](../../../odd/tasks/eva3-delivery.md).
