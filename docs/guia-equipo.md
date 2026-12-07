# Guía del equipo: SGR

SGR organiza actividades, evidencias y cumplimiento por delegación, cargo y período.
Para instalar y arrancar en Windows, siga el [README](../README.md).
Esta guía describe lo implementado; no es una configuración de producción.

## Recorrido recomendado

1. Administrador: cree delegaciones y cargos en Organización y luego usuarios.
2. Administrador: cree y abra un período en Indicadores.
3. Delegado: configure la pauta de su delegación por cargo y período.
4. Delegado: asigne actividades; Funcionario: registre o entregue evidencia.
5. Delegado: apruebe o rechace; Funcionario: corrija los rechazos.
6. Consulte resultados en Agenda; cierre el período cuando corresponda.

## Módulos y alcance real

| Aplicación | Responsabilidad y operaciones |
|---|---|
| Cuentas | Acceso, recuperación, contraseña propia y CRUD de usuarios. |
| Organización | Crear, listar y editar delegaciones/cargos; activar y desactivar, sin borrado físico. |
| Indicadores | Crear/abrir/cerrar períodos; crear ítems y ajustar pesos/objetivos de metas mediante pautas; asignaciones trimestrales por funcionario. No hay CRUD completo de metas. |
| Actividades | Registrar/asignar, entregar/corregir evidencia, validar y consultar historiales. No hay edición ni eliminación general de actividades. |
| Agenda | Paneles y consultas de cumplimiento; no tiene CRUD ni escribe datos del dominio. |

En Cuentas, desactivar (`is_active`) conserva referencias; eliminar borra físicamente
solo si las reglas y referencias lo permiten. Una cuenta protegida debe desactivarse.
Organización conserva registros aunque sus vistas se llamen `DeleteView`.

## Roles y navegación

| Rol | Inicio operativo | Alcance |
|---|---|---|
| Funcionario | `/agenda/perfil/` | Actividades y evidencias propias. Requiere delegación y cargo. |
| Delegado | `/agenda/delegado/` | Equipo, pautas y validación de su delegación. Requiere delegación. |
| Coordinador | `/agenda/delegaciones/` | Consulta global agregada; no administra usuarios ni valida evidencias. |
| Administrador | `/agenda/administrador/` | Usuarios, catálogos, períodos y consultas globales. |

El acceso usa correo y contraseña. Sin destino `next`, login lleva a `/agenda/`,
que redirige al panel del rol. `/cuentas/inicio/` es un enlace histórico: responde
302 hacia `/agenda/` para una cuenta activa con rol válido.

Cada vista verifica autorización: ocultar enlaces no concede ni reemplaza permisos.
`is_staff`/`is_superuser` no sustituyen el rol del producto; el cargo tampoco da permisos.
Administrador y Coordinador pueden trabajar sin catálogos asignados.
Las asignaciones nuevas requieren catálogos activos; el Delegado asigna únicamente a
funcionarios activos de su delegación, con ítem/cargo compatibles y período abierto.
Cada funcionario tiene además su propia asignación trimestral (cantidad exigida y
ponderación) sobre las fechas del período; su cumplimiento usa solo sus registros
aprobados compatibles y los resúmenes de cargos y delegaciones promedian esos
resultados individuales. Sin asignación propia, el aporte es cero.
Una desactivación conserva historia; no equivale a borrar actividades anteriores.

## URLs implementadas

Todas las rutas llevan barra final. `pk`, `uid` y `token` son marcadores, no valores
literales (`uid` corresponde a `uidb64` en Django). Cada fila cubre una ruta nombrada.
**Formulario** = GET muestra y POST procesa. **POST** = mutación sin acceso por GET.
**Lectura** = consulta sin escritura; en Actividades no todas imponen GET (ver nota).
Los formularios POST requieren CSRF; use las pantallas, no enlaces para modificar datos.

### Entrada pública y administración técnica

| URL | Operación | Acceso |
|---|---|---|
| `/` | Lectura: portada | Público |
| `/admin/` | Sitio administrativo de Django | Personal autorizado por Django; no reemplaza pantallas del producto |

### Cuentas

| URL | Operación | Acceso |
|---|---|---|
| `/login/` | Formulario de acceso | Público |
| `/cuentas/recuperar/` | Formulario de solicitud por correo | Público |
| `/cuentas/recuperar/enviado/` | Lectura: aviso de envío | Público |
| `/cuentas/recuperar/uid/token/` | Formulario de nueva contraseña | Enlace de recuperación válido |
| `/cuentas/recuperacion-completa/` | Lectura: confirmación | Público |
| `/cuentas/inicio/` | Redirección histórica | Cuenta activa, rol válido |
| `/cuentas/mi-cuenta/` | GET: datos propios y formulario de contraseña | Autenticado |
| `/cuentas/mi-cuenta/contrasena/` | POST: cambiar contraseña propia | Autenticado |
| `/cuentas/salir/` | POST: cerrar sesión | Sesión actual |
| `/cuentas/usuarios/` | GET: listado, búsqueda `q` y `page` | Administrador |
| `/cuentas/usuarios/nuevo/` | Formulario: crear usuario | Administrador |
| `/cuentas/usuarios/pk/editar/` | Formulario: editar, incluida activación/desactivación | Administrador |
| `/cuentas/usuarios/pk/eliminar/` | GET confirma; POST elimina físicamente si se permite | Administrador |

