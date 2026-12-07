# Organizaciones comunitarias — registro real desde la base JJVV

Cierra el mantenedor mínimo de `organizacion/comunitarias*` sobre una fuente real de 2.709 organizaciones (`base datos JJVV sin verificar.xlsx`, hoja `juntas de vecinos`).
Alcance acordado: **F0** (importación) + **F1** (mantenedor escalable) + **F2** (ficha de detalle). No incluye contactos/directiva, auditoría, Django admin ni rediseño de permisos.

## Specs

**S1 — Fuente de importación versionada.**
El comando lee un CSV generado en local, `data/organizaciones-comunitarias.csv`, que **no se versiona** en Git (decisión L11). Se regenera desde el libro municipal con `scripts/generar_csv_organizaciones.py`, que usa solo la biblioteca estándar (`openpyxl` no entra a `requirements.txt`). El CSV verificado en T5 tiene `sha256:10f9635e607680a2d6ffd7e2804a1b9b761e0fad2efdf1dec1f0124ae93ca03c`. Reproducible por cualquier colega que tenga la planilla:

```
python manage.py importar_organizaciones --csv data/organizaciones-comunitarias.csv --dry-run
```

Idempotente: re-ejecutar no duplica registros ya importados.

**S2 — Regla del usuario, textual:** «si los datos estan incompletos no los registres».
Campos **requeridos** (decisión L7): `nombre` y `territorio` resolviendo a una `Delegacion` existente. Toda fila que falle esos requisitos se rechaza y **no** se crea. `domicilio_legal`, `socios_activos`, `fecha_constitucion`, `numero_registro_pj`, `fecha_inscripcion` y `registro_directorio` vacíos se guardan en blanco/NULL como en el mantenedor actual. Un valor **presente pero inválido** (fecha no convertible o fuera de rango, socios sin número) sí rechaza la fila.

**S3 — Reporte de rechazos versionado.**
Cada ejecución escribe `data/rechazos-organizaciones.csv` con las columnas `fila,organizacion,columna,motivo`. Ninguna fila se pierde en silencio.

**S4 — Socios activos con detalle.**
Nuevo campo `socios_detalle = models.CharField(max_length=100, blank=True)`. Mapeo:
`"6 CLUBES"` → `socios_activos=6`, `socios_detalle="6 CLUBES"`.
`"15"` → `socios_activos=15`, `socios_detalle=""`.

**S5 — Mapa de territorios (sin cambios de catálogo).**

| Excel | Delegación destino |
|---|---|
| `CIAS` | Las Compañías |
| `CENTRO` | Centro |
| `PAMPA` | La Pampa |
| `RURAL` | Rural |
| `ANTENA` | La Antena |
| `AV DEL MAR` | Avenida del Mar |
| `ALFALFARES` | **rechazada** (no se crea la delegación) |
| *(vacío)* | **rechazada** |

**S6 — Fechas.**
`FECHA CONSTIT.` y `FECHA INSCRIPC EN REG.` llegan como serial Excel y deben convertirse a fecha real. Fuera de rango razonable → rechazo reportado, nunca importación.

**S7 — Registros de personalidad jurídica como texto.**
`numero_registro_pj` y `registro_directorio` conservan el valor original (`"3786 PEND"`, `"2992 3524"`, `"352-BIS"`). Nombre duplicado: la segunda ocurrencia se rechaza, porque `clave_nombre` es único.

**S8 — Mantenedor paginado y buscable.**
50 registros por página. Búsqueda por `nombre`, `numero_registro_pj` y `registro_directorio`. Filtros existentes (estado, delegación) más `tipo`.

**S9 — Ficha con URL propia.**
`comunitarias/<pk>/` con todos los campos y las acciones editar / activar / desactivar. La lista deja de usar el `<details>` inline como ficha.

## Tasks

| ID | Specs | Trabajo | Ruta | Commit |
|---|---|---|---|---|
| T1 | S4 | Campo `socios_detalle` + migración `0007` | inline | `73e74f3` |
| T2 | S1,S2,S3,S5,S6,S7 | CSV versionado + comando `importar_organizaciones` con `--dry-run`, mapa de territorios, conversión de fechas, reporte de rechazos | inline | `2983980` + `fc74f7b` (datos) |
| T3 | S8 | Paginación 50/pág + búsqueda por N° P.J. y REG. DIR. + filtro `tipo` | inline | `438911d` |
| T4 | S9 | Vista y template de ficha + URL `comunitarias/<pk>/` | inline | `3f0b088` |
| T5 | S1-S9 | Verificación integral contra los 2.709 registros y la suite completa (931 tests) | inline | L10 |

