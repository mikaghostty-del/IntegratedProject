# Organizaciones comunitarias — clasificación por categorías y directiva

Reemplaza el `tipo` de lista fija por un **catálogo de categorías en base de datos** y agrega la
**directiva** de cada organización (personas con cargo y contacto) administrada dentro de la ficha.

Alcance acordado: categorías mantenibles + obligatoriedad solo en altas nuevas + cargos fijos sin
vigencia + directiva dentro de la ficha. No incluye histórico de directivas, importación de
contactos desde la planilla ni mantenedor separado de personas.

## Specs

**S1 — Categorías como catálogo en base de datos.**
Modelo propio con nombre único normalizado y estado activo/inactivo, mantenible desde la app:
crear, renombrar y activar/desactivar sin desplegar. Reemplaza la lista fija de `tipo`.

**S2 — Datos existentes conservados.**
La migración crea el catálogo con las siete categorías actuales (Adulto mayor, Deportiva, Centro de
madres, Cultural, Juvenil, Comité, Otra funcional) y asigna categoría a las organizaciones que ya
tenían `tipo`. Las que no tenían quedan sin categoría (2.683 en la base de verificación).

**S3 — Obligatoria solo para altas nuevas, textual:** «Obligatoria solo para altas nuevas».
El formulario exige categoría al crear; al editar un registro que ya existe sin categoría se puede
guardar igual, para poder completar el resto de los datos.

**S4 — Filtro y visibilidad.**
El listado filtra por categoría y además por **Sin clasificar**, muestra la categoría de cada fila y
la ficha dice «Sin clasificar» cuando no tiene.

**S5 — Directiva con cargos fijos, textual:** «Cargos fijos sin vigencia».
Personas de la organización con cargo de una lista cerrada (Presidente, Vicepresidente, Secretario,
Tesorero, Director), **una por cargo por organización**, con nombre y contacto: al menos un canal
entre teléfono y email.

**S6 — Directiva dentro de la ficha, textual:** «Dentro de la ficha».
Agregar, editar y quitar personas desde la ficha, con los mismos permisos que la organización:
Administrador y Coordinador sobre todo el catálogo; Delegado y Funcionario solo sobre las
organizaciones de su delegación.

**S7 — Sin histórico.**
Cambiar la persona de un cargo la sobrescribe o se quita; no hay fechas ni versiones anteriores.

## Tasks

| ID | Specs | Trabajo | Ruta | Commit |
|---|---|---|---|---|
| T1 | S1-S4 | Modelo `CategoriaOrganizacion`, FK `categoria`, migración con seed y mapeo, formulario, filtro, listado y ficha | inline | `d9478e9` |
| T2 | S1 | Mantenedor de categorías: lista, alta, edición, activar/desactivar, URLs y navegación | inline | `8fb0cad` |
| T3 | S3,S4 | (absorbida por T1: el contrato nuevo exigía tocar modelo, formulario, vista y plantillas en el mismo corte) | inline | `d9478e9` |
| T4 | S5 | Modelo `PersonaDirectiva` con cargo, nombre y contacto, más migración y validaciones | inline | `4909412` |
| T5 | S6 | Alta, edición y baja de personas desde la ficha con control de permisos | inline | `4909412` |
| T6 | S1-S7 | Verificación: pruebas, migración sobre base aislada con 2.683 registros y recorrido en navegador | inline | `6b77d4e` |

## Log

**L1 — Pedido original del usuario, textual:**
> resolvamos el punto 3 quiero las organizaciones comunitarias pertenescan a una clasificacion o categorias, despues el sistema debe poder registrar a las personas q pertenecen con su contacto por ejemplo presidente, secretario y tesorero, entre otros.

**L2 — Decisiones del usuario en esta sesión, textuales:**
- Modelado: «Catálogo en base de datos».
- Obligatoriedad: «Obligatoria solo para altas nuevas».
- Directiva: «Cargos fijos sin vigencia».
- Ubicación: «Dentro de la ficha».