La recuperación no revela si el correo existe. El enlace vence según
`PASSWORD_RESET_TIMEOUT` (3600 segundos); no publique enlaces ni correos de recuperación.

### Organización

| URL | Operación | Acceso |
|---|---|---|
| `/organizacion/delegaciones/` | Lectura: listar | Administrador |
| `/organizacion/nueva-delegacion/` | Formulario: crear | Administrador |
| `/organizacion/editar-delegacion/pk/` | Formulario: editar nombre | Administrador |
| `/organizacion/desactivar-delegacion/pk/` | POST: desactivar | Administrador |
| `/organizacion/activar-delegacion/pk/` | POST: activar | Administrador |
| `/organizacion/cargos/` | Lectura: listar | Administrador |
| `/organizacion/nuevo-cargo/` | Formulario: crear | Administrador |
| `/organizacion/editar-cargo/pk/` | Formulario: editar nombre/descripción | Administrador |
| `/organizacion/desactivar-cargo/pk/` | POST: desactivar | Administrador |
| `/organizacion/activar-cargo/pk/` | POST: activar | Administrador |

### Indicadores

| URL | Operación | Acceso |
|---|---|---|
| `/indicadores/pautas/` | GET selecciona cargo/período; POST guarda pauta | Delegado de delegación activa |
| `/indicadores/periodos/` | GET lista; POST crea, abre o cierra | Administrador |

La pauta pertenece a la delegación del actor, no a una delegación enviada por el cliente.
No elimina metas históricas ni renombra ítems existentes. El período cerrado bloquea
pautas, registro/asignación, entrega inicial y validación; las consultas siguen disponibles.

### Actividades

| URL | Operación | Acceso |
|---|---|---|
| `/actividades/asignar/` | Formulario: asignar | Delegado |
| `/actividades/pk/entregar/` | Formulario: entrega inicial de actividad asignada | Funcionario dueño, sin evidencia previa |
| `/actividades/mis/` | Lectura: actividades propias; filtro parcial `codigo` | Funcionario |
| `/actividades/nueva/` | Formulario: registrar actividad con foto | Funcionario |
| `/actividades/evidencia/pk/corregir/` | Formulario: reenviar foto rechazada | Funcionario dueño |
| `/actividades/evidencia/pk/archivo/` | Lectura: archivo protegido | Dueño o Delegado de su delegación |
| `/actividades/validacion/` | Lectura: cola pendiente | Delegado |
| `/actividades/validacion/pk/` | GET muestra; POST aprueba/rechaza | Delegado de la delegación |
| `/actividades/historial/` | Lectura: decisiones; filtros `codigo` parcial, `periodo`, `cargo`, `item`, `funcionario`, `resultado` | Delegado de la delegación |
| `/actividades/cambios/` | GET: cambios; filtros `codigo`, `accion` | Funcionario propio / Delegado de la delegación |
| `/actividades/pk/historial/` | GET: trazabilidad de una actividad | Funcionario propio / Delegado de la delegación |

Las lecturas `mis`, `archivo`, `validacion/` e `historial/` no restringen
explícitamente el método a GET; eso no las convierte en operaciones de escritura.
El rechazo exige motivo. Corregir vuelve a revisión; no borra decisiones anteriores.
Las fotos no tienen una URL pública de medios: se sirven mediante la vista protegida.

### Agenda

Todas estas vistas exigen GET y una cuenta activa con un rol permitido.

| URL | Consulta | Acceso |
|---|---|---|
| `/agenda/` | Redirección al inicio por rol | Los cuatro roles |
| `/agenda/perfil/` | Cumplimiento propio | Funcionario |
| `/agenda/delegado/` | Equipo y conteos de su delegación | Delegado |
| `/agenda/delegado/funcionario/pk/` | Detalle de funcionario de su delegación | Delegado |
| `/agenda/delegaciones/` | Resumen global | Coordinador, Administrador |
| `/agenda/delegaciones/pk/` | Resumen de delegación | Coordinador, Administrador |
| `/agenda/administrador/` | Accesos administrativos | Administrador |
| `/agenda/tubo/` | Seguimiento según alcance; filtro parcial `codigo` y filtros de período/ítem/estado/funcionario | Los cuatro roles; globales ven agregados |

### Buscar una actividad en su contexto

- **Funcionario:** abra Mis actividades e ingrese el código completo o un fragmento en «Código de la actividad».
  Conserva acceso a foto, corrección, entrega e historial según el estado.
- **Delegado:** abra Agenda, seleccione primero el período y filtre por código.
  «Revisar» abre la evidencia de su delegación; un período cerrado permite consultar,
  pero no aprobar ni rechazar. En Historial de validaciones, el código conserva todas
  las decisiones anteriores, paginadas de a 20.
- **Coordinador y Administrador:** el mismo filtro en Agenda devuelve únicamente
  conteos y grupos agregados, nunca datos personales, detalles de actividades ni fotos.