## Log

**L1 — Pedido original del usuario, textual:**
> quiero que copletemos el feature de organizaciones comunitarias tenemeos un excel como base de datos de las diferentes organizaciones, primero revisa la implementacion actual en el proyecto, la cual es solo un mantenedor muy simple, ademas de planificar la implementacion real con la nueva base de datos

**L2 — Regla de datos, textual:**
> si los datos estan incompletos no los registres

**L3 — Decisiones de producto tomadas en esta sesión:**
- SOCIOS ACTIVOS: «Número + campo de detalle».
- Territorio: rechazar lo no resoluble; además dejar reporte de rechazos versionado. Sin cambios de catálogo.
- Alcance: F0 + F1 + F2.
- Origen del import: CSV versionado en el repo.

**L4 — Evidencia del perfilado del Excel (`base datos JJVV sin verificar.xlsx`):**
2.709 registros, 8 columnas, 1 hoja `juntas de vecinos`. Territorios: CIAS 883, CENTRO 474, PAMPA 462, RURAL 423, ANTENA 321, AV DEL MAR 122, ALFALFARES 2, vacío 22.
Vacíos: domicilio 381, socios 6, fecha_const 5, registro_directorio 56. No numéricos: socios 7 (`6 CLUBES`…), N° P.J. 3 (`3786 PEND`, `2992 3524`, `352-BIS`). Duplicado de nombre: 1 (`CLUB DEPORTIVO PEDRO AGUIRRE CERDA`). Fechas: constit 1900-02-03 → 2026-08-25; inscripción 1899-12-31 → 2027-07-30.

**L5 — Evidencia de la implementación actual (exploración read-only):**
Modelo `OrganizacionComunitaria` en `organizacion/models.py:90-129`; FK `delegacion` obligatoria con `PROTECT` (`:93`); unicidad por `clave_nombre` (`:92`, `:113-116`). CRUD en `organizacion/vistas_comunitarias.py`, URLs `organizacion/urls.py:19-23`, función-based, sin paginación (`:32` `.all()`), sin vista de detalle. Sin import (`openpyxl|xlsx|csv` → 0 resultados en el repo). `OrganizacionComunitaria` no está registrada en `organizacion/admin.py`. Delegaciones existentes: 6, definidas en `agenda/management/commands/crear_usuarios_demo.py:40`.

**L6 — T1 implementado (campo `socios_detalle`).**
RED: `organizacion.tests.test_comunitarias_perfil.PerfilComunitarioTests.test_socios_detalle_se_guarda_junto_al_numero`
falló con `AttributeError: 'OrganizacionComunitaria' object has no attribute 'socios_detalle'` (1 test, 0.068 s).
GREEN tras agregar el campo al modelo (`organizacion/models.py:103`) y al formulario
(`organizacion/formularios_comunitarias.py:8-9`) y generar `organizacion/migrations/0007_socios_detalle_comunitaria.py`:
`test_comunitarias_perfil` + `test_comunitarias_migracion` + `test_comunitarias` = **30 tests OK** (3.877 s);
`manage.py check` sin issues; `makemigrations --check --dry-run` → `No changes detected`.
Commit del corte: `73e74f3` (rama `feat/organizaciones-comunitarias-registro`, creada desde `main`).
Sin `migrate` sobre la base compartida (la migración solo existe como archivo; las pruebas usan la base de test en memoria).

**L7 — Decisión del usuario sobre «dato requerido» (S2), textual:**
> opción 2: «Mínimo: nombre + territorio obligatorios»

Con esa regla, domicilio, socios, fechas e identificadores vacíos se guardan en blanco/NULL como en el mantenedor; un valor presente pero inválido sí rechaza la fila.