**L3 — Evidencia de la implementación previa (exploración read-only):**
`OrganizacionComunitaria.tipo` es un `CharField` con `choices` y `blank=True` en
`organizacion/models.py:96-101`; solo lo usan el formulario (`formularios_comunitarias.py:8`), el
filtro y la fila del listado (`templates/organizacion/comunitaria_list.html:11,17`) y la ficha
(`comunitaria_detail.html:11`). No hay lógica que dependa de él. `CatalogoIdentidad`
(`models.py:43`) define el patrón de catálogo (nombre normalizado, `full_clean` al guardar) y
`Delegacion`/`Cargo` agregan el estado activo y su CRUD por vistas basadas en clase
(`organizacion/urls.py:23-27`). No existe ningún concepto de directiva ni de personas de la
organización en el repositorio.

**L4 — Categorías implementadas (S1-S4).**
`CategoriaOrganizacion` sobre `CatalogoIdentidad` con `clave_nombre` única, descripción y estado activo.
La migración `0008` crea el catálogo, siembra las siete categorías y mapea el `tipo` anterior antes de
eliminarlo; verificada sobre una copia de la base real: 2.684 organizaciones conservadas, 7 categorías
sembradas y la única fila que tenía `tipo` quedó en su categoría. Formulario con categoría obligatoria
solo en altas, filtro con «Sin clasificar», y listado y ficha mostrando la categoría. Se adaptaron las
pruebas existentes al contrato nuevo (129 en verde).

**L5 — Mantenedor de categorías (S1).**
Listado con búsqueda y filtro por estado, alta, edición y activar/desactivar sin borrar, con el mismo
guardia de permisos que el resto de catálogos (`AdministradorOrganizacionMixin`), enlace en la
navegación del Administrador y mensaje único ante nombre duplicado. `manage.py test organizacion`:
**134 pruebas en verde**.

**L6 — Directiva implementada (S5-S7).**
`PersonaDirectiva` con cargo de lista cerrada (Presidente, Vicepresidente, Secretario, Tesorero,
Director), nombre obligatorio, teléfono y email opcionales pero con la regla de al menos un canal de
contacto, y restricción de unicidad por organización y cargo. Administración dentro de la ficha:
tabla con las personas ordenadas por jerarquía de cargo, alta con formulario en la misma ficha,
edición en página propia y baja con confirmación; quitar es POST, nunca GET. Los permisos son los
mismos de la organización (Administrador y Coordinador sobre todo; Delegado y Funcionario solo en su
delegación, con 403 en las ajenas). Migración `0009_personas_directiva`. `manage.py test organizacion`:
**141 pruebas en verde**, sin drift de migraciones.

**L7 — Verificación (S1-S7) y un defecto real encontrado en el navegador.**
- Migración sobre una copia de la base real (2.684 organizaciones): 7 categorías sembradas, registros
  conservados, 2.683 sin clasificar y la única fila con `tipo` anterior mapeada a su categoría.
- Navegador real, base aislada: mantenedor de categorías (7 sembradas, alta con descripción, nombre
  duplicado con un solo mensaje, activar/desactivar), filtro `sin_clasificar` con «Mostrando 1–50 de
  2683», filtro por categoría (Cultural → 2, Deportiva → mensaje de vacío), alta de organización con
  `categoria` obligatoria, y directiva completa: alta de Presidente y Tesorero, orden por jerarquía,
  rechazo sin contacto («Indique al menos un contacto: teléfono o email.»), edición y baja.
- **Defecto encontrado y corregido:** el botón «Quitar» de la directiva apuntaba a un diálogo con id
  vacío (`conf-`) porque `'directiva-'|add:persona.pk` falla al sumar texto con número, así que la
  confirmación nunca se abría. Corregido con `{% with pk_texto=persona.pk|stringformat:'s' %}` y
  fijado con una prueba que exige que cada disparador coincida con el id de su diálogo.
- Suite completa: **955 pruebas OK**; `manage.py test organizacion`: **142 pruebas OK**; sin drift de
  migraciones.