Los tres buscadores usan GET y buscan cualquier fragmento del código: prefijo, parte
intermedia o terminación. También aceptan el código completo; quitan espacios al
inicio/final y convierten a mayúsculas. No recortan la consulta. Por ejemplo, puede
buscar `ACT-`, el año o los últimos dígitos. El alcance por rol no cambia.
Un código vacío conserva la consulta habitual; un código inexistente o fuera de alcance
muestra el mismo resultado vacío. Agenda conserva los demás filtros al buscar y el código
al cambiar de período. En Agenda, «Limpiar filtros» mantiene el período y quita código y página;
«Limpiar búsqueda» en las otras listas vuelve al listado sin filtros ni página anterior.
La paginación conserva los filtros activos.

En **Historial de validaciones**, puede combinar el código parcial con período de actividad,
cargo del ítem, ítem, funcionario y resultado. Las opciones de ítem muestran **nombre — cargo · ID**:
el identificador permite distinguir incluso dos ítems con igual nombre en el mismo cargo.
El filtro `cargo` usa el cargo asociado al ítem, no el cargo actual del funcionario.
No se renombran los ítems guardados ni sus etiquetas en otras pantallas. El período usa la fecha de la actividad, no la fecha de la
decisión, e incluye períodos cerrados. Sin selección se muestra todo el historial de su
delegación. Cargos, ítems y funcionarios se ofrecen solo cuando tienen registros en ese historial.
«Resultado» filtra la decisión guardada (**aprobada/rechazada**), aunque el estado actual
de la evidencia haya cambiado; no hay una decisión «pendiente». Se conservan las selecciones
y los filtros al paginar de a 20. En esta pantalla, «Limpiar filtros» elimina todas las
selecciones y la página. Una selección inválida responde 400 con el formulario de errores
y sin registros; nunca vuelve silenciosamente al listado completo.

La antigua ruta `/actividades/buscar/` fue retirada (404); no hay un menú independiente.
Historial de cambios (`/actividades/cambios/`) mantiene su búsqueda **parcial** por código
junto con el filtro por acción; no se convirtió en búsqueda exacta.

## Dónde modificar y cómo colaborar

| Pieza | Ubicación |
|---|---|
| Rutas | `config/urls.py` incluye cada `<app>/urls.py`. |
| Datos y reglas | `<app>/models.py`; migraciones en `<app>/migrations/`. |
| Formularios | `cuentas/`, `actividades/`, `indicadores/`: `formularios.py`; Organización usa vistas genéricas. |
| Pantallas y permisos | `<app>/views.py`, módulos `permisos.py`; historial en `actividades/vistas_historial.py`. |
| Consultas | `actividades/`, `indicadores/`, `agenda/`: `selectores.py`. |
| Escrituras | `cuentas/`, `actividades/`, `indicadores/`: `servicios.py`; Organización también usa métodos de modelo. |
| Presentación | `templates/<app>/`, `templates/includes/`; Agenda: `presentacion.py` y `cumplimiento.py`. |
| Pruebas | `cuentas/tests/`, `actividades/tests/`; otras apps: `tests.py` y `test_*.py`. |

1. Acuerden módulo y cambio; revisen rutas, permisos y servicio existente antes de escribir.
2. Agreguen una prueba del comportamiento y de rechazo por rol/alcance; luego implementen.
3. Ejecuten pruebas de la app: `.venv/Scripts/python.exe manage.py test cuentas`
   (reemplacen `cuentas` por `organizacion`, `indicadores`, `actividades` o `agenda`).
4. Revisen el diff, documenten URLs cambiadas y compartan comando y resultado reales.

## Configuración segura de desarrollo

- No se cargan archivos `.env` automáticamente: configure variables del proceso.
- Use `DJANGO_SECRET_KEY` privada y estable; sin ella, DEBUG genera una clave efímera
  que invalida continuidad de sesiones entre procesos. Con DEBUG desactivado es obligatoria.
- `DJANGO_DEBUG` solo se activa con `1`; `DJANGO_ALLOWED_HOSTS` separa hosts por comas.
- Cada integrante debe usar una base separada mediante `DJANGO_DB_NAME`.
  La predeterminada es `db_equipo_demo.sqlite3`; `db.sqlite3` anterior está protegida.
  No ejecuten migraciones ni comandos demo sobre una base compartida o con datos reales.
  `crear_usuarios_demo` crea también la asignación personal de cada Funcionario demo y se
  niega a correr sobre una base que ya tenga asignaciones personales ajenas a la demo.
- Correo: `DJANGO_MAIL_MODE=console` por defecto; los mensajes aparecen en consola.
  Para SMTP: `DJANGO_MAIL_MODE=smtp`, `DJANGO_SMTP_HOST`, `DJANGO_SMTP_PORT`,
  `DJANGO_SMTP_USER`, `DJANGO_SMTP_PASSWORD` y `DJANGO_FROM_EMAIL` (remitente).
  SMTP exige usuario/contraseña; usa TLS, puerto predeterminado 587 y timeout de 10 s.
- No suban claves, bases, fotos ni datos personales. Estas opciones no preparan producción.