**L8 — Decisiones de implementación de T2 y evidencia real.**
- `S/Inf.` (y variantes `s/inf`, `SIN INF.`) en las columnas de fecha: la planilla las usa como «no hay dato», así que se guardan en blanco y no rechazan la fila. Un valor con dígitos que no convierte, o fuera de `1900-01-01..hoy`, sí rechaza. Si se prefiere rechazar esos 108 registros, es un cambio de una condición en `resolver_fecha`.
- Rango de fechas razonable: `1900-01-01` a la fecha de ejecución.
- `--reporte` es una opción adicional al CSV de rechazos de S3 para poder probar sin escribir en `data/`; el valor por defecto es `data/rechazos-organizaciones.csv`.
- El CSV fuente se generó con un script de un solo uso leyendo el xlsx con `zipfile` + `xml.etree` de la biblioteca estándar (sin `openpyxl`, conforme a S1). Las fechas quedan como serial Excel y las filas tal cual, con solo `strip` de espacios en los extremos.
- RED: `organizacion.tests.test_importar_organizaciones` = 7 tests, 7 errores (`Unknown command: 'importar_organizaciones'`). GREEN: 7 tests OK.
- Contra el CSV real (base en memoria, `DJANGO_DB_NAME=:memory:`, sin tocar la base compartida): **2.709 filas → 2.682 creadas, 27 rechazos**: 22 territorio vacío, 2 `ALFALFARES`, 2 fecha de inscripción fuera de rango (`1899-12-31`, `2027-07-30`), 1 nombre duplicado (`CLUB DEPORTIVO PEDRO AGUIRRE CERDA`, fila 1322). Claves distintas = filas creadas (sin duplicados). `socios_detalle` no vacío en 7 registros; `3786 PEND`, `2992 3524` y `352-BIS` conservados como texto. Re-importar: 0 creadas.
- La migración `0007` y el import **no** se aplicaron a la base compartida: la importación real queda para T5 con coordinación explícita.
- Slice: `2983980` (comando + tests + docs, 316 líneas) y `fc74f7b` (CSV generado, 2.710 líneas de datos, sin lógica). El archivo `data/rechazos-organizaciones.csv` se genera en la importación real (T5), no se versiona todavía.

**L9 — T3 y T4 implementados.**
- T3 (S8): RED de `organizacion.tests.test_comunitarias_paginacion` (3 tests, 3 fallos: sin paginación, sin búsqueda por identificadores, sin filtro `tipo`). GREEN tras `Paginator(..., 50)` con `param="page"`, `Q(nombre|numero_registro_pj|registro_directorio__icontains)`, filtro `tipo` desde las `choices` del modelo (sin la opción vacía) y el paginador compartido `{% paginador %}`. Se ajustó una aserción existente en `test_comunitarias_movil` (`'Cultural'` count 2 → 3) porque el selector de tipo agrega una ocurrencia: cambio esperado por el nuevo filtro, no una regresión.
- T4 (S9): RED de `organizacion.tests.test_comunitarias_ficha` (3 fallos: ficha inexistente, campos, enlace). GREEN con la vista `detalle`, la URL `comunitarias/<int:pk>/` (`name='comunitaria_detail'`), `templates/organizacion/comunitaria_detail.html` y el reemplazo del `<details>` inline por un enlace **Ver ficha**. Se actualizaron tres aserciones existentes que buscaban los campos opcionales en el listado (`test_comunitarias_perfil` ×2, `test_comunitarias_movil` ×1): ahora consultan la ficha, que es el contrato nuevo de S9.
- `python manage.py test organizacion` → **117 tests OK**; `check` limpio; `makemigrations --check --dry-run` → `No changes detected`.

**L10 — T5: verificación integral con los 2.709 registros reales.**
- Base aislada en archivo (`.venv/t5.sqlite3`, ignorado por Git; nunca la base compartida): `migrate` completo (incluye `0007`), las 6 delegaciones reales y `importar_organizaciones` sobre el CSV versionado → **2.682 organizaciones**, 27 rechazos en `.venv/t5-rechazos.csv`, idéntico al conteo en memoria de T2.
- Servidor `runserver 127.0.0.1:8765 --noreload` sobre esa base y navegador real (`ego-browser`, espacio 2, cerrado después del recorrido):
  - Listado: **50 filas**, paginador `Mostrando 1–50 de 2.682 organizaciones`, 54 páginas, sin desborde horizontal.
  - Búsqueda `3786 PEND`: **1 resultado** (`COMITE DE VIVIENDA RENACER CERES`), página `Mostrando 1–1 de 1`.
  - Ficha `/organizacion/comunitarias/1481/`: Delegación Las Compañías, Estado Activa, Tipo Sin clasificar, domicilio `MOJITAS ORIENTE N°2828`, `Socios activos: 43`, `Fecha constit.: 16/11/2024`, `Nº REG. P.J.: 3786 PEND`, `Fecha inscripc en reg.: 09/01/2025`, `REG. DIR. Nº: 9437`; acciones Editar y Desactivar visibles como Administrador.
  - Última página (`?page=54`): **32 filas**, `Mostrando 2.651–2.682 de 2.682`, sin desborde.
  - A 390 px: sin desborde, celdas apiladas de 324 px y fila de 237 px, con el enlace **Ver ficha** dentro de la primera celda.