**L8 — Review nativo: estado y un falso positivo verificado.**
- Candidato completo del feature (24 archivos, 1.012 líneas): la transacción agotó su presupuesto
  agregado (`operation_timeout` en STATUS, `retry_safe: false`). La revisión viable es por cortes.
- Incluir el documento del feature en el diff de un corte produjo **dos BLOCKER falsos** («no existe
  PersonaDirectiva», «no existe el mantenedor de categorías»): el reviewer comparaba las seis tareas
  del documento contra un corte que solo traía la primera. Se corrigió cortando **desde el commit de
  documentación en adelante**, de modo que el documento no viaje en el diff.
- Corte de categorías núcleo (308 líneas, lente `risk`): **aprobado** y autoridad quemada
  (`review-13bee15c2a67e267`).
- Corte del mantenedor (274 líneas, lente `reliability`, `review-d4f63aac1e039754`): el refutador
  sostuvo un BLOCKER que afirma que `CategoriaDeleteView`/`CategoriaActivarView` son código muerto
  porque `DeleteView` borra el objeto y nunca llama a `form_valid`. **Es falso en Django 6.1**: la MRO
  es `DeleteView → SingleObjectTemplateResponseMixin → TemplateResponseMixin → BaseDeleteView →
  DeletionMixin → FormMixin`, y `BaseDeleteView.post` construye un formulario y llama a `form_valid`,
  así que `DeletionMixin.delete` no corre. Comprobado en vivo sobre la base aislada: POST a
  `/desactivar/` responde 302, la categoría **sigue existiendo** y queda `activa=False`. Es el mismo
  patrón que ya usan Cargo y Delegación en el proyecto. Decisión del usuario: documentar y seguir, sin
  cambiar código que funciona para satisfacer un hallazgo incorrecto.

**L9 — Review por cortes: resultados y correcciones aplicadas.**
- Para poder revisar la directiva sin reescribir la rama del feature, se partió su commit en dos
  cortes sobre una rama de revisión aparte (`review/directiva-split`): modelo + migración, y vistas +
  plantillas. El contenido es idéntico al de la rama del feature.
- Cortes **aprobados** con autoridad quemada: categorías núcleo (308 líneas, `risk`), modelo de
  directiva (117 líneas, `risk`), vistas de directiva (209 líneas, `risk`).
- Correcciones surgidas del review, aplicadas en la rama del feature (`820a1b9`): la edición de una
  persona de la directiva no tomaba el bloqueo de identidad ni el de fila que sí usaban el alta y la
  baja, así que un cambio concurrente podía colarse entre la comprobación y el guardado. Ahora las
  tres rutas de escritura usan `_identidad_serializada` y `bloqueo=True`. Se agregó la prueba que
  faltaba: un Funcionario no puede ver ni modificar la directiva de una organización ajena (403 en
  GET de edición, POST de edición y baja).
- Cortes que quedaron sin veredicto, por límites del entorno y no del código:
  - Mantenedor de categorías: bloqueado por un falso positivo ya documentado (`DeleteView`).
  - Correcciones: `operation_timeout` en la transacción, con `retry_safe: false`. Ese mismo error
    apareció antes con un candidato de 336 líneas y con uno de 97, así que es presupuesto del servicio
    nativo y no tamaño del corte.
- Estado de verificación tras las correcciones: `manage.py test organizacion` **142 pruebas OK**.

**L10 — Review cerrado en todos los cortes.**
- Aprobados con autoridad quemada: categorías núcleo (`risk`), modelo de directiva (`risk`), vistas de
  directiva (`risk`, con el aviso de autorización que se convirtió en la corrección `820a1b9`),
  correcciones (`reliability`, `review-cc03f9035b3e1593`) y mantenedor de categorías (`reliability`,
  `review-20e0593d9c406f50`).
