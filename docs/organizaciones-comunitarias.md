# Organizaciones comunitarias

El catálogo común conserva organizaciones y su delegación responsable. En la navegación, abra **Organizaciones comunitarias** para consultar o administrar el catálogo según su rol.

## Uso

1. Busque por nombre, Nº REG. P.J. o REG. DIR. Nº, y filtre por estado, categoría y delegación responsable; use **Limpiar** para volver al listado completo. El listado muestra 50 organizaciones por página con navegación numerada que conserva los filtros. En pantallas pequeñas, cada organización aparece con sus datos apilados; use **Ver ficha** para abrir `comunitarias/<pk>/`, donde están todos los campos y las acciones editar, activar y desactivar.
2. Cree una organización: Administrador o Coordinador elige una delegación activa; Delegado y Funcionario quedan vinculados a su propia delegación.
3. Complete la ficha opcional y edite los datos permitidos. Solo Administrador y Coordinador pueden cambiar la delegación responsable. Use **Desactivar** o **Activar** y confirme para cambiar el estado; el registro se conserva.
4. Registre a las personas de la directiva y a los contactos sin cargo desde la ficha, y consulte su historial y su auditoría en la misma pantalla.

| Rol | Alcance |
| --- | --- |
| Administrador | Consulta y administra todo el catálogo. |
| Coordinador | Consulta y administra todo el catálogo. |
| Delegado y Funcionario | Consultan todo; administran solo los registros de su delegación activa. |
| Otros roles | Sin acceso. |

## Ficha opcional

La ficha tiene URL propia (`organizacion/comunitarias/<pk>/`) y concentra todos los campos con las acciones editar, activar y desactivar; el listado ya no despliega el detalle dentro de la tabla.

La categoría puede dejarse **Sin clasificar**. También son opcionales domicilio legal, socios activos (entero no negativo) con un detalle de texto libre (por ejemplo `6 CLUBES`), fechas de constitución e inscripción y los identificadores de texto Nº REG. P.J. y REG. DIR. Nº. La delegación responsable representa el territorio. Los registros anteriores permanecen sin clasificar y con la ficha vacía; no se infiere una figura legal.

## Personas y directiva

La ficha registra a las personas en dos tablas relacionadas: **Persona** (RUT, nombre, teléfono y correo) y **Asignación** (organización, cargo —si corresponde—, tipo titular o suplente, fechas y respaldo documental). La interfaz ya no escribe en la tabla anterior `PersonaDirectiva`; sus datos se preservaron en la migración `organizacion.0010_persona_asignaciondirectiva_registroauditoria` y se siguen mostrando.

- El **RUT es obligatorio** al registrar una persona nueva y se guarda normalizado; se acepta con puntos, sin puntos o sin guion. Una persona preservada de la directiva anterior puede seguir sin RUT y completarlo después, pero nunca se le inventa uno: el RUT ausente queda registrado como **NULL**, no como texto vacío, y una vez guardado un RUT no puede quedar vacío.
- El RUT registrado es **único en la base**. Se admiten varias personas sin RUT porque los NULL no compiten entre sí, y no se elimina ni se fusiona ningún registro para resolver un duplicado: la ficha muestra el aviso y conserva los datos.
- La persona se **reutiliza por RUT normalizado**: el mismo RUT puede vincularse a varias organizaciones y su contacto es **compartido**. Al reutilizarlo, la ficha avisa que el contacto se comparte; los cambios de teléfono o correo se aplican a todas las organizaciones vinculadas.
- Las personas con el mismo nombre y distinto RUT **no se fusionan**: cada registro mantiene su identidad.
- Cada organización puede registrar **un titular por cargo y suplentes** en el mismo período. Dos titulares con períodos superpuestos se rechazan; los suplentes identificados como tales se permiten.
- Un **contacto sin cargo** no integra la directiva: se registra sin cargo ni tipo, con fechas opcionales, y aparece en su propia tarjeta de la ficha.

## Vigencias, historial y respaldo

Cada asignación admite **fecha de inicio**, **término previsto**, **término efectivo**, **fecha del respaldo documental** y **referencia** del acta, certificado o documento que acredita la directiva. La carga de archivos queda para una etapa posterior. Una fecha desconocida, incluida la de inicio, puede quedar sin completar: no se infiere ni se calcula un vencimiento legal automático.