- Suite completa sobre el HEAD de la rama: **931 tests OK**, `exit=0`, 240.602 s (`.venv/suite-t5.log`). `manage.py check` sin issues y `makemigrations --check --dry-run` → `No changes detected`.
- Límites honestos: no se aplicó la migración `0007` ni la importación a la base compartida; no hubo `push`, PR ni merge. El reporte `data/rechazos-organizaciones.csv` se genera en la importación real, no está versionado.

**L11 — Decisión del usuario sobre el CSV de datos, textual:**
> Sacar el CSV de Git

Consecuencia: `data/organizaciones-comunitarias.csv` sale del índice y queda ignorado en `.gitignore`; se regenera con `scripts/generar_csv_organizaciones.py`, que reproduce exactamente el archivo usado en la verificación (`sha256:10f9635e...`, comprobado en esta sesión). S1 reescrita en consecuencia. El libro municipal no se versiona, así que un colega necesita la planilla para regenerar los datos. Historia de Git: el blob sigue en el commit `fc74f7b`, pero el árbol de `HEAD` ya no lo contiene, por lo que no forma parte del candidato de review.

**L12 — Review nativo: presupuesto y bloqueo de autenticación.**
- Primer `review.start` sobre el diff completo (16 archivos, 3.382 líneas con el CSV) terminó en `lens_context_budget_exceeded`: no se creó autoridad. Continuación ejecutada: aplicar L11 (sacar el CSV de Git con `scripts/generar_csv_organizaciones.py`) y volver a inspeccionar.
- Segundo `review.start` sobre el candidato reducido (17 archivos, 801 líneas, tier `medium`) creó `review-b16c4c016c1fc06e`, estado `reviewing`, 3 lentes (`resilience`, `readability`, `reliability`), presupuesto de corrección 200.
- El grupo de reviewers previó 3 corridas por relay del host y la corrida autorizada falló en transporte: `Reviewer completion failed for review-resilience: Your authentication token has expired.` Cero reviewers preparados y cero enviados; `mutation_outcome: none`. STATUS posterior sigue `reviewing` en la misma revisión (`sha256:794cb6fd…`) y reofrece los tres slots: nada quedó quemado ni aprobado.
- Bloqueo real: hay que refrescar el token de autenticación del proveedor en el shell antes de reintentar el mismo binding. Sin ese refresco el reintento falla igual. La entrega sigue pendiente de revisión nativa y de la decisión del usuario.

**L13 — Review por slices: cierre parcial y correcciones.**
- Aprobados y con autoridad quemada: T1 (`review-8923f88e0a85190d`), T3 (`review-4cb4e55edcf7026e`), T4
  (`review-49584776a870f9fc`, aprobado al segundo intento tras un `reviewer-empty-output`).
- T2 importador (`review-36aabddc8f9062bb`): tres rondas de hallazgos. Corregidos y en la rama:
  marcadores de fecha acotados a `S/Inf.`/`SIN INF.` (`1dc2bc9`), savepoint por fila ante
  `IntegrityError` (mismo commit), guarda cuando la clave de identidad no se puede calcular
  (`f9f6f63`) y conversión correcta del serial de Excel de 1900 (`4a5d096`). El falso positivo
  recurrente sobre `clave_nombre` viene de que el slice no incluye `organizacion/models.py`.
- La validación dirigida del proveedor no se puede enviar por la fachada (defecto documentado en
  `docs/problemas-entorno-desarrollo.md`, entrada 13), así que el lineage queda en
  `correction_required` sin veredicto final.
- Corte de datos: el borrado del CSV excede el presupuesto de lentes; el generador queda revisado solo
  por evidencia funcional (regenera el archivo con el mismo `sha256`).
- Verificación tras las correcciones: `test_importar_organizaciones` **11 OK**; importación real
  **2.683 creadas / 26 rechazos**; `manage.py test organizacion` 119 OK antes del último fix.