- Para cerrar el mantenedor se reemplazó el `DeleteView` con `form_valid` por un `CategoriaEstadoMixin`
  con **POST explícito** que nunca borra (`992ea06`), y se agregó la prueba que fija que desactivar
  conserva la categoría y solo cambia su estado. Así el comportamiento deja de depender de cómo
  resuelve Django el `form_valid` de `DeleteView`, que era el motivo del hallazgo discutido.
- Aprendizaje operativo: los `operation_timeout` son intermitentes y no dependen del tamaño — el mismo
  corte de 97 líneas falló dos veces y aprobó al tercer intento. Reintentar el mismo binding tras un
  timeout funcionó; re-cortar no era la solución.
- Verificación final: `manage.py test organizacion` **143 pruebas OK**, árbol limpio, sin drift de
  migraciones, base compartida intacta. Sin push ni PR.
- Verificación final completa: `manage.py test` sobre todo el proyecto **957 pruebas OK** (exit 0), sin
  drift de migraciones y con `manage.py check` limpio. Servidor de revisión apagado y sin trabajos en
  segundo plano.

**L11 — Revisión de UI en navegador: tres defectos reales y su corrección.**
El usuario reportó que un menú aparecía arriba del encabezado. La revisión en navegador (escritorio 1428 px
y móvil 390 px) encontró tres causas distintas, todas corregidas en `51a883f`:
1. **La tarjeta de la directiva estaba dentro de `{% block extra_head %}`**, así que se renderizaba en el
   `<head>`, el navegador la subía al inicio del `body` y empujaba el `nav` a media página. Ahora vive al
   final de `{% block content %}`. Una prueba estructural fija que queda dentro de `<main>`.
2. **El menú no colapsaba**: `.nav` es un flex con `flex-wrap` y en 390 px desplegaba los 15 enlaces,
   ocupando 421 px de alto. Se agregó un botón «Menú» (visible bajo 900 px) con `nav.js`, y cerrado el
   encabezado queda en **109 px** con una sola fila; abierto muestra enlaces y acciones de cuenta.
3. **La tabla de la directiva se comprimía** en cinco columnas de ~70 px en móvil. Ahora reutiliza
   `comunitarias-tabla` / `comunitarias-fila` y se apila con etiquetas (celdas de 324 px, encabezado oculto).
- Además se corrigió una prueba de permisos que había quedado **fuera de su clase** (columna 0) y por eso
  nunca se ejecutaba.
- Verificación en navegador: escritorio nav 115 px, 13 enlaces, sin toggle ni desborde; móvil cerrado
  109 px, abierto 834 px, sin desborde horizontal en lista ni ficha.
- Cuarto ajuste: el mantenedor de categorías tampoco se apilaba en móvil (4 columnas en 348 px) porque no
  cargaba `comunitarias.css`; ahora la carga y sus filas se apilan con etiquetas (celdas de 324 px).

**L12 — Review del corte de UI.**
- Corte `dc5e457..ce5e177` (143 líneas, lentes `readability` y `reliability`,
  `review-e5bc2348ea504ca1`): reviewers y refutador corrieron y encontraron un **CRITICAL real**: con
  JavaScript deshabilitado el menú móvil no se podía abrir. Corregido en `ce5e177` con un checkbox y su
  label (CSS puro, sin `nav.js`), verificado en navegador: cerrado 99 px, abierto 823 px, y el cambio se
  puede provocar desde el DOM sin ejecutar script. Prueba estructural nueva que exige el mecanismo sin
  JavaScript.
- La validación dirigida volvió a ser rechazada por la fachada (defecto documentado en
  `docs/problemas-entorno-desarrollo.md`, entrada 15), así que el lineage queda en
  `correction_required` con la corrección aplicada y probada.
- Durante la verificación se detectó que la suite completa rompía con el cambio de assets (contrato de
  versión única y breakpoint canónico); se corrigió en `c9421a0` unificando las cuatro versiones y
  evaluando el breakpoint canónico sobre `agenda.css`, que es su dueño. Suite completa: **959 OK**;
  `organizacion` + `agenda`: **276 OK**.
