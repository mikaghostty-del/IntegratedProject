# Estructura y revisión de aplicaciones

Las pruebas de Agenda, Indicadores y Organización están agrupadas en `tests/`, sin eliminar código por una búsqueda textual. `config/test_local_database.py` permanece independiente.

## Convención y verificación

- Mantener `actividades/tests/` y `cuentas/tests/`; trasladar los módulos raíz de Agenda, Indicadores y Organización a paquetes `tests/` con `__init__.py`. Para evitar la colisión entre `tests.py` y `tests/`, trasladar también los archivos `tests.py` a módulos `test_*.py` del paquete.
- Conservar contenido y pruebas existentes, incluidos cambios locales; corregir únicamente imports y rutas afectados. Los scripts Node deben encontrar los mismos archivos estáticos desde su nueva ubicación.
- La comparación de identificadores mediante el mapeo de módulos dio 207 antes y 207 después, sin faltantes ni extras. Las 207 pruebas afectadas pasaron en base efímera; también pasaron ambos scripts Node.
- Actualizar las referencias ejecutables y enlaces de pruebas. Revisar por separado las referencias históricas y consumidores externos: cambiar un nombre de módulo puede romper llamadas no presentes en este repositorio.

## Hallazgos por aplicación

| Área | Evidencia y decisión |
| --- | --- |
| Actividades | `actividades/urls.py` conecta vistas de actividades, solicitudes e historial; `apps.py` carga `senales` en `ready()` para el historial. La aprobación se consulta en `Actividad.aprobadas_de`. Conservar señales y registros aunque no parezcan llamadas directas. |
| Agenda | `agenda/urls.py` conecta las vistas; las plantillas cargan dinámicamente `agenda_extras` y `paginacion` desde `templatetags/`. El criterio de avance se duplicaba antes de la centralización de puntuación; las consultas agrupadas cumplen una función distinta y deben conservarse. |
| Indicadores | `indicadores/urls.py` conecta las vistas y `views.py` usa `ponderaciones.py`; el avance por ítem agrupa por cargo y período. El predicado compartido pertenece a la unidad de puntuación y debe conservar el alcance y agrupación de cada consulta. |
| Organización | `organizacion/urls.py` conecta las vistas de cargos y delegaciones; `organizacion/views.py` usa modelos y servicios de cuentas. Las migraciones y referencias históricas impiden tratar los modelos como prescindibles por ausencia de llamadas directas. |
| Cuentas | `cuentas/urls.py` conecta vistas y genera rutas por ámbito; `gestion.py` usa formularios, permisos y servicios de gestión. `migrations/0003_renombrar_superadmin_administrador.py` ejecuta funciones mediante `RunPython`: conservarlas aunque no aparezcan como llamadas convencionales. |
| Config | `config/urls.py` incluye las cinco aplicaciones y `config/settings.py` usa `config.local_database.default_database_path`. Su prueba aislada es una excepción explícita a la convención de aplicación. |

## Límites y seguimiento

La coincidencia de filtros de puntuación está confirmada; no se ha demostrado código de producción muerto ni se propone borrar candidatos. Antes de retirar algo, comprobar rutas, importaciones, registro de administración, comandos de gestión, señales, etiquetas de plantillas, migraciones y consumidores dinámicos o externos. Evitar reorganizaciones cosméticas sin beneficio verificable.

Quedan referencias documentales históricas o fuera del alcance de esta unidad por revisar, así como consumidores externos desconocidos. Las fixtures que exigen puntaje usan declaración y revisión explícitas, sin rebajar las expectativas.