| Estado | Cuándo se muestra |
| --- | --- |
| Vigente | El período ya comenzó y el término conocido está a más de 30 días o no existe. |
| Próximo a vencer | El término previsto vence en 30 días o menos; también se marca en el listado. |
| Vencido | El término efectivo o el previsto ya pasó. |
| Futuro | La fecha de inicio es posterior a hoy. |
| Sin fechas suficientes | No hay fecha de inicio para determinar cuándo comenzó. |

El **cierre** guarda el término efectivo y mueve la asignación al **historial**, donde se conserva junto con reelecciones y reemplazos. No hay borrado de personas ni de asignaciones, y una asignación cerrada no se puede reescribir: un reemplazo se registra como una asignación nueva.

## Búsqueda y filtros

El listado agrega tres filtros que se combinan con los anteriores y nunca duplican una organización:

- **Persona o RUT**: busca por nombre o por RUT, con o sin puntos y guion.
- **Cargo de la directiva**: muestra las organizaciones con ese cargo y vigencia abierta (sin término efectivo y con término previsto no vencido).
- **Próximo a vencer (30 días)**: muestra solo las organizaciones con algún término previsto dentro de los próximos 30 días.

## Privacidad y auditoría

La ficha y el listado son visibles para Administrador, Coordinador, Delegado y Funcionario. Las escrituras sobre personas, asignaciones y contactos requieren administrar la organización: Administrador y Coordinador en todo el catálogo, Delegado y Funcionario solo en su delegación activa. Una persona compartida puede actualizarse desde cualquiera de las organizaciones vinculadas.

Cada alta, modificación y cierre deja un registro de auditoría con la fecha, la acción, la cuenta responsable y los **nombres de los campos** modificados. La auditoría no duplica RUT, teléfono, correo ni nombre, y la constancia sobrevive aunque la cuenta responsable se elimine. El registro y su auditoría se confirman juntos: si falla la auditoría, no se guarda el cambio. Las mutaciones comprueban la identidad persistida, bloquean la organización y la persona implicadas, y rechazan referencias a personas o asignaciones de otra organización.

## Identidad y estado

El nombre es único globalmente, incluso entre delegaciones y registros inactivos. Se ignoran mayúsculas y espacios sobrantes para comparar; los acentos se conservan. Un nombre duplicado debe corregirse o recuperarse mediante la reactivación del registro existente. No hay borrado; la importación técnica desde un CSV local y la carga masiva desde la planilla municipal se describen más abajo.

La desactivación conserva los datos. La selección de organizaciones activas en gestiones futuras queda fuera de este mantenedor: aún no está vinculada a actividades ni solicitudes.

## Importación técnica desde CSV local

`python manage.py importar_organizaciones --csv ruta/local.csv --reporte ruta/rechazos.csv --dry-run`

El CSV UTF-8 requiere estas columnas, en orden: `nombre,domicilio_legal,territorio,socios_activos,fecha_constitucion,numero_registro_pj,fecha_inscripcion,registro_directorio`. Nombre y territorio resoluble a una delegación existente son obligatorios; los demás datos pueden quedar vacíos, pero se rechazan los valores presentes inválidos. No se crean delegaciones. Las fechas admiten texto ISO extendido `AAAA-MM-DD` o serial Excel válido (los seriales 1 a 59 corrigen el 29/02/1900 inexistente y el 60 se rechaza); los marcadores `S/Inf.` y `SIN INF.` dejan la fecha vacía y cualquier otro texto rechaza la fila. Los nombres duplicados se reportan sin duplicar registros.

`--dry-run` valida y escribe el reporte sin crear organizaciones. Omitirlo realiza la importación. `--csv` usa por defecto `data/organizaciones-comunitarias.csv` y `--reporte`, `data/rechazos-organizaciones.csv`; el reporte contiene fila, organización, columna y motivo. `--reporte` no puede apuntar al mismo archivo que `--csv`: se rechaza con un error antes de leer filas o escribir bytes, también con `--dry-run`, comparando la ruta resuelta, los alias con `..` y los enlaces simbólicos o duros.

Los valores opcionales inválidos no interrumpen la importación: por ejemplo un domicilio de más de 255 caracteres o un conteo de socios fuera del rango entero admitido se reportan en su columna real (`socios_activos` para el detalle derivado) y las filas válidas continúan. El reporte se escribe primero en un archivo temporal de la carpeta destino y se publica con un reemplazo atómico; si el destino no se puede escribir, la importación completa se revierte y el reporte anterior se conserva. Archivo y base no forman una transacción única entre sistemas distintos: si el reemplazo del reporte tiene éxito y la confirmación de la base falla después, el reporte nuevo permanece y la base se revierte. Elegir una ruta de reporte privada que no deba conservarse: el archivo se vuelve a escribir. Coordinar respaldo y autorización antes de importar en una base compartida. No subir CSV municipales ni reportes con datos personales al repositorio. Este corte no incluye datos municipales ni el generador desde Excel.

## Mantenimiento técnico

La clave única persistida es el SHA-256 del nombre normalizado con espacios colapsados y `casefold`; la restricción de base de datos protege inserciones simultáneas. Las mutaciones comprueban de nuevo la cuenta persistida bajo `_identidad_serializada` y bloquean las filas pertinentes. La migración `organizacion.0004_perfil_organizacion_comunitaria` agrega campos opcionales sin clasificar los registros existentes; verifíquela primero en una base aislada. No aplicar en una base compartida sin el proceso de despliegue correspondiente. La migración `organizacion.0007_socios_detalle_comunitaria` agrega `socios_detalle` y también requiere el mismo cuidado. La migración `organizacion.0010_persona_asignaciondirectiva_registroauditoria` agrega personas, asignaciones y auditoría, y copia la directiva anterior sin inventar RUT ni fusionar nombres iguales; la tabla `PersonaDirectiva` se conserva intacta como respaldo.

La migración `organizacion.0011_persona_rut_unico_mysql` reemplaza la restricción condicional del RUT por un índice **UNIQUE ordinario** sobre una columna que admite NULL, porque MySQL no crea índices parciales y la restricción anterior no existía en esa base. No edita `0010` y no toca la tabla `PersonaDirectiva`. Sus pasos, en este orden, son: comprobar duplicados e inválidos antes de cualquier cambio; retirar la restricción condicional; hacer la columna opcional; guardar los RUT válidos en su forma canónica y los vacíos en NULL; y agregar el índice único.

La migración **normaliza el formato** de los RUT válidos ya registrados: `12.345.678-5` pasa a `12345678-5`, la misma forma que usan el formulario, la búsqueda y la reutilización. No cambia la identidad de la persona: conserva su identificador, su organización y todo su historial, y no fusiona registros. La comprobación previa usa esa misma forma canónica, de modo que dos escrituras equivalentes del mismo RUT se detectan antes de crear el índice. Si encuentra una colisión canónica o un valor que no es un RUT válido, la migración se detiene **antes** de modificar el esquema o los datos; corregir o consolidar esos registros es una decisión humana, nunca un borrado ni una fusión automática.

Antes de aplicarla en una base con datos reales:

1. Haga un **respaldo** de la base y confirme que puede restaurarlo.
2. Abra una **ventana sin escrituras** sobre personas y asignaciones: las comprobaciones se hacen antes de los cambios de esquema, pero MySQL no puede deshacer DDL dentro de una transacción y un fallo intermedio dejaría la columna ya opcional y quizá sin el índice único.
3. Ejecute `python manage.py migrate organizacion` y revise la salida. Si aparece el rechazo por duplicados o por un RUT inválido, la migración **no modificó datos**: el aviso nombra solo identificadores internos, nunca RUT ni nombres, porque el valor personal no se repite en los mensajes.

Si el rechazo previo aparece, corrija o consolide esos registros **a mano** y vuelva a ejecutar la migración: en ese caso el rechazo ocurrió antes de cualquier cambio de esquema. La migración no borra ni fusiona personas y no inventa RUT para resolver una colisión.

Si en cambio el comando falla **después** de empezar a cambiar el esquema, no lo reaplique a ciegas: MySQL no garantiza deshacer DDL y el reintento no completa por sí solo un estado parcial. Inspeccione la tabla (`SHOW CREATE TABLE organizacion_persona;`), compruebe si la columna quedó opcional y si el índice existe, y restaure el respaldo validado antes de volver a intentarlo en una ventana sin escrituras.

La reversión (`python manage.py migrate organizacion 0010_persona_asignaciondirectiva_registroauditoria`) es explícita y segura en la misma ventana: convierte los NULL en cadena vacía, restaura la restricción condicional y no borra personas ni vínculos. No restaura el formato original con puntos de un RUT antiguo, porque ese formato no se conserva; el valor canónico sigue siendo válido y no se pierde ningún registro. No revierta si ya hay escrituras nuevas que dependan del índice único.

## Verificación de la unicidad del RUT

Después de aplicar `organizacion.0011_persona_rut_unico_mysql`, además de comprobar que el comando no dio error, verifique el resultado:

1. **Contadores antes y después.** Anote `SELECT COUNT(*) FROM organizacion_persona`, `... FROM organizacion_asignaciondirectiva` y `... FROM organizacion_registroauditoria` antes de migrar. Después deben ser idénticos: la migración solo reescribe el formato del campo `rut`, sin crear ni borrar registros.
2. **Sin cadenas vacías.** `SELECT COUNT(*) FROM organizacion_persona WHERE rut = '';` debe devolver `0`.
3. **Formato canónico.** `SELECT COUNT(*) FROM organizacion_persona WHERE rut LIKE '%.%';` debe devolver `0`: los RUT válidos quedan como `12345678-5` y los ausentes como NULL.
4. **Índice real.** `SHOW INDEX FROM organizacion_persona;` debe mostrar un índice con `Non_unique = 0` sobre la columna `rut`. No alcanza con que la migración no falle: el índice debe existir.
5. **Sin duplicados.** `SELECT rut, COUNT(*) FROM organizacion_persona WHERE rut IS NOT NULL GROUP BY rut HAVING COUNT(*) > 1;` no debe devolver filas.
6. **Varias personas sin RUT.** `SELECT COUNT(*) FROM organizacion_persona WHERE rut IS NULL;` debe coincidir con las personas preservadas que siguen sin RUT, y cada una debe conservar su asignación: `SELECT p.id, a.organizacion_id, a.cargo FROM organizacion_persona p LEFT JOIN organizacion_asignaciondirectiva a ON a.persona_id = p.id WHERE p.rut IS NULL;`.
7. **Comportamiento en la ficha.** Intente registrar una persona con un RUT ya existente: debe ver el aviso «Ya existe una persona con ese RUT.» en el formulario, sin error 500, y los contadores de personas, asignaciones y auditoría no deben cambiar. Repita el alta escribiendo el mismo RUT con puntos: debe **reutilizar** a la persona existente, no crear una segunda identidad. Intente además guardar una persona preservada con el RUT vacío: el formulario debe conservarla sin RUT, y una vez completado el RUT ya no debe poder quedar vacío.

## Importación desde la planilla municipal

Los datos municipales no se versionan en Git. El CSV de origen se genera en local desde el libro municipal con un script que usa solo la biblioteca estándar (sin dependencias nuevas):

```
python scripts/generar_csv_organizaciones.py --xlsx "<ruta del libro municipal>"
```

Escribe `data/organizaciones-comunitarias.csv` con las columnas `nombre`, `domicilio_legal`, `territorio`, `socios_activos`, `fecha_constitucion`, `numero_registro_pj`, `fecha_inscripcion` y `registro_directorio`, e imprime su `sha256`. El archivo usado en la verificación de esta entrega tiene `sha256:10f9635e607680a2d6ffd7e2804a1b9b761e0fad2efdf1dec1f0124ae93ca03c`; compará ese valor con el que imprime el script. El comando de importación no necesita dependencias nuevas y es idempotente:

```
python manage.py importar_organizaciones --csv data/organizaciones-comunitarias.csv --dry-run
```

| Opción | Efecto |
| --- | --- |
| `--csv` | CSV de origen (por defecto `data/organizaciones-comunitarias.csv`). |
| `--reporte` | CSV de rechazos (por defecto `data/rechazos-organizaciones.csv`). |
| `--dry-run` | Valida y escribe el reporte, sin crear registros. |

Cada ejecución escribe el reporte con las columnas `fila`, `organizacion`, `columna` y `motivo`, de modo que ninguna fila se pierde en silencio. Volver a ejecutar no duplica: los registros que ya existen se reportan como `ya existe`.

| Territorio de la planilla | Delegación |
| --- | --- |
| `CIAS` | Las Compañías |
| `CENTRO` | Centro |
| `PAMPA` | La Pampa |
| `RURAL` | Rural |
| `ANTENA` | La Antena |
| `AV DEL MAR` | Avenida del Mar |
| `ALFALFARES` | Rechazado: no existe la delegación. |
| *(vacío)* | Rechazado: territorio vacío. |

Solo `nombre` y `territorio` son obligatorios; el resto de campos vacíos se guardan en blanco como en el mantenedor. Un valor presente pero inválido sí rechaza la fila: socios sin número, fecha no convertible o fecha fuera del rango 1900-01-01 a hoy. Los marcadores conocidos de la planilla (`S/Inf.` y `SIN INF.`, con o sin punto) se consideran ausencia de dato y quedan en blanco; cualquier otro texto en una columna de fecha rechaza la fila. Las fechas llegan como serial Excel y se convierten a fecha real. SOCIOS ACTIVOS conserva el número y el texto original en `socios_detalle` (por ejemplo `6 CLUBES`).
