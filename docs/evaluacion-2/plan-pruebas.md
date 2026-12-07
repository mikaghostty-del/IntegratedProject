# Plan de pruebas — Evaluación 2

Dos casos prioritarios por aplicación; los demás se registran solo en las matrices. El plan anterior declara recuperar la estructura del **Formato de Plan de Pruebas Unitarias.docx**; la plantilla docente original no está disponible para cotejo y su conformidad exacta queda sin confirmar. El formato académico incluye cobertura integrada, identificada explícitamente: una prueba HTTP no es una unidad aislada.

La revisión se integra en el [informe](informe.md), la [matriz de veinte dimensiones](matriz-cumplimiento.md) y la [arquitectura 4+1](arquitectura.md). El informe propone responsables por ficha a partir de los propietarios originales de módulos; su asignación requiere confirmación del equipo y no acredita ejecución humana.

## Identificación, objetivo y alcance

| Campo | Detalle |
|---|---|
| Proyecto / versión | SGR — Sistema de Gestión de Resultados / 1.0. |
| Evaluación | Evaluación 2 — Proyecto Integrado. |
| Fecha del plan / responsable / equipo | Por completar por el equipo. |
| Objetivo | Documentar reglas críticas de acceso, catálogos, pautas, actividades y consulta de cumplimiento mediante pruebas automatizadas existentes. |
| Alcance | Cuentas, Organización, Indicadores, Actividades y Agenda; diez fichas detalladas y cinco matrices de métodos. |
| Entorno | Automatizado local: Python 3.12.8, Django 6.1.2 y SQLite en memoria. Datos ficticios y archivos temporales de las fixtures. |
| Clasificación | Pura: `SimpleTestCase`, sin BD. Modelo/ORM: reglas de modelo con BD. Integración HTTP: cliente Django, vistas, sesión y BD; sin navegador. |
| Preparación | [README](../../README.md) y [guía del equipo](../guia-equipo.md). |

Resultados de ejecución automatizada del 20/10/2026, sin atribuir ejecución a una persona. El resultado esperado describe las aserciones del método. Los subtests son variantes de un método, no métodos contados por separado. Las referencias de código en Observaciones permiten comprobar alcance y clasificación. Las etiquetas y enlaces reubicados identifican los módulos actuales; la reubicación no constituye una nueva ejecución y no modifica los resultados históricos.

## Fichas — Cuentas

### CP-LOGIN-001

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-LOGIN-001 |
| Módulo | Cuentas — integración HTTP. |
| Unidad a probar | `cuentas.views.VistaDeAcceso` y `cuentas.formularios.FormularioDeAcceso.clean_username`. |
| Nombre de la prueba | Autenticación con correo normalizado. |
| Objetivo | Comprobar acceso con espacios y mayúsculas en el correo. |
| Precondiciones | Fixture: Ana Pérez, Coordinador activo, correo `ana@example.com`; cliente sin autenticar. |
| Datos de entrada | `username="  ANA@EXAMPLE.COM  "`; contraseña ficticia `Faro!Bruma-73_Cauce`. |
| Pasos | 1. Crear fixture. 2. Enviar POST a `/login/`. 3. Comprobar redirección y sesión. |
| Resultado esperado | HTTP 302 hacia `/agenda/`, sin seguir el destino; `_auth_user_id` de sesión igual al PK del usuario convertido a texto. |
| Resultado obtenido | OK: 302 a `/agenda/`; sesión con PK esperado. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `cuentas.tests.test_acceso.AccesoBasicoTests.test_correo_normalizado_autentica_y_redirige_al_inicio`. El nombre histórico no cambia el destino actual: no es `/cuentas/inicio/`. |

### CP-CUENTAS-002

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-CUENTAS-002 |
| Módulo | Cuentas — integración HTTP. |
| Unidad a probar | `cuentas.views.solo_administrador`, `usuarios_list`, `usuario_crear`, `usuario_editar` y `usuario_eliminar`. |
| Nombre de la prueba | Denegar CRUD a otros roles incluso con ID inexistente. |
| Objetivo | Comprobar que falsificar el rol en sesión no concede acceso administrativo. |
| Precondiciones | Fixture con delegación, cargo, administrador y usuario objetivo; crear y autenticar sucesivamente Coordinador, Delegado y Funcionario. |
| Datos de entrada | Sesión con `rol=Administrador`; GET y POST de lista, creación, edición y eliminación; ID `999999` en edición/eliminación. |
| Pasos | 1. Autenticar cada rol. 2. Alterar el rol de sesión. 3. Recorrer las cuatro operaciones con ambos métodos y comprobar respuestas. |
| Resultado esperado | HTTP 403 en todas las combinaciones. |
| Resultado obtenido | OK: 403 en todas las combinaciones comprobadas. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_otros_roles_reciben_403_incluso_con_objeto_inexistente`. Este método solo comprueba 403; no compara la BD antes/después. |

## Fichas — Organización

### CP-ORG-001

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-ORG-001 |
| Módulo | Organización — integración HTTP. |
| Unidad a probar | `organizacion.views.AdministradorOrganizacionMixin` aplicado a las vistas de delegaciones y cargos. |
| Nombre de la prueba | Rechazar roles no administrativos y administrador inactivo. |
| Objetivo | Verificar autorización y ausencia de cambios en los registros comparados. |
| Precondiciones | Delegación Norte, cargo Analista y administrador de fixture; crear usuarios de cada rol con esos catálogos. |
| Datos de entrada | Coordinador, Delegado y Funcionario activos; Administrador inactivo. GET/POST con `nombre=Intrusión` a list/create/update/delete/activar de ambos catálogos. |
| Pasos | 1. Forzar login de cada usuario. 2. Capturar delegaciones, cargos y usuarios. 3. Recorrer diez rutas por ambos métodos. 4. Comparar respuestas e instantánea tras cada petición. |
| Resultado esperado | HTTP 403 para los tres roles activos y 302 para el administrador inactivo; delegaciones, cargos y usuarios iguales a la instantánea. |
| Resultado obtenido | OK: 403 activos ajenos; 302 inactivo; instantáneas iguales. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_all_routes_reject_other_roles_and_inactive_admin`. |

### CP-ORG-002

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-ORG-002 |
| Módulo | Organización — integración HTTP. |
| Unidad a probar | `organizacion.views.DelegacionCreateView`, `DelegacionUpdateView`, `DelegacionDeleteView`, `DelegacionActivarView` y sus equivalentes `CargoCreateView`, `CargoUpdateView`, `CargoDeleteView`, `CargoActivarView`. |
| Nombre de la prueba | Crear duplicados, editar y cambiar estado de catálogos. |
| Objetivo | Comprobar nombres recortados, duplicados permitidos y rechazo del nombre vacío. |
| Precondiciones | Administrador autenticado; delegación Norte y cargo Analista. |
| Datos de entrada | Dos altas por catálogo con 150 letras `N` rodeadas por dos espacios, estado activo y `descripcion=Detalle`; edición con `"  Editado  "` y `descripcion=Nuevo`; alta inválida con `nombre=" "`. |
| Pasos | 1. Crear dos registros por catálogo. 2. Editar el primero. 3. Desactivar y activar por POST. 4. Capturar instantánea y enviar nombre vacío. |
| Resultado esperado | Altas redirigen al listado y existen dos nombres de 150 letras `N`; edición responde 302 y guarda `Editado`; desactivar/activar responde 302 y deja estado falso/verdadero. Nombre vacío: HTTP 200, error en `nombre` e instantánea de delegaciones, cargos y usuarios sin cambios. |
| Resultado obtenido | OK: Nombres recortados, duplicados, estados y rechazo vacío comprobados. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_admin_crud_preserves_names_duplicates_and_references`. No afirma persistencia de descripción ni preservación de FK de usuarios asignados: esta fixture no tiene usuarios referenciando los catálogos modificados. |

## Fichas — Indicadores

### CP-IND-001

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-IND-001 |
| Módulo | Indicadores — integración HTTP. |
| Unidad a probar | `indicadores.views.pautas` (guardado mediante `indicadores.servicios.guardar_pauta`). |
| Nombre de la prueba | Crear pauta y redistribuir pesos/objetivos. |
| Objetivo | Comprobar el resultado persistido al actualizar metas de la pauta. |
| Precondiciones | Delegado autenticado de Centro; cargo Inspector; período Actual abierto del 01-01-2026 al 30-06-2026. |
| Datos de entrada | `accion=guardar`, cargo/período de fixture, dos filas (`TOTAL_FORMS=2`, `INITIAL_FORMS=0`): Visitas peso 40 objetivo 2 e Informes peso 60 objetivo 3. Segunda petición con IDs de metas creadas, pesos 70/30 y objetivo de Visitas 9. |
| Pasos | 1. POST a `indicadores:pautas`. 2. Obtener metas ordenadas por PK e incorporar sus IDs. 3. POST de redistribución. 4. Consultar pesos y objetivos por PK. |
| Resultado esperado | Ambas peticiones responden 302; pares persistidos `(peso, objetivo)` iguales a `[(70, 9), (30, 3)]`. |
| Resultado obtenido | OK: Dos respuestas 302; metas finales `[(70, 9), (30, 3)]`. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `indicadores.tests.test_gestion.GestionTests.test_crear_y_redistribuir`. |

### CP-IND-002

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-IND-002 |
| Módulo | Indicadores — integración HTTP. |
| Unidad a probar | `indicadores.views.pautas`, `SeleccionPauta`, `FilasMetas` de `indicadores.formularios` y guardado de pauta. |
| Nombre de la prueba | Rechazo atómico de pauta inválida. |
| Objetivo | Comprobar errores sin alteración de las seis tablas comparadas. |
| Precondiciones | Misma fixture y datos base de CP-IND-001, antes de crear metas. |
| Datos de entrada | Una modificación por intento: peso de fila 0 `0`, `101`, `1.5` o `30`; objetivo `0`; nombre `" "`, 61 letras `x` o `INFORMES`; período `999`; cargo `999`; acción `borrar`; meta de fila 0 `999`; campo adicional delegación `999`. |
| Pasos | 1. Copiar datos base por variante. 2. Capturar estado. 3. POST a `indicadores:pautas`. 4. Comprobar respuesta y comparar estado. |
| Resultado esperado | Cada intento responde HTTP 400 y contiene `No se guardó`; Item, MetaItem, Periodo, Actividad, Evidencia y Validacion quedan iguales a su instantánea ordenada por PK. |
| Resultado obtenido | OK: Variantes: 400, mensaje esperado y seis tablas sin cambios. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `indicadores.tests.test_gestion.GestionTests.test_invalidos_atomicos`. El peso 30 deja la suma en 90; `INFORMES` duplica el nombre de la segunda fila sin distinguir mayúsculas. |

## Fichas — Actividades

### CP-ACT-001

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-ACT-001 |
| Módulo | Actividades — prueba pura (`SimpleTestCase`, sin BD). |
| Unidad a probar | `actividades.validadores.validar_archivo_evidencia`. |
| Nombre de la prueba | Rechazar extensiones no permitidas. |
| Objetivo | Verificar rechazo de nombres fuera de los formatos aceptados. |
| Precondiciones | Objetos simulados `SimpleNamespace` con atributos `name` y `size`; no se suben archivos reales. |
| Datos de entrada | `a.gif`, `a.exe`, `a.pdf`, `a`, `a.png.exe`; tamaño 100 bytes en todos los casos. |
| Pasos | 1. Construir cada objeto. 2. Invocar el validador. 3. Comprobar excepción. |
| Resultado esperado | `ValidationError` para cada nombre. |
| Resultado obtenido | OK: Cinco nombres rechazados con `ValidationError`. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `actividades.tests.test_validadores.ValidarArchivoEvidencia.test_rechaza_formatos_no_permitidos`. No comprueba contenido binario, mensaje de error ni límite de tamaño. |

### CP-ACT-002

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-ACT-002 |
| Módulo | Actividades — modelo/ORM (`TestCase`, con BD; sin HTTP). |
| Unidad a probar | `actividades.models.Actividad.clean` y `Actividad.save`. |
| Nombre de la prueba | Rechazar ítem de otro cargo o delegación. |
| Objetivo | Comprobar compatibilidad entre funcionario e ítem. |
| Precondiciones | Funcionario de Delegación A (demo), Cargo demo; período Trimestre demo abierto del 01-10-2026 al 31-12-2026. |
| Datos de entrada | Por separado: ítem Informes de Otro cargo demo en Delegación A; ítem Visitas B de Cargo demo en Delegación B. Fecha 15-10-2026; descripción `Atención a un vecino (dato ficticio)`, acción `Derivación a DIDECO`, contacto `Vecino Demo`, teléfono `+56912345678`. |
| Pasos | 1. Preparar fixture `BaseActividades`. 2. Intentar crear actividad con cada ítem mediante `Actividad.objects.create`. 3. Revisar excepción y campo. |
| Resultado esperado | Cada intento lanza `ValidationError` con clave `item` en `message_dict`. |
| Resultado obtenido | OK: Ambos ítems rechazados con error en `item`. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `actividades.tests.test_actividad.CrearActividad.test_rechaza_item_de_otro_cargo_o_de_otra_delegacion`. Fixture/helper: `actividades/tests/base.py`; el método no compara persistencia ni contadores. |

## Fichas — Agenda

### CP-AGE-001

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-AGE-001 |
| Módulo | Agenda — prueba pura (`SimpleTestCase`, sin BD). |
| Unidad a probar | `agenda.cumplimiento`: `porcentaje_item`, `ponderado_item`, `redondear`, `meta_individual`, `promedio` y `nivel`. |
| Nombre de la prueba | Ejemplos y límites del cálculo de cumplimiento. |
| Objetivo | Comprobar aritmética, topes y umbrales de clasificación. |
| Precondiciones | Funciones importadas; valores decimales para umbrales. |
| Datos de entrada | Avance/meta 214/270, peso 25; 400/270; 1/0; objetivo/personas 270/2; listas vacía y `[20,80]`; niveles 79.5, 59.5 y 59.4. |
| Pasos | 1. Calcular porcentaje y ponderado. 2. Evaluar topes, meta individual y promedios. 3. Comprobar niveles. |
| Resultado esperado | 214/270 redondea a 79 y ponderado a dos decimales es 19.81; 400/270 da 100; 1/0 da 0; meta individual 135; promedio vacío 0 y de `[20,80]` 50; niveles respectivos `verde`, `ambar`, `rojo`. |
| Resultado obtenido | OK: Valores numéricos y tres niveles coinciden. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `agenda.tests.test_portal.CalculoTests.test_ejemplos_y_limites_del_origen`. |

### CP-AGE-002

| Campo | Detalle |
|---|---|
| ID Caso de Prueba | CP-AGE-002 |
| Módulo | Agenda — integración HTTP. |
| Unidad a probar | `agenda.views`: `inicio`, `perfil`, `dashboard`, `funcionario_detalle`, `delegaciones`, `delegacion_detalle`, `panel_admin` y `tubo`. |
| Nombre de la prueba | Matriz de roles y rechazo de escritura por POST. |
| Objetivo | Comprobar acceso directo por rol y ausencia de cambios en el dominio comparado. |
| Precondiciones | Fixture `PortalTests` basada en `BaseActividades`: cuatro roles, funcionario par y ajeno, dos delegaciones, metas, actividades propias/de colega/ajenas con evidencia y actividad sin marcar para agenda. |
| Datos de entrada | GET y POST (`objetivo=999`) de los cuatro roles a ocho rutas: perfil, delegado, detalle de funcionario par, delegaciones, detalle de delegación propia, administrador, tubo e inicio. |
| Pasos | 1. Capturar estado del dominio. 2. Autenticar cada rol. 3. Recorrer rutas por GET y POST. 4. Comparar estado al final. |
| Resultado esperado | GET permitido: 200, excepto inicio `/agenda/` que da 302. Perfil solo Funcionario; delegado y detalle de funcionario solo Delegado; delegaciones y su detalle Coordinador/Administrador; administrador solo Administrador; tubo e inicio los cuatro roles. GET no permitido: 403. POST: 405 si el rol tiene acceso, 403 en caso contrario. Estado final de Actividad, Evidencia, Validacion, Item, MetaItem y Periodo igual al inicial. |
| Resultado obtenido | OK: Matriz GET/POST conforme; seis tablas sin cambios. |
| Estado | Aprobado |
| Responsable | Por completar por el equipo. |
| Fecha ejecución | 20/10/2026 |
| Observaciones | `agenda.tests.test_portal.PortalTests.test_matriz_roles_directos_y_post_no_escribe`. Los IDs de detalle se obtienen de la fixture; no son valores fijos. La comparación no incluye todas las tablas del sistema. |

## Evidencia común de ejecución

**Alcance histórico:** las fichas, conteos por aplicación y JSON siguientes corresponden a los 442 métodos del 20/10/2026, no a cobertura final. El coordinador comunica una instantánea posterior de preparación EC2/bootstrap: job-36, salida 0, 449 pruebas en 177,993 s, incluidas cuatro CLI; ejecutor agente automatizado. La configuración corregida anterior tuvo 445 pruebas aprobadas. La instantánea de 449 precede a una corrección separada del preflight detectada por verificación independiente; no valida esa corrección. No se reemplaza ni amplía artificialmente el JSON histórico. No hay build AWS, pruebas MySQL reales, TLS desplegado ni demostración CRUD en navegador. Véanse los límites y pendientes en el informe.

| Dato | Registro |
|---|---|
| Evidencia | [Resultados por método](resultados-pruebas.json). |
| Ejecutor / captura | Agente automatizado; Django `DiscoverRunner` con callbacks por método (`test.id()`). |
| Inicio / fin | 20/10/2026, 21:52:03–21:55:18 (UTC−03:00). |
| Resultado | 442 métodos aprobados; 0 fallos, 0 errores, 0 omitidos; salida 0. Sin incidencias de comprobación del sistema. |
| Duración del runner | 194.652 s; distinta del intervalo entre marcas de captura. |
| Autor / equipo / responsable humano | Por completar por el equipo. La asignación pendiente no es un fallo de prueba. |

Las expectativas breves resumen el propósito del método, no requisitos externos. `Equipo (pendiente)` significa responsable humano sin asignar. Cada etiqueta completa enlaza al método fuente; las diez filas con ID de ficha remiten al detalle anterior. Los demás métodos se documentan únicamente como filas.

## Matriz resumen — Cuentas

243 métodos; todos aprobados.

| ID | Módulo | Caso de prueba | Responsable | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| CP-CUE-001 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_banderas_tecnicas_no_reemplazan_rol_persistido`](../../cuentas/tests/test_acceso.py#L159) | Equipo (pendiente) | Banderas técnicas no reemplazan rol persistido | OK | Aprobado |
| CP-CUE-002 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_clave_con_espacios_no_autentica_clave_sin_espacios`](../../cuentas/tests/test_acceso.py#L76) | Equipo (pendiente) | Clave con espacios no autentica clave sin espacios | OK | Aprobado |
| CP-CUE-003 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_contrasena_con_espacios_conserva_valor_exacto`](../../cuentas/tests/test_acceso.py#L69) | Equipo (pendiente) | Contraseña con espacios conserva valor exacto | OK | Aprobado |
| CP-LOGIN-001 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_correo_normalizado_autentica_y_redirige_al_inicio`](../../cuentas/tests/test_acceso.py#L64) | Equipo (pendiente) | Cumplir CP-LOGIN-001 (ver ficha) | OK | Aprobado |
| CP-CUE-004 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_csrf_login_real_rechaza_sin_token_y_admite_token`](../../cuentas/tests/test_acceso.py#L213) | Equipo (pendiente) | Csrf login real rechaza sin token y admite token | OK | Aprobado |
| CP-CUE-005 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_csrf_salida_real_y_formulario_de_navegacion`](../../cuentas/tests/test_acceso.py#L235) | Equipo (pendiente) | Csrf salida real y formulario de navegacion | OK | Aprobado |
| CP-CUE-006 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_cuatro_roles_redirigen_a_agenda_y_renderizan_su_tablero`](../../cuentas/tests/test_acceso.py#L121) | Equipo (pendiente) | Cuatro roles redirigen a agenda y renderizan su tablero | OK | Aprobado |
| CP-CUE-007 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_errores_genericos_no_distinguen_cuenta_inactiva_o_desconocida`](../../cuentas/tests/test_acceso.py#L82) | Equipo (pendiente) | Errores genericos no distinguen cuenta inactiva o desconocida | OK | Aprobado |
| CP-CUE-008 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_errores_obligatorios_localizados_y_accesibles`](../../cuentas/tests/test_acceso.py#L105) | Equipo (pendiente) | Errores obligatorios localizados y accesibles | OK | Aprobado |
| CP-CUE-009 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_etiquetas_autocompletado_y_clave_sin_recorte`](../../cuentas/tests/test_acceso.py#L53) | Equipo (pendiente) | Etiquetas autocompletado y clave sin recorte | OK | Aprobado |
| CP-CUE-010 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_https_no_redirige_a_http_del_mismo_host`](../../cuentas/tests/test_acceso.py#L191) | Equipo (pendiente) | Https no redirige a http del mismo host | OK | Aprobado |
| CP-CUE-011 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_inicio_anonimo_exige_login_con_next`](../../cuentas/tests/test_acceso.py#L115) | Equipo (pendiente) | Inicio anónimo exige login con next | OK | Aprobado |
| CP-CUE-012 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_inicio_compatible_no_acepta_next_externo`](../../cuentas/tests/test_acceso.py#L179) | Equipo (pendiente) | Inicio compatible no acepta next externo | OK | Aprobado |
| CP-CUE-013 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_login_rota_sesion_anonima_y_conserva_dato_inocuo`](../../cuentas/tests/test_acceso.py#L198) | Equipo (pendiente) | Login rota sesión anonima y conserva dato inocuo | OK | Aprobado |
| CP-CUE-014 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_login_usa_vista_y_formulario_de_django`](../../cuentas/tests/test_acceso.py#L45) | Equipo (pendiente) | Login usa vista y formulario de django | OK | Aprobado |
| CP-CUE-015 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_next_externo_o_esquema_inseguro_rechazado`](../../cuentas/tests/test_acceso.py#L184) | Equipo (pendiente) | Next externo o esquema inseguro rechazado | OK | Aprobado |
| CP-CUE-016 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_next_local_permitido`](../../cuentas/tests/test_acceso.py#L170) | Equipo (pendiente) | Next local permitido | OK | Aprobado |
| CP-CUE-017 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_next_operativo_local_permitido`](../../cuentas/tests/test_acceso.py#L174) | Equipo (pendiente) | Next operativo local permitido | OK | Aprobado |
| CP-CUE-018 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_reingreso_del_mismo_usuario_tambien_rota_sesion`](../../cuentas/tests/test_acceso.py#L207) | Equipo (pendiente) | Reingreso del mismo usuario también rota sesión | OK | Aprobado |
| CP-CUE-019 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_rol_falsificado_en_sesion_no_cambia_menu_ni_persona`](../../cuentas/tests/test_acceso.py#L146) | Equipo (pendiente) | Rol falsificado en sesión no cambia menu ni persona | OK | Aprobado |
| CP-CUE-020 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_rutas_nombradas_de_inicio_y_salida`](../../cuentas/tests/test_acceso.py#L36) | Equipo (pendiente) | Rutas nombradas de inicio y salida | OK | Aprobado |
| CP-CUE-021 | Cuentas | [`cuentas.tests.test_acceso.AccesoBasicoTests.test_salida_get_no_cierra_y_post_vacia_toda_la_sesion`](../../cuentas/tests/test_acceso.py#L223) | Equipo (pendiente) | Salida get no cierra y post vacia toda la sesión | OK | Aprobado |
| CP-CUE-022 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.AsignacionesUsuarioTests.test_cache_y_retiro_opcional`](../../cuentas/tests/test_asignaciones_inactivas.py#L37) | Equipo (pendiente) | Cache y retiro opcional | OK | Aprobado |
| CP-CUE-023 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.AsignacionesUsuarioTests.test_catalogos`](../../cuentas/tests/test_asignaciones_inactivas.py#L55) | Equipo (pendiente) | Rechaza nuevas relaciones inactivas; conserva relación histórica y versión; admite reasignación tras activar. | OK | Aprobado |
| CP-CUE-024 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.AsignacionesUsuarioTests.test_opciones_y_rechazo_formulario`](../../cuentas/tests/test_asignaciones_inactivas.py#L18) | Equipo (pendiente) | Opciones y rechazo formulario | OK | Aprobado |
| CP-CUE-025 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.FronterasAsignacionesUsuarioTests.test_historicas_conservan_login_perfil_y_cambio_de_clave`](../../cuentas/tests/test_asignaciones_inactivas.py#L156) | Equipo (pendiente) | Historicas conservan login perfil y cambio de clave | OK | Aprobado |
| CP-CUE-026 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.FronterasAsignacionesUsuarioTests.test_http_y_servicios_rechazan_altas_y_reasignaciones_sin_mutar`](../../cuentas/tests/test_asignaciones_inactivas.py#L114) | Equipo (pendiente) | Http y servicios rechazan altas y reasignaciones sin mutar | OK | Aprobado |
| CP-CUE-027 | Cuentas | [`cuentas.tests.test_asignaciones_inactivas.FronterasAsignacionesUsuarioTests.test_password_parcial_ignora_fk_inactiva_no_escrita`](../../cuentas/tests/test_asignaciones_inactivas.py#L189) | Equipo (pendiente) | Password parcial ignora fk inactiva no escrita | OK | Aprobado |
| CP-CUE-028 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_base_anterior_sigue_protegida`](../../cuentas/tests/test_config_base.py#L66) | Equipo (pendiente) | Base anterior sigue protegida | OK | Aprobado |
| CP-CUE-029 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_base_del_equipo_predeterminada`](../../cuentas/tests/test_config_base.py#L38) | Equipo (pendiente) | Base del equipo predeterminada | OK | Aprobado |
| CP-CUE-030 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_configuracion_regional_chilena`](../../cuentas/tests/test_config_base.py#L20) | Equipo (pendiente) | LANGUAGE_CODE=es-cl, TIME_ZONE=America/Santiago, USE_I18N y USE_TZ verdaderos. | OK | Aprobado |
| CP-CUE-031 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_entorno_prevalece_y_conserva_rutas_y_memoria`](../../cuentas/tests/test_config_base.py#L46) | Equipo (pendiente) | Entorno prevalece y conserva rutas y memoria | OK | Aprobado |
| CP-CUE-032 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_nombre_vacio_se_rechaza`](../../cuentas/tests/test_config_base.py#L59) | Equipo (pendiente) | Nombre vacío se rechaza | OK | Aprobado |
| CP-CUE-033 | Cuentas | [`cuentas.tests.test_config_base.ConfiguracionBaseTests.test_zona_santiago_convierte_fechas_con_zona_en_verano_e_invierno`](../../cuentas/tests/test_config_base.py#L27) | Equipo (pendiente) | Zona santiago convierte fechas con zona en verano e invierno | OK | Aprobado |
| CP-CUE-034 | Cuentas | [`cuentas.tests.test_config_correo.ConfiguracionCorreoTests.test_consola_sigue_siendo_el_valor_predeterminado`](../../cuentas/tests/test_config_correo.py#L16) | Equipo (pendiente) | Consola sigue siendo el valor predeterminado | OK | Aprobado |
| CP-CUE-035 | Cuentas | [`cuentas.tests.test_config_correo.ConfiguracionCorreoTests.test_smtp_gmail_y_cambio_de_cuenta_por_entorno`](../../cuentas/tests/test_config_correo.py#L23) | Equipo (pendiente) | Smtp gmail y cambio de cuenta por entorno | OK | Aprobado |
| CP-CUE-036 | Cuentas | [`cuentas.tests.test_config_correo.ConfiguracionCorreoTests.test_smtp_sin_credenciales_o_modo_invalido_no_inicia`](../../cuentas/tests/test_config_correo.py#L33) | Equipo (pendiente) | Smtp sin credenciales o modo inválido no inicia | OK | Aprobado |
| CP-CUE-037 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_cada_campo_del_estado_detecta_mutaciones`](../../cuentas/tests/test_contratos.py#L49) | Equipo (pendiente) | Cada campo del estado detecta mutaciones | OK | Aprobado |
| CP-CUE-038 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_campos_y_orden_del_contrato`](../../cuentas/tests/test_contratos.py#L30) | Equipo (pendiente) | Campos y orden del contrato | OK | Aprobado |
| CP-CUE-039 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_clave_de_identidad_no_forma_parte_del_estado_editable`](../../cuentas/tests/test_contratos.py#L68) | Equipo (pendiente) | Clave de identidad no forma parte del estado editable | OK | Aprobado |
| CP-CUE-040 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_contrasena_opcional_conserva_validacion_de_confirmacion`](../../cuentas/tests/test_contratos.py#L113) | Equipo (pendiente) | Contraseña opcional conserva validación de confirmacion | OK | Aprobado |
| CP-CUE-041 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_formularios_y_servicios_comparten_los_mismos_objetos`](../../cuentas/tests/test_contratos.py#L75) | Equipo (pendiente) | Formularios y servicios comparten los mismos objetos | OK | Aprobado |
| CP-CUE-042 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_instantanea_completa_con_claves_foraneas_sin_consultas`](../../cuentas/tests/test_contratos.py#L39) | Equipo (pendiente) | Instantanea completa con claves foraneas sin consultas | OK | Aprobado |
| CP-CUE-043 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_servicio_rechaza_campos_privados_fuera_de_la_lista_permitida`](../../cuentas/tests/test_contratos.py#L101) | Equipo (pendiente) | Servicio rechaza campos privados fuera de la lista permitida | OK | Aprobado |
| CP-CUE-044 | Cuentas | [`cuentas.tests.test_contratos.PruebasContratoUsuario.test_servicios_no_importan_formularios_y_contrato_no_importa_capas`](../../cuentas/tests/test_contratos.py#L84) | Equipo (pendiente) | Servicios no importan formularios y contrato no importa capas | OK | Aprobado |
| CP-CUE-045 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasConcurrenciaAdministrativa.test_reducciones_opuestas_en_conexiones_sqlite_conservan_administrador`](../../cuentas/tests/test_crud_usuarios.py#L534) | Equipo (pendiente) | Reducciones opuestas en conexiones sqlite conservan administrador | OK | Aprobado |
| CP-CUE-046 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_actor_con_rol_revocado_no_escribe_con_sesion_anterior`](../../cuentas/tests/test_crud_usuarios.py#L238) | Equipo (pendiente) | Actor con rol revocado no escribe con sesión anterior | OK | Aprobado |
| CP-CUE-047 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_actor_desactivado_redirigido_sin_escritura`](../../cuentas/tests/test_crud_usuarios.py#L246) | Equipo (pendiente) | Actor desactivado redirigido sin escritura | OK | Aprobado |
| CP-CUE-048 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_administrador_activo_accede_a_todas_las_pantallas`](../../cuentas/tests/test_crud_usuarios.py#L102) | Equipo (pendiente) | Administrador activo accede a todas las pantallas | OK | Aprobado |
| CP-CUE-049 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_administrador_inactivo_no_cuenta_como_reemplazo`](../../cuentas/tests/test_crud_usuarios.py#L209) | Equipo (pendiente) | Administrador inactivo no cuenta como reemplazo | OK | Aprobado |
| CP-CUE-050 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_alta_con_csrf_valido_normaliza_y_cifra`](../../cuentas/tests/test_crud_usuarios.py#L126) | Equipo (pendiente) | Alta con csrf valido normaliza y cifra | OK | Aprobado |
| CP-CUE-051 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_alta_correo_duplicado_renderiza_error_sin_escritura`](../../cuentas/tests/test_crud_usuarios.py#L180) | Equipo (pendiente) | Alta correo duplicado renderiza error sin escritura | OK | Aprobado |
| CP-CUE-052 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_anonimo_redirigido_antes_de_buscar_objeto`](../../cuentas/tests/test_crud_usuarios.py#L72) | Equipo (pendiente) | Anónimo redirigido antes de buscar objeto | OK | Aprobado |
| CP-CUE-053 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_baja_propia_rechazada_sin_cambios_parciales`](../../cuentas/tests/test_crud_usuarios.py#L190) | Equipo (pendiente) | Baja propia rechazada sin cambios parciales | OK | Aprobado |
| CP-CUE-054 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_busqueda_acotada_a_cien_caracteres`](../../cuentas/tests/test_crud_usuarios.py#L339) | Equipo (pendiente) | Busqueda acotada a cien caracteres | OK | Aprobado |
| CP-CUE-055 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_busqueda_escapa_html_y_conserva_parametro_codificado`](../../cuentas/tests/test_crud_usuarios.py#L524) | Equipo (pendiente) | Busqueda escapa html y conserva parametro codificado | OK | Aprobado |
| CP-CUE-056 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_busqueda_por_correo_nombres_y_apellidos`](../../cuentas/tests/test_crud_usuarios.py#L327) | Equipo (pendiente) | Busqueda por correo nombres y apellidos | OK | Aprobado |
| CP-CUE-057 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_busqueda_y_paginacion_estables_con_query_conservada`](../../cuentas/tests/test_crud_usuarios.py#L308) | Equipo (pendiente) | Busqueda y paginacion estables con query conservada | OK | Aprobado |
| CP-CUE-058 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_cambio_de_rol_propio_con_reemplazo_redirige_al_inicio`](../../cuentas/tests/test_crud_usuarios.py#L218) | Equipo (pendiente) | Cambio de rol propio con reemplazo redirige al inicio | OK | Aprobado |
| CP-CUE-059 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_clave_propia_conserva_cliente_y_revoca_cookie_capturada_y_otras_sesiones`](../../cuentas/tests/test_crud_usuarios.py#L502) | Equipo (pendiente) | Clave propia conserva cliente y revoca cookie capturada y otras… | OK | Aprobado |
| CP-CUE-060 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_csrf_requerido_en_cada_escritura`](../../cuentas/tests/test_crud_usuarios.py#L116) | Equipo (pendiente) | Csrf requerido en cada escritura | OK | Aprobado |
| CP-CUE-061 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_desactivar_y_reactivar_no_recupera_cookie_antigua`](../../cuentas/tests/test_crud_usuarios.py#L256) | Equipo (pendiente) | Desactivar y reactivar no recupera cookie antigua | OK | Aprobado |
| CP-CUE-062 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_duplicado_sql_al_guardar_revierte_alta_y_no_filtra_detalles`](../../cuentas/tests/test_crud_usuarios.py#L460) | Equipo (pendiente) | Duplicado sql al guardar revierte alta y no filtra detalles | OK | Aprobado |
| CP-CUE-063 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_edicion_con_clave_nueva_cifra_y_revoca_sesion`](../../cuentas/tests/test_crud_usuarios.py#L158) | Equipo (pendiente) | Edición con clave nueva cifra y revoca sesión | OK | Aprobado |
| CP-CUE-064 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_edicion_sin_clave_conserva_hash_y_privilegios_tecnicos`](../../cuentas/tests/test_crud_usuarios.py#L144) | Equipo (pendiente) | Edición sin clave conserva hash y privilegios técnicos | OK | Aprobado |
| CP-CUE-065 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_editar_administrador_inactivo_no_lo_confunde_con_ultimo_activo`](../../cuentas/tests/test_crud_usuarios.py#L494) | Equipo (pendiente) | Editar administrador inactivo no lo confunde con ultimo activo | OK | Aprobado |
| CP-CUE-066 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_eliminacion_fisica_invalida_sesion`](../../cuentas/tests/test_crud_usuarios.py#L271) | Equipo (pendiente) | Eliminacion fisica invalida sesión | OK | Aprobado |
| CP-CUE-067 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_error_de_bloqueo_posterior_al_cas_revierte_estado_y_version`](../../cuentas/tests/test_crud_usuarios.py#L444) | Equipo (pendiente) | Error de bloqueo posterior al cas revierte estado y version | OK | Aprobado |
| CP-CUE-068 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_error_operativo_ajeno_a_conflicto_no_se_oculta`](../../cuentas/tests/test_crud_usuarios.py#L454) | Equipo (pendiente) | Error operativo ajeno a conflicto no se oculta | OK | Aprobado |
| CP-CUE-069 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_forja_tecnica_http_no_modifica_objetivo`](../../cuentas/tests/test_crud_usuarios.py#L169) | Equipo (pendiente) | Forja tecnica http no modifica objetivo | OK | Aprobado |
| CP-CUE-070 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_get_no_muta_y_confirmacion_conserva_usuario`](../../cuentas/tests/test_crud_usuarios.py#L108) | Equipo (pendiente) | Get no muta y confirmacion conserva usuario | OK | Aprobado |
| CP-CUE-071 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_historial_administrativo_del_autor_impide_borrado_en_cascada`](../../cuentas/tests/test_crud_usuarios.py#L287) | Equipo (pendiente) | Historial administrativo del autor impide borrado en cascada | OK | Aprobado |
| CP-CUE-072 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_historial_administrativo_del_objetivo_impide_eliminacion`](../../cuentas/tests/test_crud_usuarios.py#L483) | Equipo (pendiente) | Historial administrativo del objetivo impide eliminacion | OK | Aprobado |
| CP-CUE-073 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_http_conflicto_entre_validacion_y_servicio_devuelve_409`](../../cuentas/tests/test_crud_usuarios.py#L428) | Equipo (pendiente) | Http conflicto entre validación y servicio devuelve 409 | OK | Aprobado |
| CP-CUE-074 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_metodos_no_permitidos_no_mutan`](../../cuentas/tests/test_crud_usuarios.py#L353) | Equipo (pendiente) | Metodos no permitidos no mutan | OK | Aprobado |
| CP-CUE-075 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_objeto_inexistente_devuelve_404_a_administrador`](../../cuentas/tests/test_crud_usuarios.py#L346) | Equipo (pendiente) | Objeto inexistente devuelve 404 a administrador | OK | Aprobado |
| CP-CUE-076 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_otro_administrador_puede_reducirse_si_queda_actor_activo`](../../cuentas/tests/test_crud_usuarios.py#L228) | Equipo (pendiente) | Otro administrador puede reducirse si queda actor activo | OK | Aprobado |
| CP-CUENTAS-002 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_otros_roles_reciben_403_incluso_con_objeto_inexistente`](../../cuentas/tests/test_crud_usuarios.py#L81) | Equipo (pendiente) | Cumplir CP-CUENTAS-002 (ver ficha) | OK | Aprobado |
| CP-CUE-077 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_permiso_se_verifica_antes_de_buscar_en_todos_los_metodos`](../../cuentas/tests/test_crud_usuarios.py#L516) | Equipo (pendiente) | Permiso se verifica antes de buscar en todos los metodos | OK | Aprobado |
| CP-CUE-078 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_protected_error_se_presenta_sin_detalles_sql`](../../cuentas/tests/test_crud_usuarios.py#L299) | Equipo (pendiente) | Protected error se presenta sin detalles sql | OK | Aprobado |
| CP-CUE-079 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_relaciones_salientes_no_impiden_eliminar_usuario`](../../cuentas/tests/test_crud_usuarios.py#L279) | Equipo (pendiente) | Relaciones salientes no impiden eliminar usuario | OK | Aprobado |
| CP-CUE-080 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_rutas_estables_del_contrato`](../../cuentas/tests/test_crud_usuarios.py#L65) | Equipo (pendiente) | Rutas estables del contrato | OK | Aprobado |
| CP-CUE-081 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_servicio_detecta_estado_original_obsoleto_sin_sobrescribir`](../../cuentas/tests/test_crud_usuarios.py#L418) | Equipo (pendiente) | Servicio detecta estado original obsoleto sin sobrescribir | OK | Aprobado |
| CP-CUE-082 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_servicio_no_confia_en_actor_con_rol_falsificado`](../../cuentas/tests/test_crud_usuarios.py#L377) | Equipo (pendiente) | Servicio no confia en actor con rol falsificado | OK | Aprobado |
| CP-CUE-083 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_servicio_rechaza_campos_tecnicos_aunque_omita_formulario`](../../cuentas/tests/test_crud_usuarios.py#L410) | Equipo (pendiente) | Servicio rechaza campos técnicos aunque omita formulario | OK | Aprobado |
| CP-CUE-084 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_servicio_revalida_actor_revocado_en_las_tres_mutaciones`](../../cuentas/tests/test_crud_usuarios.py#L387) | Equipo (pendiente) | Servicio revalida actor revocado en las tres mutaciones | OK | Aprobado |
| CP-CUE-085 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_superusuario_tecnico_sin_rol_de_producto_recibe_403`](../../cuentas/tests/test_crud_usuarios.py#L94) | Equipo (pendiente) | Superusuario tecnico sin rol de producto recibe 403 | OK | Aprobado |
| CP-CUE-086 | Cuentas | [`cuentas.tests.test_crud_usuarios.PruebasCrudUsuarios.test_ultimo_administrador_no_puede_cambiar_su_rol`](../../cuentas/tests/test_crud_usuarios.py#L201) | Equipo (pendiente) | Ultimo administrador no puede cambiar su rol | OK | Aprobado |
| CP-CUE-087 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_asignaciones_obligatorias_por_rol`](../../cuentas/tests/test_formularios_usuario.py#L107) | Equipo (pendiente) | Asignaciones obligatorias por rol | OK | Aprobado |
| CP-CUE-088 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_campos_explicitos_sin_asignacion_masiva`](../../cuentas/tests/test_formularios_usuario.py#L37) | Equipo (pendiente) | Campos explicitos sin asignacion masiva | OK | Aprobado |
| CP-CUE-089 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_campos_obligatorios_y_rol_sin_privilegio_por_defecto`](../../cuentas/tests/test_formularios_usuario.py#L51) | Equipo (pendiente) | Campos obligatorios y rol sin privilegio por defecto | OK | Aprobado |
| CP-CUE-090 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_campos_tecnicos_inyectados_se_rechazan_no_se_ignoran`](../../cuentas/tests/test_formularios_usuario.py#L127) | Equipo (pendiente) | Campos técnicos inyectados se rechazan no se ignoran | OK | Aprobado |
| CP-CUE-091 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_confirmacion_de_contrasena`](../../cuentas/tests/test_formularios_usuario.py#L58) | Equipo (pendiente) | Alta y edición con contraseñas distintas: formulario inválido y error en contrasena2. | OK | Aprobado |
| CP-CUE-092 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_contrasenas_comunes_y_similares_se_rechazan`](../../cuentas/tests/test_formularios_usuario.py#L93) | Equipo (pendiente) | Contrasenas comunes y similares se rechazan | OK | Aprobado |
| CP-CUE-093 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_correo_duplicado_sin_distincion_de_mayusculas`](../../cuentas/tests/test_formularios_usuario.py#L98) | Equipo (pendiente) | Correo duplicado sin distincion de mayúsculas | OK | Aprobado |
| CP-CUE-094 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_correo_malformado_y_nombres_vacios_producen_errores_de_campo`](../../cuentas/tests/test_formularios_usuario.py#L156) | Equipo (pendiente) | Correo malformado y nombres vacios producen errores de campo | OK | Aprobado |
| CP-CUE-095 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_edicion_conserva_correo_propio`](../../cuentas/tests/test_formularios_usuario.py#L103) | Equipo (pendiente) | Edición conserva correo propio | OK | Aprobado |
| CP-CUE-096 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_edicion_exige_confirmar_cualquier_contrasena_nueva`](../../cuentas/tests/test_formularios_usuario.py#L66) | Equipo (pendiente) | Edición exige confirmar cualquier contraseña nueva | OK | Aprobado |
| CP-CUE-097 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_error_de_modelo_en_campo_excluido_es_no_asociado`](../../cuentas/tests/test_formularios_usuario.py#L143) | Equipo (pendiente) | Error de modelo en campo excluido es no asociado | OK | Aprobado |
| CP-CUE-098 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_espacios_de_contrasena_no_se_recortan`](../../cuentas/tests/test_formularios_usuario.py#L72) | Equipo (pendiente) | Espacios de contraseña no se recortan | OK | Aprobado |
| CP-CUE-099 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_formulario_no_guarda_sin_actor_autorizado`](../../cuentas/tests/test_formularios_usuario.py#L150) | Equipo (pendiente) | Formulario no guarda sin actor autorizado | OK | Aprobado |
| CP-CUE-100 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_funcionario_con_referencias_validas`](../../cuentas/tests/test_formularios_usuario.py#L115) | Equipo (pendiente) | Funcionario con referencias validas | OK | Aprobado |
| CP-CUE-101 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_identidad_normalizada_antes_de_validar`](../../cuentas/tests/test_formularios_usuario.py#L44) | Equipo (pendiente) | Identidad normalizada antes de validar | OK | Aprobado |
| CP-CUE-102 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_rol_y_referencias_inexistentes_rechazados`](../../cuentas/tests/test_formularios_usuario.py#L120) | Equipo (pendiente) | Rol y referencias inexistentes rechazados | OK | Aprobado |
| CP-CUE-103 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_validadores_django_reciben_identidad_normalizada`](../../cuentas/tests/test_formularios_usuario.py#L78) | Equipo (pendiente) | Validadores django reciben identidad normalizada | OK | Aprobado |
| CP-CUE-104 | Cuentas | [`cuentas.tests.test_formularios_usuario.PruebasFormulariosUsuario.test_validar_no_persiste_ni_modifica_el_hash`](../../cuentas/tests/test_formularios_usuario.py#L135) | Equipo (pendiente) | Validar no persiste ni modifica el hash | OK | Aprobado |
| CP-CUE-105 | Cuentas | [`cuentas.tests.test_identidad.EsqueletoPublicoTests.test_login_ofrece_formulario_funcional_con_csrf`](../../cuentas/tests/test_identidad.py#L39) | Equipo (pendiente) | Login ofrece formulario funcional con csrf | OK | Aprobado |
| CP-CUE-106 | Cuentas | [`cuentas.tests.test_identidad.EsqueletoPublicoTests.test_login_rechaza_credenciales_sin_crear_sesion`](../../cuentas/tests/test_identidad.py#L47) | Equipo (pendiente) | Login rechaza credenciales sin crear sesión | OK | Aprobado |
| CP-CUE-107 | Cuentas | [`cuentas.tests.test_identidad.EsqueletoPublicoTests.test_login_renderiza_pagina_y_navegacion_publica`](../../cuentas/tests/test_identidad.py#L32) | Equipo (pendiente) | Login renderiza pagina y navegacion publica | OK | Aprobado |
| CP-CUE-108 | Cuentas | [`cuentas.tests.test_identidad.EsqueletoPublicoTests.test_nombre_login_resuelve_ruta_publica`](../../cuentas/tests/test_identidad.py#L22) | Equipo (pendiente) | Nombre login resuelve ruta publica | OK | Aprobado |
| CP-CUE-109 | Cuentas | [`cuentas.tests.test_identidad.EsqueletoPublicoTests.test_portada_publica_renderiza_enlace_login`](../../cuentas/tests/test_identidad.py#L25) | Equipo (pendiente) | Portada publica renderiza enlace login | OK | Aprobado |
| CP-CUE-110 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_actualizacion_correo_con_update_fields_normaliza`](../../cuentas/tests/test_identidad.py#L160) | Equipo (pendiente) | Actualizacion correo con update fields normaliza | OK | Aprobado |
| CP-CUE-111 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_base_rechaza_correo_exactamente_duplicado`](../../cuentas/tests/test_identidad.py#L356) | Equipo (pendiente) | Base rechaza correo exactamente duplicado | OK | Aprobado |
| CP-CUE-112 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_base_rechaza_duplicado_ascii_sin_normalizacion_python`](../../cuentas/tests/test_identidad.py#L363) | Equipo (pendiente) | Base rechaza duplicado ascii sin normalizacion python | OK | Aprobado |
| CP-CUE-113 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_base_rechaza_relaciones_condicionales_ausentes`](../../cuentas/tests/test_identidad.py#L381) | Equipo (pendiente) | Base rechaza relaciones condicionales ausentes | OK | Aprobado |
| CP-CUE-114 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_base_rechaza_roles_invalidos_en_escritura_directa`](../../cuentas/tests/test_identidad.py#L373) | Equipo (pendiente) | Base rechaza roles invalidos en escritura directa | OK | Aprobado |
| CP-CUE-115 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_cambio_de_rol_revalida_relaciones_en_save`](../../cuentas/tests/test_identidad.py#L273) | Equipo (pendiente) | Cambio de rol revalida relaciones en save | OK | Aprobado |
| CP-CUE-116 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_catalogos_se_reutilizan_y_su_borrado_esta_protegido`](../../cuentas/tests/test_identidad.py#L399) | Equipo (pendiente) | Catalogos se reutilizan y su borrado esta protegido | OK | Aprobado |
| CP-CUE-117 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_clean_valida_rol_y_relaciones_condicionales`](../../cuentas/tests/test_identidad.py#L260) | Equipo (pendiente) | Clean valida rol y relaciones condicionales | OK | Aprobado |
| CP-CUE-118 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_correo_duplicado_con_otras_mayusculas_es_rechazado`](../../cuentas/tests/test_identidad.py#L346) | Equipo (pendiente) | Correo duplicado con otras mayúsculas es rechazado | OK | Aprobado |
| CP-CUE-119 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_correo_obligatorio_unico_y_longitud_254`](../../cuentas/tests/test_identidad.py#L94) | Equipo (pendiente) | Correo obligatorio único y longitud 254 | OK | Aprobado |
| CP-CUE-120 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_create_user_admite_desactivacion_booleana`](../../cuentas/tests/test_identidad.py#L306) | Equipo (pendiente) | Create user admite desactivacion booleana | OK | Aprobado |
| CP-CUE-121 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_create_user_rechaza_banderas_privilegiadas`](../../cuentas/tests/test_identidad.py#L282) | Equipo (pendiente) | Create user rechaza banderas privilegiadas | OK | Aprobado |
| CP-CUE-122 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_delegado_exige_delegacion_y_admite_cargo_opcional`](../../cuentas/tests/test_identidad.py#L224) | Equipo (pendiente) | Delegado exige delegación y admite cargo opcional | OK | Aprobado |
| CP-CUE-123 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_full_clean_normaliza_antes_de_validar_correo`](../../cuentas/tests/test_identidad.py#L435) | Equipo (pendiente) | Full clean normaliza antes de validar correo | OK | Aprobado |
| CP-CUE-124 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_funcionario_exige_ambas_relaciones`](../../cuentas/tests/test_identidad.py#L240) | Equipo (pendiente) | Funcionario exige ambas relaciones | OK | Aprobado |
| CP-CUE-125 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_exige_rol_explicito`](../../cuentas/tests/test_identidad.py#L191) | Equipo (pendiente) | Gestor exige rol explicito | OK | Aprobado |
| CP-CUE-126 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_normaliza_correo_completo_y_guarda_hash`](../../cuentas/tests/test_identidad.py#L137) | Equipo (pendiente) | Gestor normaliza correo completo y guarda hash | OK | Aprobado |
| CP-CUE-127 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_rechaza_booleanos_ambiguos`](../../cuentas/tests/test_identidad.py#L293) | Equipo (pendiente) | Gestor rechaza booleanos ambiguos | OK | Aprobado |
| CP-CUE-128 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_rechaza_correo_ausente_vacio_o_invalido`](../../cuentas/tests/test_identidad.py#L170) | Equipo (pendiente) | Gestor rechaza correo ausente vacío o inválido | OK | Aprobado |
| CP-CUE-129 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_rechaza_nombres_vacios`](../../cuentas/tests/test_identidad.py#L179) | Equipo (pendiente) | Gestor rechaza nombres vacios | OK | Aprobado |
| CP-CUE-130 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestor_rechaza_roles_ajenos_al_contrato`](../../cuentas/tests/test_identidad.py#L199) | Equipo (pendiente) | Gestor rechaza roles ajenos al contrato | OK | Aprobado |
| CP-CUE-131 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_gestores_rechazan_clave_debil_o_ausente_antes_de_persistir`](../../cuentas/tests/test_identidad.py#L426) | Equipo (pendiente) | Gestores rechazan clave debil o ausente antes de persistir | OK | Aprobado |
| CP-CUE-132 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_directo_normaliza_correo`](../../cuentas/tests/test_identidad.py#L151) | Equipo (pendiente) | Guardado directo normaliza correo | OK | Aprobado |
| CP-CUE-133 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_directo_rechaza_correo_y_nombres_invalidos`](../../cuentas/tests/test_identidad.py#L442) | Equipo (pendiente) | Guardado directo rechaza correo y nombres invalidos | OK | Aprobado |
| CP-CUE-134 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_parcial_admite_cambio_coherente_con_attname_fk`](../../cuentas/tests/test_identidad.py#L486) | Equipo (pendiente) | Guardado parcial admite cambio coherente con attname fk | OK | Aprobado |
| CP-CUE-135 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_parcial_no_usa_delegacion_excluida_para_validar`](../../cuentas/tests/test_identidad.py#L458) | Equipo (pendiente) | Guardado parcial no usa delegación excluida para validar | OK | Aprobado |
| CP-CUE-136 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_parcial_no_usa_rol_excluido_para_quitar_delegacion`](../../cuentas/tests/test_identidad.py#L470) | Equipo (pendiente) | Guardado parcial no usa rol excluido para quitar delegación | OK | Aprobado |
| CP-CUE-137 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_guardado_parcial_vacio_no_modifica_la_base`](../../cuentas/tests/test_identidad.py#L499) | Equipo (pendiente) | Guardado parcial vacío no modifica la base | OK | Aprobado |
| CP-CUE-138 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_modelo_personalizado_es_usuario_de_django`](../../cuentas/tests/test_identidad.py#L85) | Equipo (pendiente) | Modelo personalizado es usuario de django | OK | Aprobado |
| CP-CUE-139 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_modelo_rechaza_referencias_inexistentes`](../../cuentas/tests/test_identidad.py#L507) | Equipo (pendiente) | Modelo rechaza referencias inexistentes | OK | Aprobado |
| CP-CUE-140 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_nombres_y_apellidos_obligatorios`](../../cuentas/tests/test_identidad.py#L103) | Equipo (pendiente) | Nombres y apellidos obligatorios | OK | Aprobado |
| CP-CUE-141 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_relaciones_opcionales_en_esquema_y_protegidas`](../../cuentas/tests/test_identidad.py#L123) | Equipo (pendiente) | Relaciones opcionales en esquema y protegidas | OK | Aprobado |
| CP-CUE-142 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_rol_unico_obligatorio_sin_valor_predeterminado`](../../cuentas/tests/test_identidad.py#L115) | Equipo (pendiente) | Rol único obligatorio sin valor predeterminado | OK | Aprobado |
| CP-CUE-143 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_roles_globales_admiten_relaciones_ausentes_o_presentes`](../../cuentas/tests/test_identidad.py#L208) | Equipo (pendiente) | Roles globales admiten relaciones ausentes o presentes | OK | Aprobado |
| CP-CUE-144 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_save_valida_rol_y_relaciones_sin_full_clean_externo`](../../cuentas/tests/test_identidad.py#L266) | Equipo (pendiente) | Save valida rol y relaciones sin full clean externo | OK | Aprobado |
| CP-CUE-145 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_superusuario_exige_rol_explicito_y_valido`](../../cuentas/tests/test_identidad.py#L314) | Equipo (pendiente) | Superusuario exige rol explicito y valido | OK | Aprobado |
| CP-CUE-146 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_superusuario_no_deriva_rol_de_banderas_tecnicas`](../../cuentas/tests/test_identidad.py#L323) | Equipo (pendiente) | Superusuario no deriva rol de banderas técnicas | OK | Aprobado |
| CP-CUE-147 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_superusuario_rechaza_banderas_falsas_o_ambiguas`](../../cuentas/tests/test_identidad.py#L333) | Equipo (pendiente) | Superusuario rechaza banderas falsas o ambiguas | OK | Aprobado |
| CP-CUE-148 | Cuentas | [`cuentas.tests.test_identidad.IdentidadTests.test_usuario_sin_referencias_puede_borrarse`](../../cuentas/tests/test_identidad.py#L419) | Equipo (pendiente) | Usuario sin referencias puede borrarse | OK | Aprobado |
| CP-CUE-149 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_booleanos_tecnicos_requieren_tipo_exacto`](../../cuentas/tests/test_identidad.py#L566) | Equipo (pendiente) | Booleanos técnicos requieren tipo exacto | OK | Aprobado |
| CP-CUE-150 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_correo_normaliza_direccion_completa_y_rechaza_invalidos`](../../cuentas/tests/test_identidad.py#L520) | Equipo (pendiente) | Correo normaliza direccion completa y rechaza invalidos | OK | Aprobado |
| CP-CUE-151 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_delegado_y_funcionario_exigen_relaciones_correctas`](../../cuentas/tests/test_identidad.py#L540) | Equipo (pendiente) | Delegado y funcionario exigen relaciones correctas | OK | Aprobado |
| CP-CUE-152 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_nombre_recorta_espacios_y_valida_limite`](../../cuentas/tests/test_identidad.py#L526) | Equipo (pendiente) | Nombre recorta espacios y valida limite | OK | Aprobado |
| CP-CUE-153 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_referencias_multiples_no_cumplen_cardinalidad`](../../cuentas/tests/test_identidad.py#L558) | Equipo (pendiente) | Referencias multiples no cumplen cardinalidad | OK | Aprobado |
| CP-CUE-154 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_rol_invalido_no_se_sustituye_por_otro`](../../cuentas/tests/test_identidad.py#L553) | Equipo (pendiente) | Rol inválido no se sustituye por otro | OK | Aprobado |
| CP-CUE-155 | Cuentas | [`cuentas.tests.test_identidad.ValidadoresIdentidadTests.test_roles_globales_no_exigen_relaciones`](../../cuentas/tests/test_identidad.py#L533) | Equipo (pendiente) | Roles globales no exigen relaciones | OK | Aprobado |
| CP-CUE-156 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_credentials_share_generic_accessible_banner`](../../cuentas/tests/test_mensajes_login.py#L106) | Equipo (pendiente) | Credenciales inválidas: aviso genérico accesible | OK | Aprobado |
| CP-CUE-157 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_email_length_feedback_and_exact_boundary`](../../cuentas/tests/test_mensajes_login.py#L88) | Equipo (pendiente) | Correo: límite 254 y error al superarlo | OK | Aprobado |
| CP-CUE-158 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_get_defers_validation_to_server_without_errors`](../../cuentas/tests/test_mensajes_login.py#L126) | Equipo (pendiente) | GET sin errores; validación en servidor | OK | Aprobado |
| CP-CUE-159 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_invalid_email_is_a_spanish_field_error`](../../cuentas/tests/test_mensajes_login.py#L80) | Equipo (pendiente) | Correo inválido: error español de campo | OK | Aprobado |
| CP-CUE-160 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_invalid_post_preserves_email_and_next_but_not_password`](../../cuentas/tests/test_mensajes_login.py#L138) | Equipo (pendiente) | POST inválido conserva correo y next, no contraseña | OK | Aprobado |
| CP-CUE-161 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_null_character_feedback_is_spanish`](../../cuentas/tests/test_mensajes_login.py#L101) | Equipo (pendiente) | Carácter nulo: error español sin exponer clave | OK | Aprobado |
| CP-CUE-162 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_required_fields_are_spanish_and_associated`](../../cuentas/tests/test_mensajes_login.py#L73) | Equipo (pendiente) | Obligatorios: errores españoles asociados a campos | OK | Aprobado |
| CP-CUE-163 | Cuentas | [`cuentas.tests.test_mensajes_login.MensajesLoginTests.test_valid_login_for_all_roles_keeps_normalization_and_password_spaces`](../../cuentas/tests/test_mensajes_login.py#L148) | Equipo (pendiente) | Cuatro roles: normalización y espacios de contraseña conservados | OK | Aprobado |
| CP-CUE-164 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasIdiomaMiCuenta.test_solicitudes_solapadas_restauran_su_idioma_incluso_ante_excepcion`](../../cuentas/tests/test_mi_cuenta.py#L387) | Equipo (pendiente) | Solicitudes solapadas restauran su idioma incluso ante excepcion | OK | Aprobado |
| CP-CUE-165 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_anonimo_redirigido_en_ambas_rutas`](../../cuentas/tests/test_mi_cuenta.py#L222) | Equipo (pendiente) | Anónimo redirigido en ambas rutas | OK | Aprobado |
| CP-CUE-166 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_ayudas_espanolas_en_get_y_post_sin_cambiar_formulario_administrativo`](../../cuentas/tests/test_mi_cuenta.py#L178) | Equipo (pendiente) | Ayudas espanolas en get y post sin cambiar formulario administrativo | OK | Aprobado |
| CP-CUE-167 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_cambio_propio_para_cuatro_roles_sin_otros_campos`](../../cuentas/tests/test_mi_cuenta.py#L97) | Equipo (pendiente) | Cambio propio para cuatro roles sin otros campos | OK | Aprobado |
| CP-CUE-168 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_campos_forjados_no_mutan_ninguna_cuenta`](../../cuentas/tests/test_mi_cuenta.py#L111) | Equipo (pendiente) | Campos forjados no mutan ninguna cuenta | OK | Aprobado |
| CP-CUE-169 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_conflicto_http_entre_validacion_y_escritura`](../../cuentas/tests/test_mi_cuenta.py#L357) | Equipo (pendiente) | Conflicto http entre validación y escritura | OK | Aprobado |
| CP-CUE-170 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_conserva_banderas_tecnicas_y_datos_de_sesion`](../../cuentas/tests/test_mi_cuenta.py#L297) | Equipo (pendiente) | Conserva banderas técnicas y datos de sesión | OK | Aprobado |
| CP-CUE-171 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_csrf_real_rechaza_sin_token_y_acepta_token`](../../cuentas/tests/test_mi_cuenta.py#L257) | Equipo (pendiente) | Csrf real rechaza sin token y acepta token | OK | Aprobado |
| CP-CUE-172 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_errores_de_clave_no_mutan_ni_rotan_sesion`](../../cuentas/tests/test_mi_cuenta.py#L123) | Equipo (pendiente) | Errores de clave no mutan ni rotan sesión | OK | Aprobado |
| CP-CUE-173 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_errores_del_servicio_se_resuelven_en_espanol_sin_filtrar_idioma`](../../cuentas/tests/test_mi_cuenta.py#L203) | Equipo (pendiente) | Errores del servicio se resuelven en espanol sin filtrar idioma | OK | Aprobado |
| CP-CUE-174 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_errores_django_en_espanol_con_idioma_activo_ingles`](../../cuentas/tests/test_mi_cuenta.py#L141) | Equipo (pendiente) | Errores django en espanol con idioma activo ingles | OK | Aprobado |
| CP-CUE-175 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_fallo_despues_de_escritura_revierte_y_devuelve_409`](../../cuentas/tests/test_mi_cuenta.py#L369) | Equipo (pendiente) | Fallo despues de escritura revierte y devuelve 409 | OK | Aprobado |
| CP-CUE-176 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_inactivo_y_reactivado_no_recuperan_sesion`](../../cuentas/tests/test_mi_cuenta.py#L228) | Equipo (pendiente) | Inactivo y reactivado no recuperan sesión | OK | Aprobado |
| CP-CUE-177 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_metodos_no_permitidos_no_mutan`](../../cuentas/tests/test_mi_cuenta.py#L247) | Equipo (pendiente) | Metodos no permitidos no mutan | OK | Aprobado |
| CP-CUE-178 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_perfil_propio_solo_lectura_para_cuatro_roles`](../../cuentas/tests/test_mi_cuenta.py#L72) | Equipo (pendiente) | Perfil propio solo lectura para cuatro roles | OK | Aprobado |
| CP-CUE-179 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_rota_actual_y_revoca_cookie_capturada_y_otro_cliente`](../../cuentas/tests/test_mi_cuenta.py#L268) | Equipo (pendiente) | Rota actual y revoca cookie capturada y otro cliente | OK | Aprobado |
| CP-CUE-180 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_rutas_sin_identificador`](../../cuentas/tests/test_mi_cuenta.py#L68) | Equipo (pendiente) | Resuelve /cuentas/mi-cuenta/ y /cuentas/mi-cuenta/contrasena/ sin identificadores. | OK | Aprobado |
| CP-CUE-181 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_servicio_rechaza_actor_inactivo_eliminado_y_anonimo`](../../cuentas/tests/test_mi_cuenta.py#L316) | Equipo (pendiente) | Servicio rechaza actor inactivo eliminado y anónimo | OK | Aprobado |
| CP-CUE-182 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_servicio_rechaza_hash_obsoleto_tras_clave_o_reactivacion`](../../cuentas/tests/test_mi_cuenta.py#L329) | Equipo (pendiente) | Servicio rechaza hash obsoleto tras clave o reactivacion | OK | Aprobado |
| CP-CUE-183 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_servicio_relee_actor_y_solo_guarda_password`](../../cuentas/tests/test_mi_cuenta.py#L285) | Equipo (pendiente) | Servicio relee actor y solo guarda password | OK | Aprobado |
| CP-CUE-184 | Cuentas | [`cuentas.tests.test_mi_cuenta.PruebasMiCuenta.test_servicio_revalida_actual_y_validadores`](../../cuentas/tests/test_mi_cuenta.py#L349) | Equipo (pendiente) | Servicio revalida actual y validadores | OK | Aprobado |
| CP-CUE-185 | Cuentas | [`cuentas.tests.test_migracion_rol.MigracionRolTests.test_ida_y_vuelta_solo_modifica_rol_y_conserva_referencias`](../../cuentas/tests/test_migracion_rol.py#L103) | Equipo (pendiente) | Ida y vuelta solo modifica rol y conserva referencias | OK | Aprobado |
| CP-CUE-186 | Cuentas | [`cuentas.tests.test_permisos.ContratoNombreAdministrador.test_campo_admite_nombre_completo_y_check_vigente`](../../cuentas/tests/test_permisos.py#L22) | Equipo (pendiente) | Campo admite nombre completo y check vigente | OK | Aprobado |
| CP-CUE-187 | Cuentas | [`cuentas.tests.test_permisos.ContratoNombreAdministrador.test_enum_contiene_solo_los_cuatro_roles_vigentes`](../../cuentas/tests/test_permisos.py#L14) | Equipo (pendiente) | Enum contiene solo los cuatro roles vigentes | OK | Aprobado |
| CP-CUE-188 | Cuentas | [`cuentas.tests.test_permisos.ContratoNombreAdministrador.test_formulario_ofrece_administrador_y_rechaza_valor_heredado`](../../cuentas/tests/test_permisos.py#L35) | Equipo (pendiente) | Formulario ofrece administrador y rechaza valor heredado | OK | Aprobado |
| CP-CUE-189 | Cuentas | [`cuentas.tests.test_permisos.ContratoNombreAdministrador.test_modelo_rechaza_rol_heredado_sin_consultar_datos`](../../cuentas/tests/test_permisos.py#L46) | Equipo (pendiente) | Modelo rechaza rol heredado sin consultar datos | OK | Aprobado |
| CP-CUE-190 | Cuentas | [`cuentas.tests.test_permisos.ContratoNombreAdministrador.test_politica_reconoce_solo_nombre_vigente`](../../cuentas/tests/test_permisos.py#L55) | Equipo (pendiente) | Politica reconoce solo nombre vigente | OK | Aprobado |
| CP-CUE-191 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_administrador_activo_no_necesita_banderas_tecnicas`](../../cuentas/tests/test_permisos.py#L84) | Equipo (pendiente) | Administrador activo no necesita banderas técnicas | OK | Aprobado |
| CP-CUE-192 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_anonimo_no_tiene_autoridad`](../../cuentas/tests/test_permisos.py#L100) | Equipo (pendiente) | Anónimo no tiene autoridad | OK | Aprobado |
| CP-CUE-193 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_exigir_admite_administrador_activo`](../../cuentas/tests/test_permisos.py#L111) | Equipo (pendiente) | Exigir admite administrador activo | OK | Aprobado |
| CP-CUE-194 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_exigir_rechaza_cada_identidad_sin_autoridad`](../../cuentas/tests/test_permisos.py#L103) | Equipo (pendiente) | Exigir rechaza cada identidad sin autoridad | OK | Aprobado |
| CP-CUE-195 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_inactivo_y_no_autenticado_no_tienen_autoridad`](../../cuentas/tests/test_permisos.py#L94) | Equipo (pendiente) | Inactivo y no autenticado no tienen autoridad | OK | Aprobado |
| CP-CUE-196 | Cuentas | [`cuentas.tests.test_permisos.PruebasPermisos.test_roles_restantes_no_reciben_autoridad_tecnica`](../../cuentas/tests/test_permisos.py#L87) | Equipo (pendiente) | Roles restantes no reciben autoridad tecnica | OK | Aprobado |
| CP-CUE-197 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_acceso_no_consulta_catalogos`](../../cuentas/tests/test_preparacion_equipo.py#L71) | Equipo (pendiente) | Acceso no consulta catalogos | OK | Aprobado |
| CP-CUE-198 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_advertencias_no_son_una_entrada_post_permitida`](../../cuentas/tests/test_preparacion_equipo.py#L107) | Equipo (pendiente) | Advertencias no son una entrada post permitida | OK | Aprobado |
| CP-CUE-199 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_avisos_con_delegacion_sola_cargo_solo_y_ambos`](../../cuentas/tests/test_preparacion_equipo.py#L53) | Equipo (pendiente) | Avisos con delegación sola cargo solo y ambos | OK | Aprobado |
| CP-CUE-200 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_avisos_reflejan_querysets_actuales_sin_cache_permanente`](../../cuentas/tests/test_preparacion_equipo.py#L62) | Equipo (pendiente) | Avisos reflejan querysets actuales sin cache permanente | OK | Aprobado |
| CP-CUE-201 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_demo_confirmada_permite_altas_reales_y_repetir_preserva_cuentas`](../../cuentas/tests/test_preparacion_equipo.py#L114) | Equipo (pendiente) | Demo confirmada permite altas reales y repetir preserva cuentas | OK | Aprobado |
| CP-CUE-202 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_edicion_conserva_relaciones_y_rechaza_quitar_las_obligatorias`](../../cuentas/tests/test_preparacion_equipo.py#L138) | Equipo (pendiente) | Edición conserva relaciones y rechaza quitar las obligatorias | OK | Aprobado |
| CP-CUE-203 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_edicion_global_vacia_advierte_sin_exigir_catalogos`](../../cuentas/tests/test_preparacion_equipo.py#L160) | Equipo (pendiente) | Edición global vacia advierte sin exigir catalogos | OK | Aprobado |
| CP-CUE-204 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_formulario_vacio_advierte_sin_ocultar_roles_ni_agregar_campos`](../../cuentas/tests/test_preparacion_equipo.py#L45) | Equipo (pendiente) | Formulario vacío advierte sin ocultar roles ni agregar campos | OK | Aprobado |
| CP-CUE-205 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_http_roles_condicionados_rechazados_sin_crear_ni_omitir_avisos`](../../cuentas/tests/test_preparacion_equipo.py#L94) | Equipo (pendiente) | Http roles condicionados rechazados sin crear ni omitir avisos | OK | Aprobado |
| CP-CUE-206 | Cuentas | [`cuentas.tests.test_preparacion_equipo.PruebasPreparacionEquipo.test_http_roles_globales_se_crean_sin_catalogos_y_avisos_visibles`](../../cuentas/tests/test_preparacion_equipo.py#L75) | Equipo (pendiente) | Http roles globales se crean sin catalogos y avisos visibles | OK | Aprobado |
| CP-CUE-207 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_acceso_y_cambio_existentes_conservan_su_comportamiento`](../../cuentas/tests/test_recuperacion.py#L184) | Equipo (pendiente) | Acceso y cambio existentes conservan su comportamiento | OK | Aprobado |
| CP-CUE-208 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_claves_invalidas_no_mutan`](../../cuentas/tests/test_recuperacion.py#L123) | Equipo (pendiente) | Claves invalidas no mutan | OK | Aprobado |
| CP-CUE-209 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_csrf_en_solicitud_y_confirmacion`](../../cuentas/tests/test_recuperacion.py#L147) | Equipo (pendiente) | Csrf en solicitud y confirmacion | OK | Aprobado |
| CP-CUE-210 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_fallo_smtp_no_revela_cuenta_ni_cambia_clave`](../../cuentas/tests/test_recuperacion.py#L176) | Equipo (pendiente) | Fallo smtp no revela cuenta ni cambia clave | OK | Aprobado |
| CP-CUE-211 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_flujo_cambia_solo_password_revoca_sesion_y_token`](../../cuentas/tests/test_recuperacion.py#L66) | Equipo (pendiente) | Flujo cambia solo password revoca sesión y token | OK | Aprobado |
| CP-CUE-212 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_formulario_y_errores_en_espanol_sin_filtrar_idioma`](../../cuentas/tests/test_recuperacion.py#L88) | Equipo (pendiente) | Formulario y errores en espanol sin filtrar idioma | OK | Aprobado |
| CP-CUE-213 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_inactiva_o_sin_clave_no_recibe_correo`](../../cuentas/tests/test_recuperacion.py#L52) | Equipo (pendiente) | Inactiva o sin clave no recibe correo | OK | Aprobado |
| CP-CUE-214 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_revalida_si_la_cuenta_cambia_antes_de_guardar`](../../cuentas/tests/test_recuperacion.py#L157) | Equipo (pendiente) | Revalida si la cuenta cambia antes de guardar | OK | Aprobado |
| CP-CUE-215 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_solicitud_generica_no_enumera_ni_modifica_identidad`](../../cuentas/tests/test_recuperacion.py#L40) | Equipo (pendiente) | Solicitud generica no enumera ni modifica identidad | OK | Aprobado |
| CP-CUE-216 | Cuentas | [`cuentas.tests.test_recuperacion.RecuperacionTests.test_token_caducado_invalido_y_revocado_no_mutan`](../../cuentas/tests/test_recuperacion.py#L134) | Equipo (pendiente) | Token caducado inválido y revocado no mutan | OK | Aprobado |
| CP-CUE-217 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_bulk_update_rechaza_campos_protegidos_sin_escritura`](../../cuentas/tests/test_revocacion.py#L208) | Equipo (pendiente) | Bulk update rechaza campos protegidos sin escritura | OK | Aprobado |
| CP-CUE-218 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_cada_transicion_incrementa_exactamente_una_version`](../../cuentas/tests/test_revocacion.py#L113) | Equipo (pendiente) | Cada transicion incrementa exactamente una version | OK | Aprobado |
| CP-CUE-219 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_cambio_contrasena_revoca_cookie_anterior`](../../cuentas/tests/test_revocacion.py#L107) | Equipo (pendiente) | Cambio contraseña revoca cookie anterior | OK | Aprobado |
| CP-CUE-220 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_cas_sin_fila_coincidente_falla_sin_persistir`](../../cuentas/tests/test_revocacion.py#L262) | Equipo (pendiente) | Cas sin fila coincidente falla sin persistir | OK | Aprobado |
| CP-CUE-221 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_cookie_con_secret_anterior_no_elude_revocacion`](../../cuentas/tests/test_revocacion.py#L99) | Equipo (pendiente) | Cookie con secret anterior no elude revocacion | OK | Aprobado |
| CP-CUE-222 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_desactivar_revoca_en_siguiente_peticion`](../../cuentas/tests/test_revocacion.py#L79) | Equipo (pendiente) | Desactivar revoca en siguiente peticion | OK | Aprobado |
| CP-CUE-223 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_escritura_masiva_no_protegida_sigue_disponible`](../../cuentas/tests/test_revocacion.py#L219) | Equipo (pendiente) | Escritura masiva no protegida sigue disponible | OK | Aprobado |
| CP-CUE-224 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_estado_excluido_de_guardado_parcial_no_incrementa`](../../cuentas/tests/test_revocacion.py#L128) | Equipo (pendiente) | Estado excluido de guardado parcial no incrementa | OK | Aprobado |
| CP-CUE-225 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_estado_sin_cambio_y_guardado_ordinario_no_incrementan`](../../cuentas/tests/test_revocacion.py#L120) | Equipo (pendiente) | Estado sin cambio y guardado ordinario no incrementan | OK | Aprobado |
| CP-CUE-226 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_fallo_de_guardado_posterior_a_cas_revierte_version`](../../cuentas/tests/test_revocacion.py#L280) | Equipo (pendiente) | Fallo de guardado posterior a cas revierte version | OK | Aprobado |
| CP-CUE-227 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_guardado_completo_obsoleto_no_revive_cookie`](../../cuentas/tests/test_revocacion.py#L175) | Equipo (pendiente) | Guardado completo obsoleto no revive cookie | OK | Aprobado |
| CP-CUE-228 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_guardado_obsoleto_no_reactiva_estado_cambiado`](../../cuentas/tests/test_revocacion.py#L253) | Equipo (pendiente) | Guardado obsoleto no reactiva estado cambiado | OK | Aprobado |
| CP-CUE-229 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_guardado_parcial_valida_estado_persistido_y_no_campos_excluidos`](../../cuentas/tests/test_revocacion.py#L138) | Equipo (pendiente) | Guardado parcial valida estado persistido y no campos excluidos | OK | Aprobado |
| CP-CUE-230 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_hash_cambia_por_version_y_por_contrasena`](../../cuentas/tests/test_revocacion.py#L55) | Equipo (pendiente) | Hash cambia por version y por contraseña | OK | Aprobado |
| CP-CUE-231 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_hash_respeta_secret_explicito_y_claves_de_respaldo`](../../cuentas/tests/test_revocacion.py#L63) | Equipo (pendiente) | Hash respeta secret explicito y claves de respaldo | OK | Aprobado |
| CP-CUE-232 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_instancia_nueva_con_pk_existente_no_reinicia_version`](../../cuentas/tests/test_revocacion.py#L292) | Equipo (pendiente) | Instancia nueva con pk existente no reinicia version | OK | Aprobado |
| CP-CUE-233 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_reactivar_no_revive_dos_cookies_sin_peticion_intermedia`](../../cuentas/tests/test_revocacion.py#L85) | Equipo (pendiente) | Reactivar no revive dos cookies sin peticion intermedia | OK | Aprobado |
| CP-CUE-234 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_rollback_revierte_estado_version_y_mantiene_sesion`](../../cuentas/tests/test_revocacion.py#L239) | Equipo (pendiente) | Rollback revierte estado version y mantiene sesión | OK | Aprobado |
| CP-CUE-235 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_rotacion_secret_con_respaldo_conserva_sesion_valida`](../../cuentas/tests/test_revocacion.py#L72) | Equipo (pendiente) | Rotacion secret con respaldo conserva sesión valida | OK | Aprobado |
| CP-CUE-236 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_transicion_obsoleta_incrementa_version_autoritativa`](../../cuentas/tests/test_revocacion.py#L187) | Equipo (pendiente) | Transicion obsoleta incrementa version autoritativa | OK | Aprobado |
| CP-CUE-237 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_update_rechaza_campos_protegidos_sin_escritura`](../../cuentas/tests/test_revocacion.py#L198) | Equipo (pendiente) | Update rechaza campos protegidos sin escritura | OK | Aprobado |
| CP-CUE-238 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_validacion_fallida_no_persiste_estado_ni_version`](../../cuentas/tests/test_revocacion.py#L229) | Equipo (pendiente) | Validación fallida no persiste estado ni version | OK | Aprobado |
| CP-CUE-239 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_version_manipulada_en_guardado_parcial_no_se_persiste`](../../cuentas/tests/test_revocacion.py#L165) | Equipo (pendiente) | Version manipulada en guardado parcial no se persiste | OK | Aprobado |
| CP-CUE-240 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_version_manipulada_no_se_persiste_ni_restaura_hash`](../../cuentas/tests/test_revocacion.py#L150) | Equipo (pendiente) | Version manipulada no se persiste ni restaura hash | OK | Aprobado |
| CP-CUE-241 | Cuentas | [`cuentas.tests.test_revocacion.RevocacionSesionTests.test_version_persistida_entera_no_editable`](../../cuentas/tests/test_revocacion.py#L45) | Equipo (pendiente) | Version persistida entera no editable | OK | Aprobado |

## Matriz resumen — Organización

25 métodos; todos aprobados.

| ID | Módulo | Caso de prueba | Responsable | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| CP-ORG-003 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_crea_solo_dos_catalogos_y_repite_sin_guardar_ni_sobrescribir`](../../organizacion/tests/test_catalogos_demo.py#L50) | Equipo (pendiente) | Crea solo dos catalogos y repite sin guardar ni sobrescribir | OK | Aprobado |
| CP-ORG-004 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_duplicados_de_cualquier_muestra_abortan_antes_de_crear`](../../organizacion/tests/test_catalogos_demo.py#L82) | Equipo (pendiente) | Duplicados de cualquier muestra abortan antes de crear | OK | Aprobado |
| CP-ORG-005 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_error_de_programacion_no_se_oculta`](../../organizacion/tests/test_catalogos_demo.py#L124) | Equipo (pendiente) | Error de programacion no se oculta | OK | Aprobado |
| CP-ORG-006 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_esquema_no_disponible_da_ayuda_sin_detalles_sql`](../../organizacion/tests/test_catalogos_demo.py#L117) | Equipo (pendiente) | Esquema no disponible da ayuda sin detalles sql | OK | Aprobado |
| CP-ORG-007 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_fallo_en_segunda_creacion_revierte_primera_y_no_expone_detalles`](../../organizacion/tests/test_catalogos_demo.py#L98) | Equipo (pendiente) | Fallo en segunda creación revierte primera y no expone detalles | OK | Aprobado |
| CP-ORG-008 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_fuera_de_debug_no_consulta_ni_muta_incluso_con_confirmacion`](../../organizacion/tests/test_catalogos_demo.py#L44) | Equipo (pendiente) | Fuera de debug no consulta ni muta incluso con confirmacion | OK | Aprobado |
| CP-ORG-009 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_reutiliza_una_muestra_existente_y_crea_solo_la_faltante`](../../organizacion/tests/test_catalogos_demo.py#L73) | Equipo (pendiente) | Reutiliza una muestra existente y crea solo la faltante | OK | Aprobado |
| CP-ORG-010 | Organización | [`organizacion.tests.test_catalogos_demo.PruebasCatalogosDemo.test_sin_confirmacion_no_consulta_ni_muta_catalogos`](../../organizacion/tests/test_catalogos_demo.py#L37) | Equipo (pendiente) | Sin confirmacion no consulta ni muta catalogos | OK | Aprobado |
| CP-ORG-011 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_admin_can_render_forms_and_lists_but_state_changes_require_post`](../../organizacion/tests/test_integracion.py#L61) | Equipo (pendiente) | Administrador visualiza; cambios de estado requieren POST | OK | Aprobado |
| CP-ORG-002 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_admin_crud_preserves_names_duplicates_and_references`](../../organizacion/tests/test_integracion.py#L123) | Equipo (pendiente) | Cumplir CP-ORG-002 (ver ficha) | OK | Aprobado |
| CP-ORG-012 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_all_routes_reject_anonymous_without_changes`](../../organizacion/tests/test_integracion.py#L33) | Equipo (pendiente) | Anónimos redirigidos sin cambios | OK | Aprobado |
| CP-ORG-001 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_all_routes_reject_other_roles_and_inactive_admin`](../../organizacion/tests/test_integracion.py#L43) | Equipo (pendiente) | Cumplir CP-ORG-001 (ver ficha) | OK | Aprobado |
| CP-ORG-013 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_csrf_rejects_missing_and_invalid_tokens_without_changes`](../../organizacion/tests/test_integracion.py#L70) | Equipo (pendiente) | CSRF ausente o inválido: rechazo sin cambios | OK | Aprobado |
| CP-ORG-014 | Organización | [`organizacion.tests.test_integracion.OrganizacionIntegrationTests.test_csrf_state_changes_preserve_assigned_users_and_catalogs`](../../organizacion/tests/test_integracion.py#L85) | Equipo (pendiente) | POST CSRF cambia estado y conserva referencias | OK | Aprobado |
| CP-ORG-015 | Organización | [`organizacion.tests.test_integracion.OrganizationMigrationTests.test_incremental_migration_preserves_existing_catalogs_and_user_references`](../../organizacion/tests/test_integracion.py#L155) | Equipo (pendiente) | Migración conserva catálogos y referencias de usuarios | OK | Aprobado |
| CP-ORG-016 | Organización | [`organizacion.tests.test_navegacion.NavegacionOrganizacionTests.test_administrador_navega_desde_inicio_listados_y_formularios`](../../organizacion/tests/test_navegacion.py#L60) | Equipo (pendiente) | Administrador navega desde inicio listados y formularios | OK | Aprobado |
| CP-ORG-017 | Organización | [`organizacion.tests.test_navegacion.NavegacionOrganizacionTests.test_conserva_usuarios_marca_y_menus_pendientes`](../../organizacion/tests/test_navegacion.py#L78) | Equipo (pendiente) | Conserva usuarios marca y menus pendientes | OK | Aprobado |
| CP-ORG-018 | Organización | [`organizacion.tests.test_navegacion.NavegacionOrganizacionTests.test_otros_roles_no_reciben_destinos_de_organizacion`](../../organizacion/tests/test_navegacion.py#L95) | Equipo (pendiente) | Otros roles no reciben destinos de organizacion | OK | Aprobado |
| CP-ORG-019 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_cargo_rechaza_nombre_vacio_en_validacion_y_guardado`](../../organizacion/tests/test_catalogos_identidad.py#L44) | Equipo (pendiente) | Cargo rechaza nombre vacío en validación y guardado | OK | Aprobado |
| CP-ORG-020 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_cargo_tiene_nombre_obligatorio_de_150_caracteres`](../../organizacion/tests/test_catalogos_identidad.py#L30) | Equipo (pendiente) | Cargo tiene nombre obligatorio de 150 caracteres | OK | Aprobado |
| CP-ORG-021 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_cargo_valida_limite_y_no_impone_unicidad`](../../organizacion/tests/test_catalogos_identidad.py#L63) | Equipo (pendiente) | Cargo valida limite y no impone unicidad | OK | Aprobado |
| CP-ORG-022 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_catalogos_sin_referencias_pueden_borrarse`](../../organizacion/tests/test_catalogos_identidad.py#L72) | Equipo (pendiente) | Catalogos sin referencias pueden borrarse | OK | Aprobado |
| CP-ORG-023 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_delegacion_rechaza_nombre_vacio_en_validacion_y_guardado`](../../organizacion/tests/test_catalogos_identidad.py#L34) | Equipo (pendiente) | Delegación rechaza nombre vacío en validación y guardado | OK | Aprobado |
| CP-ORG-024 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_delegacion_tiene_nombre_obligatorio_de_150_caracteres`](../../organizacion/tests/test_catalogos_identidad.py#L26) | Equipo (pendiente) | Delegación tiene nombre obligatorio de 150 caracteres | OK | Aprobado |
| CP-ORG-025 | Organización | [`organizacion.tests.test_catalogos_identidad.CatalogosIdentidadTests.test_delegacion_valida_limite_y_no_impone_unicidad`](../../organizacion/tests/test_catalogos_identidad.py#L54) | Equipo (pendiente) | Delegación valida limite y no impone unicidad | OK | Aprobado |

## Matriz resumen — Indicadores

14 métodos; todos aprobados.

| ID | Módulo | Caso de prueba | Responsable | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| CP-IND-003 | Indicadores | [`indicadores.tests.test_asignaciones_inactivas.AsignacionesItemTests.test_admin_ambos_campos_alta_edicion_y_opciones_sin_mutar`](../../indicadores/tests/test_asignaciones_inactivas.py#L27) | Equipo (pendiente) | Admin ambos campos alta edición y opciones sin mutar | OK | Aprobado |
| CP-IND-004 | Indicadores | [`indicadores.tests.test_asignaciones_inactivas.AsignacionesItemTests.test_admin_rechaza_post_inactivo`](../../indicadores/tests/test_asignaciones_inactivas.py#L10) | Equipo (pendiente) | Admin rechaza post inactivo | OK | Aprobado |
| CP-IND-005 | Indicadores | [`indicadores.tests.test_asignaciones_inactivas.AsignacionesItemTests.test_cache_activa_no_bypassa`](../../indicadores/tests/test_asignaciones_inactivas.py#L84) | Equipo (pendiente) | Cache activa no bypassa | OK | Aprobado |
| CP-IND-006 | Indicadores | [`indicadores.tests.test_asignaciones_inactivas.AsignacionesItemTests.test_catalogos`](../../indicadores/tests/test_asignaciones_inactivas.py#L93) | Equipo (pendiente) | Rechaza relaciones inactivas nuevas; conserva relación histórica y nombre editado; admite reasignación tras activar. | OK | Aprobado |
| CP-IND-007 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_cargo_ajeno_y_item_inactivo`](../../indicadores/tests/test_gestion.py#L144) | Equipo (pendiente) | Cargo ajeno y item inactivo | OK | Aprobado |
| CP-IND-001 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_crear_y_redistribuir`](../../indicadores/tests/test_gestion.py#L33) | Equipo (pendiente) | Cumplir CP-IND-001 (ver ficha) | OK | Aprobado |
| CP-IND-008 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_historia_y_referencias`](../../indicadores/tests/test_gestion.py#L72) | Equipo (pendiente) | Rechazos sin cambios; redistribución conserva historia, referencias y aprobaciones; renombrar ítem existente devuelve 400. | OK | Aprobado |
| CP-IND-009 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_identificador_opcional_positivo`](../../indicadores/tests/test_gestion.py#L117) | Equipo (pendiente) | Meta 0, -1 o 999: 400 sin cambios; identificador vacío: 302 y dos metas. | OK | Aprobado |
| CP-IND-002 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_invalidos_atomicos`](../../indicadores/tests/test_gestion.py#L44) | Equipo (pendiente) | Cumplir CP-IND-002 (ver ficha) | OK | Aprobado |
| CP-IND-010 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_nombres_existentes_solo_lectura`](../../indicadores/tests/test_gestion.py#L131) | Equipo (pendiente) | Nombres existentes solo lectura | OK | Aprobado |
| CP-IND-011 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_periodos`](../../indicadores/tests/test_gestion.py#L191) | Equipo (pendiente) | Delegado: 403; administrador cierra/crea con 302; apertura duplicada, solapamiento, acción e identificador inválidos: 400. | OK | Aprobado |
| CP-IND-012 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_revocacion_y_delegacion_inactiva`](../../indicadores/tests/test_gestion.py#L163) | Equipo (pendiente) | Revocacion y delegación inactiva | OK | Aprobado |
| CP-IND-013 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_roles_y_catalogos`](../../indicadores/tests/test_gestion.py#L58) | Equipo (pendiente) | Roles distintos de Delegado: 403; cargo inactivo: 400; sin cambios en ambos casos. | OK | Aprobado |
| CP-IND-014 | Indicadores | [`indicadores.tests.test_gestion.GestionTests.test_validadores_previos_y_navegacion`](../../indicadores/tests/test_gestion.py#L174) | Equipo (pendiente) | Validadores previos y navegacion | OK | Aprobado |

## Matriz resumen — Actividades

129 métodos; todos aprobados.

| ID | Módulo | Caso de prueba | Responsable | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| CP-ACT-003 | Actividades | [`actividades.tests.test_actividad.AvanceDesdeActividades.test_actividad_sin_evidencia_no_suma`](../../actividades/tests/test_actividad.py#L131) | Equipo (pendiente) | Actividad sin evidencia no suma | OK | Aprobado |
| CP-ACT-004 | Actividades | [`actividades.tests.test_actividad.AvanceDesdeActividades.test_aprobar_tras_correccion_cuenta_una_sola_vez`](../../actividades/tests/test_actividad.py#L142) | Equipo (pendiente) | Aprobar tras corrección cuenta una sola vez | OK | Aprobado |
| CP-ACT-005 | Actividades | [`actividades.tests.test_actividad.AvanceDesdeActividades.test_no_cuenta_fuera_del_periodo_consultado`](../../actividades/tests/test_actividad.py#L135) | Equipo (pendiente) | No cuenta fuera del período consultado | OK | Aprobado |
| CP-ACT-006 | Actividades | [`actividades.tests.test_actividad.AvanceDesdeActividades.test_solo_las_aprobadas_suman`](../../actividades/tests/test_actividad.py#L122) | Equipo (pendiente) | Solo las aprobadas suman | OK | Aprobado |
| CP-ACT-007 | Actividades | [`actividades.tests.test_actividad.CodigoDeActividad.test_codigo_es_inmutable`](../../actividades/tests/test_actividad.py#L71) | Equipo (pendiente) | Código es inmutable | OK | Aprobado |
| CP-ACT-008 | Actividades | [`actividades.tests.test_actividad.CodigoDeActividad.test_codigo_tiene_formato_y_es_unico`](../../actividades/tests/test_actividad.py#L65) | Equipo (pendiente) | Código tiene formato y es único | OK | Aprobado |
| CP-ACT-009 | Actividades | [`actividades.tests.test_actividad.CodigoDeActividad.test_editar_otros_campos_conserva_el_codigo`](../../actividades/tests/test_actividad.py#L80) | Equipo (pendiente) | Editar otros campos conserva el código | OK | Aprobado |
| CP-ACT-010 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_guarda_actividad_valida_con_los_datos_del_registro`](../../actividades/tests/test_actividad.py#L15) | Equipo (pendiente) | Guarda actividad valida con los datos del registro | OK | Aprobado |
| CP-ACT-011 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_a_quien_no_es_funcionario`](../../actividades/tests/test_actividad.py#L23) | Equipo (pendiente) | Rechaza a quien no es funcionario | OK | Aprobado |
| CP-ACT-012 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_descripcion_vacia_y_telefono_invalido`](../../actividades/tests/test_actividad.py#L55) | Equipo (pendiente) | Rechaza descripcion vacia y telefono inválido | OK | Aprobado |
| CP-ACT-013 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_fecha_fuera_del_periodo_abierto`](../../actividades/tests/test_actividad.py#L44) | Equipo (pendiente) | Rechaza fecha fuera del período abierto | OK | Aprobado |
| CP-ACT-002 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_item_de_otro_cargo_o_de_otra_delegacion`](../../actividades/tests/test_actividad.py#L30) | Equipo (pendiente) | Cumplir CP-ACT-002 (ver ficha) | OK | Aprobado |
| CP-ACT-014 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_item_inactivo`](../../actividades/tests/test_actividad.py#L37) | Equipo (pendiente) | Rechaza item inactivo | OK | Aprobado |
| CP-ACT-015 | Actividades | [`actividades.tests.test_actividad.CrearActividad.test_rechaza_si_no_hay_periodo_abierto`](../../actividades/tests/test_actividad.py#L49) | Equipo (pendiente) | Rechaza si no hay período abierto | OK | Aprobado |
| CP-ACT-016 | Actividades | [`actividades.tests.test_actividad.PuedeEditar.test_dueno_edita_si_no_hay_evidencia_o_fue_rechazada`](../../actividades/tests/test_actividad.py#L90) | Equipo (pendiente) | Dueño edita si no hay evidencia o fue rechazada | OK | Aprobado |
| CP-ACT-017 | Actividades | [`actividades.tests.test_actividad.PuedeEditar.test_nadie_mas_edita_ni_siquiera_el_delegado`](../../actividades/tests/test_actividad.py#L99) | Equipo (pendiente) | Nadie mas edita ni siquiera el delegado | OK | Aprobado |
| CP-ACT-018 | Actividades | [`actividades.tests.test_actividad.PuedeEditar.test_no_edita_una_actividad_aprobada`](../../actividades/tests/test_actividad.py#L107) | Equipo (pendiente) | No edita una actividad aprobada | OK | Aprobado |
| CP-ACT-019 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_asigna_solo_actividad_canonica`](../../actividades/tests/test_asignacion.py#L102) | Equipo (pendiente) | Asigna solo actividad canónica | OK | Aprobado |
| CP-ACT-020 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_conflictos_entrega_no_mutan`](../../actividades/tests/test_asignacion.py#L73) | Equipo (pendiente) | Conflictos entrega no mutan | OK | Aprobado |
| CP-ACT-021 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_entrega_protegida_y_validada`](../../actividades/tests/test_asignacion.py#L173) | Equipo (pendiente) | Entrega protegida y validada | OK | Aprobado |
| CP-ACT-022 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_entrega_revision_y_correccion_canonicas`](../../actividades/tests/test_asignacion.py#L154) | Equipo (pendiente) | Entrega revisión y corrección canonicas | OK | Aprobado |
| CP-ACT-023 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_imagen_invalida_no_muta_y_foto_real_se_acepta`](../../actividades/tests/test_asignacion.py#L18) | Equipo (pendiente) | Imagen invalida no muta y foto real se acepta | OK | Aprobado |
| CP-ACT-024 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_items_y_periodo`](../../actividades/tests/test_asignacion.py#L132) | Equipo (pendiente) | Ítems incompatibles/inactivos y fechas/períodos inválidos: 200; sin actividades, evidencias ni validaciones. | OK | Aprobado |
| CP-ACT-025 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_limites_inclusivos_y_aprobacion_falsificada`](../../actividades/tests/test_asignacion.py#L50) | Equipo (pendiente) | Límites inclusivos y aprobacion falsificada | OK | Aprobado |
| CP-ACT-026 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_rechaza_destinatarios_fuera_de_alcance`](../../actividades/tests/test_asignacion.py#L113) | Equipo (pendiente) | Rechaza destinatarios fuera de alcance | OK | Aprobado |
| CP-ACT-027 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_registro_previo_sigue_exigiendo_foto`](../../actividades/tests/test_asignacion.py#L190) | Equipo (pendiente) | Registro previo sigue exigiendo foto | OK | Aprobado |
| CP-ACT-028 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_roles_no_autorizados`](../../actividades/tests/test_asignacion.py#L127) | Equipo (pendiente) | Funcionario, Coordinador y Administrador reciben 403; actividades, evidencias y validaciones permanecen vacías. | OK | Aprobado |
| CP-ACT-029 | Actividades | [`actividades.tests.test_asignacion.AsignacionTests.test_sesiones_revocadas_no_mutan`](../../actividades/tests/test_asignacion.py#L30) | Equipo (pendiente) | Sesiones revocadas no mutan | OK | Aprobado |
| CP-ACT-030 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_callback_failure_closes_connections_and_propagates`](../../actividades/tests/test_browser_runner.py#L49) | Equipo (pendiente) | Callback failure closes connections and propagates | OK | Aprobado |
| CP-ACT-031 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_callback_leaves_running_loop_and_closes_worker_connections`](../../actividades/tests/test_browser_runner.py#L25) | Equipo (pendiente) | Callback leaves running loop and closes worker connections | OK | Aprobado |
| CP-ACT-032 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_help_has_no_runtime_side_effects`](../../actividades/tests/test_browser_runner.py#L105) | Equipo (pendiente) | Help has no runtime side effects | OK | Aprobado |
| CP-ACT-033 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_missing_source_never_created`](../../actividades/tests/test_browser_runner.py#L95) | Equipo (pendiente) | Missing source never created | OK | Aprobado |
| CP-ACT-034 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_readonly_backup_is_independent_and_preserves_source`](../../actividades/tests/test_browser_runner.py#L66) | Equipo (pendiente) | Readonly backup is independent and preserves source | OK | Aprobado |
| CP-ACT-035 | Actividades | [`actividades.tests.test_browser_runner.BrowserRunnerSafetyTests.test_same_path_rejected_without_mutation`](../../actividades/tests/test_browser_runner.py#L84) | Equipo (pendiente) | Same path rejected without mutation | OK | Aprobado |
| CP-ACT-036 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_anonimo_es_enviado_al_acceso`](../../actividades/tests/test_busqueda.py#L73) | Equipo (pendiente) | Anónimo es enviado al acceso | OK | Aprobado |
| CP-ACT-037 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_coordinador_y_administrador_reciben_403`](../../actividades/tests/test_busqueda.py#L78) | Equipo (pendiente) | Coordinador y administrador reciben 403 | OK | Aprobado |
| CP-ACT-038 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_el_delegado_de_otra_delegacion_no_la_encuentra`](../../actividades/tests/test_busqueda.py#L43) | Equipo (pendiente) | El delegado de otra delegación no la encuentra | OK | Aprobado |
| CP-ACT-039 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_el_delegado_encuentra_actividades_de_su_delegacion`](../../actividades/tests/test_busqueda.py#L28) | Equipo (pendiente) | El delegado encuentra actividades de su delegación | OK | Aprobado |
| CP-ACT-040 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_el_funcionario_encuentra_su_actividad`](../../actividades/tests/test_busqueda.py#L14) | Equipo (pendiente) | El funcionario encuentra su actividad | OK | Aprobado |
| CP-ACT-041 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_el_funcionario_no_encuentra_la_de_un_companero`](../../actividades/tests/test_busqueda.py#L34) | Equipo (pendiente) | El funcionario no encuentra la de un compañero | OK | Aprobado |
| CP-ACT-042 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_el_resultado_enlaza_a_la_foto_y_el_delegado_tambien_a_revisar`](../../actividades/tests/test_busqueda.py#L62) | Equipo (pendiente) | El resultado enlaza a la foto y el delegado también… | OK | Aprobado |
| CP-ACT-043 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_ignora_mayusculas_y_espacios`](../../actividades/tests/test_busqueda.py#L22) | Equipo (pendiente) | Ignora mayúsculas y espacios | OK | Aprobado |
| CP-ACT-044 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_sin_codigo_solo_muestra_el_formulario`](../../actividades/tests/test_busqueda.py#L56) | Equipo (pendiente) | Sin código solo muestra el formulario | OK | Aprobado |
| CP-ACT-045 | Actividades | [`actividades.tests.test_busqueda.BuscarPorCodigo.test_un_codigo_inexistente_responde_igual_que_uno_ajeno`](../../actividades/tests/test_busqueda.py#L50) | Equipo (pendiente) | Un código inexistente responde igual que uno ajeno | OK | Aprobado |
| CP-ACT-046 | Actividades | [`actividades.tests.test_decisiones.DecisionesDeEvidencia.test_correccion_desactualizada_no_reemplaza_pendiente_ni_aprobada`](../../actividades/tests/test_decisiones.py#L69) | Equipo (pendiente) | Corrección desactualizada no reemplaza pendiente ni aprobada | OK | Aprobado |
| CP-ACT-047 | Actividades | [`actividades.tests.test_decisiones.DecisionesDeEvidencia.test_correccion_preserva_validacion_y_propiedad`](../../actividades/tests/test_decisiones.py#L85) | Equipo (pendiente) | Corrección preserva validación y propiedad | OK | Aprobado |
| CP-ACT-048 | Actividades | [`actividades.tests.test_decisiones.DecisionesDeEvidencia.test_el_autor_no_valida_su_evidencia_al_cambiar_a_delegado`](../../actividades/tests/test_decisiones.py#L36) | Equipo (pendiente) | El autor no valida su evidencia al cambiar a delegado | OK | Aprobado |
| CP-ACT-049 | Actividades | [`actividades.tests.test_decisiones.DecisionesDeEvidencia.test_el_rechazo_registra_la_fecha_de_decision`](../../actividades/tests/test_decisiones.py#L52) | Equipo (pendiente) | El rechazo registra la fecha de decision | OK | Aprobado |
| CP-ACT-050 | Actividades | [`actividades.tests.test_decisiones.DecisionesDeEvidencia.test_una_instancia_desactualizada_no_puede_resolver_de_nuevo`](../../actividades/tests/test_decisiones.py#L17) | Equipo (pendiente) | Una instancia desactualizada no puede resolver de nuevo | OK | Aprobado |
| CP-ACT-051 | Actividades | [`actividades.tests.test_evidencia.Aprobar.test_deja_registro_en_el_historial`](../../actividades/tests/test_evidencia.py#L49) | Equipo (pendiente) | Deja registro en el historial | OK | Aprobado |
| CP-ACT-052 | Actividades | [`actividades.tests.test_evidencia.Aprobar.test_el_delegado_de_la_misma_delegacion_aprueba`](../../actividades/tests/test_evidencia.py#L39) | Equipo (pendiente) | El delegado de la misma delegación aprueba | OK | Aprobado |
| CP-ACT-053 | Actividades | [`actividades.tests.test_evidencia.Corregir.test_el_dueno_reenvia_una_evidencia_rechazada`](../../actividades/tests/test_evidencia.py#L152) | Equipo (pendiente) | El dueño reenvia una evidencia rechazada | OK | Aprobado |
| CP-ACT-054 | Actividades | [`actividades.tests.test_evidencia.Corregir.test_no_se_corrige_una_aprobada`](../../actividades/tests/test_evidencia.py#L174) | Equipo (pendiente) | No se corrige una aprobada | OK | Aprobado |
| CP-ACT-055 | Actividades | [`actividades.tests.test_evidencia.Corregir.test_solo_el_dueno_y_solo_si_fue_rechazada`](../../actividades/tests/test_evidencia.py#L164) | Equipo (pendiente) | Solo el dueño y solo si fue rechazada | OK | Aprobado |
| CP-ACT-056 | Actividades | [`actividades.tests.test_evidencia.EstadoInicial.test_nace_pendiente_y_sin_validador`](../../actividades/tests/test_evidencia.py#L13) | Equipo (pendiente) | Nace pendiente y sin validador | OK | Aprobado |
| CP-ACT-057 | Actividades | [`actividades.tests.test_evidencia.EstadoInicial.test_rechaza_archivo_con_formato_no_permitido`](../../actividades/tests/test_evidencia.py#L30) | Equipo (pendiente) | Rechaza archivo con formato no permitido | OK | Aprobado |
| CP-ACT-058 | Actividades | [`actividades.tests.test_evidencia.EstadoInicial.test_una_actividad_tiene_una_sola_evidencia`](../../actividades/tests/test_evidencia.py#L21) | Equipo (pendiente) | Una actividad tiene una sola evidencia | OK | Aprobado |
| CP-ACT-059 | Actividades | [`actividades.tests.test_evidencia.HistorialInmutable.test_un_registro_de_validacion_no_se_edita_ni_se_borra`](../../actividades/tests/test_evidencia.py#L182) | Equipo (pendiente) | Un registro de validación no se edita ni se borra | OK | Aprobado |
| CP-ACT-060 | Actividades | [`actividades.tests.test_evidencia.NoSeResuelveDosVeces.test_una_evidencia_resuelta_no_se_vuelve_a_aprobar_ni_rechazar`](../../actividades/tests/test_evidencia.py#L137) | Equipo (pendiente) | Una evidencia resuelta no se vuelve a aprobar ni rechazar | OK | Aprobado |
| CP-ACT-061 | Actividades | [`actividades.tests.test_evidencia.QuienPuedeValidar.test_deniega_a_quien_no_es_el_delegado_de_la_delegacion`](../../actividades/tests/test_evidencia.py#L91) | Equipo (pendiente) | Deniega a quien no es el delegado de la delegación | OK | Aprobado |
| CP-ACT-062 | Actividades | [`actividades.tests.test_evidencia.QuienPuedeValidar.test_deniega_a_un_anonimo`](../../actividades/tests/test_evidencia.py#L127) | Equipo (pendiente) | Deniega a un anónimo | OK | Aprobado |
| CP-ACT-063 | Actividades | [`actividades.tests.test_evidencia.QuienPuedeValidar.test_deniega_a_un_delegado_inactivo`](../../actividades/tests/test_evidencia.py#L110) | Equipo (pendiente) | Deniega a un delegado inactivo | OK | Aprobado |
| CP-ACT-064 | Actividades | [`actividades.tests.test_evidencia.QuienPuedeValidar.test_no_confia_en_un_rol_obsoleto_en_memoria`](../../actividades/tests/test_evidencia.py#L119) | Equipo (pendiente) | No confia en un rol obsoleto en memoria | OK | Aprobado |
| CP-ACT-065 | Actividades | [`actividades.tests.test_evidencia.QuienPuedeValidar.test_otro_funcionario_tampoco_valida_a_su_companero`](../../actividades/tests/test_evidencia.py#L102) | Equipo (pendiente) | Otro funcionario tampoco valida a su compañero | OK | Aprobado |
| CP-ACT-066 | Actividades | [`actividades.tests.test_evidencia.Rechazar.test_rechazar_exige_motivo`](../../actividades/tests/test_evidencia.py#L70) | Equipo (pendiente) | Rechazar exige motivo | OK | Aprobado |
| CP-ACT-067 | Actividades | [`actividades.tests.test_evidencia.Rechazar.test_rechazar_guarda_motivo_y_historial`](../../actividades/tests/test_evidencia.py#L58) | Equipo (pendiente) | Rechazar guarda motivo y historial | OK | Aprobado |
| CP-ACT-068 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_coordinador_y_administrador_no_entran`](../../actividades/tests/test_historial.py#L129) | Equipo (pendiente) | Coordinador y administrador no entran | OK | Aprobado |
| CP-ACT-069 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_detalle_de_una_actividad_solo_para_su_alcance`](../../actividades/tests/test_historial.py#L136) | Equipo (pendiente) | Detalle de una actividad solo para su alcance | OK | Aprobado |
| CP-ACT-070 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_el_delegado_ve_su_delegacion_y_no_la_ajena`](../../actividades/tests/test_historial.py#L114) | Equipo (pendiente) | El delegado ve su delegación y no la ajena | OK | Aprobado |
| CP-ACT-071 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_el_funcionario_ve_solo_sus_cambios`](../../actividades/tests/test_historial.py#L107) | Equipo (pendiente) | El funcionario ve solo sus cambios | OK | Aprobado |
| CP-ACT-072 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_el_historial_no_expone_fotos`](../../actividades/tests/test_historial.py#L145) | Equipo (pendiente) | El historial no expone fotos | OK | Aprobado |
| CP-ACT-073 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_filtros_por_codigo_y_por_tipo_de_cambio`](../../actividades/tests/test_historial.py#L120) | Equipo (pendiente) | Filtros por código y por tipo de cambio | OK | Aprobado |
| CP-ACT-074 | Actividades | [`actividades.tests.test_historial.PantallasDelHistorialTests.test_flujo_completo_por_las_pantallas_deja_su_historial`](../../actividades/tests/test_historial.py#L150) | Equipo (pendiente) | Flujo completo por las pantallas deja su historial | OK | Aprobado |
| CP-ACT-075 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_aprobar_deja_quien_y_cuando`](../../actividades/tests/test_historial.py#L33) | Equipo (pendiente) | Aprobar deja quien y cuando | OK | Aprobado |
| CP-ACT-076 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_asignar_y_entrega_posterior`](../../actividades/tests/test_historial.py#L52) | Equipo (pendiente) | Asignar y entrega posterior | OK | Aprobado |
| CP-ACT-077 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_crear_una_actividad_deja_un_solo_cambio`](../../actividades/tests/test_historial.py#L21) | Equipo (pendiente) | Crear una actividad deja un solo cambio | OK | Aprobado |
| CP-ACT-078 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_el_registro_no_se_edita_ni_se_borra`](../../actividades/tests/test_historial.py#L79) | Equipo (pendiente) | El registro no se edita ni se borra | OK | Aprobado |
| CP-ACT-079 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_guardar_sin_cambios_no_registra_nada`](../../actividades/tests/test_historial.py#L74) | Equipo (pendiente) | Guardar sin cambios no registra nada | OK | Aprobado |
| CP-ACT-080 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_la_evidencia_se_registra_al_entregarla`](../../actividades/tests/test_historial.py#L28) | Equipo (pendiente) | La evidencia se registra al entregarla | OK | Aprobado |
| CP-ACT-081 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_modificar_datos_registra_el_antes_y_el_despues`](../../actividades/tests/test_historial.py#L63) | Equipo (pendiente) | Modificar datos registra el antes y el despues | OK | Aprobado |
| CP-ACT-082 | Actividades | [`actividades.tests.test_historial.RegistroDeCambiosTests.test_rechazar_guarda_el_motivo_y_corregir_vuelve_a_registrar`](../../actividades/tests/test_historial.py#L40) | Equipo (pendiente) | Rechazar guarda el motivo y corregir vuelve a registrar | OK | Aprobado |
| CP-ACT-083 | Actividades | [`actividades.tests.test_integracion.IntegracionActividades.test_registrar_rechazar_corregir_y_aprobar_con_permisos`](../../actividades/tests/test_integracion.py#L33) | Equipo (pendiente) | Registrar rechazar corregir y aprobar con permisos | OK | Aprobado |
| CP-ACT-084 | Actividades | [`actividades.tests.test_navegacion.NavegacionActividadesTests.test_delegado_accede_a_validacion_e_historial`](../../actividades/tests/test_navegacion.py#L64) | Equipo (pendiente) | Delegado accede a validación e historial | OK | Aprobado |
| CP-ACT-085 | Actividades | [`actividades.tests.test_navegacion.NavegacionActividadesTests.test_delegado_conserva_cuenta_y_salida_post`](../../actividades/tests/test_navegacion.py#L95) | Equipo (pendiente) | Delegado conserva cuenta y salida post | OK | Aprobado |
| CP-ACT-086 | Actividades | [`actividades.tests.test_navegacion.NavegacionActividadesTests.test_funcionario_accede_a_registro_y_actividades`](../../actividades/tests/test_navegacion.py#L54) | Equipo (pendiente) | Funcionario accede a registro y actividades | OK | Aprobado |
| CP-ACT-087 | Actividades | [`actividades.tests.test_navegacion.NavegacionActividadesTests.test_funcionario_conserva_cuenta_y_salida_post`](../../actividades/tests/test_navegacion.py#L92) | Equipo (pendiente) | Funcionario conserva cuenta y salida post | OK | Aprobado |
| CP-ACT-088 | Actividades | [`actividades.tests.test_paginacion.PaginacionDeActividadesTests.test_cola_de_validacion`](../../actividades/tests/test_paginacion.py#L32) | Equipo (pendiente) | Paginación: tamaños de página esperados | OK | Aprobado |
| CP-ACT-089 | Actividades | [`actividades.tests.test_paginacion.PaginacionDeActividadesTests.test_historial_de_cambios`](../../actividades/tests/test_paginacion.py#L45) | Equipo (pendiente) | Paginación: tamaños de página esperados | OK | Aprobado |
| CP-ACT-090 | Actividades | [`actividades.tests.test_paginacion.PaginacionDeActividadesTests.test_historial_de_validaciones`](../../actividades/tests/test_paginacion.py#L38) | Equipo (pendiente) | Paginación: tamaños de página esperados | OK | Aprobado |
| CP-ACT-091 | Actividades | [`actividades.tests.test_paginacion.PaginacionDeActividadesTests.test_mis_actividades`](../../actividades/tests/test_paginacion.py#L25) | Equipo (pendiente) | Paginación: tamaños de página esperados | OK | Aprobado |
| CP-ACT-092 | Actividades | [`actividades.tests.test_periodo_cerrado.PeriodoCerrado.test_al_reabrir_el_periodo_se_puede_resolver`](../../actividades/tests/test_periodo_cerrado.py#L50) | Equipo (pendiente) | Al reabrir el período se puede resolver | OK | Aprobado |
| CP-ACT-093 | Actividades | [`actividades.tests.test_periodo_cerrado.PeriodoCerrado.test_la_vista_responde_409_y_no_cambia_nada`](../../actividades/tests/test_periodo_cerrado.py#L66) | Equipo (pendiente) | La vista responde 409 y no cambia nada | OK | Aprobado |
| CP-ACT-094 | Actividades | [`actividades.tests.test_periodo_cerrado.PeriodoCerrado.test_lo_aprobado_antes_del_cierre_sigue_contando`](../../actividades/tests/test_periodo_cerrado.py#L58) | Equipo (pendiente) | Lo aprobado antes del cierre sigue contando | OK | Aprobado |
| CP-ACT-095 | Actividades | [`actividades.tests.test_periodo_cerrado.PeriodoCerrado.test_no_se_aprueba_en_un_periodo_cerrado`](../../actividades/tests/test_periodo_cerrado.py#L32) | Equipo (pendiente) | No se aprueba en un período cerrado | OK | Aprobado |
| CP-ACT-096 | Actividades | [`actividades.tests.test_periodo_cerrado.PeriodoCerrado.test_no_se_rechaza_en_un_periodo_cerrado`](../../actividades/tests/test_periodo_cerrado.py#L41) | Equipo (pendiente) | No se rechaza en un período cerrado | OK | Aprobado |
| CP-ACT-097 | Actividades | [`actividades.tests.test_validadores.ValidarArchivoEvidencia.test_acepta_formatos_permitidos`](../../actividades/tests/test_validadores.py#L12) | Equipo (pendiente) | Acepta formatos permitidos | OK | Aprobado |
| CP-ACT-098 | Actividades | [`actividades.tests.test_validadores.ValidarArchivoEvidencia.test_limite_de_tamano_es_5_mb`](../../actividades/tests/test_validadores.py#L23) | Equipo (pendiente) | Limite de tamano es 5 mb | OK | Aprobado |
| CP-ACT-001 | Actividades | [`actividades.tests.test_validadores.ValidarArchivoEvidencia.test_rechaza_formatos_no_permitidos`](../../actividades/tests/test_validadores.py#L17) | Equipo (pendiente) | Cumplir CP-ACT-001 (ver ficha) | OK | Aprobado |
| CP-ACT-099 | Actividades | [`actividades.tests.test_validadores.ValidarTelefono.test_acepta_vacio_y_formatos_razonables`](../../actividades/tests/test_validadores.py#L31) | Equipo (pendiente) | Acepta vacío y formatos razonables | OK | Aprobado |
| CP-ACT-100 | Actividades | [`actividades.tests.test_validadores.ValidarTelefono.test_rechaza_letras_y_largos_invalidos`](../../actividades/tests/test_validadores.py#L36) | Equipo (pendiente) | Rechaza letras y largos invalidos | OK | Aprobado |
| CP-ACT-101 | Actividades | [`actividades.tests.test_vistas.Accesos.test_anonimo_es_enviado_al_acceso`](../../actividades/tests/test_vistas.py#L60) | Equipo (pendiente) | Anónimo es enviado al acceso | OK | Aprobado |
| CP-ACT-102 | Actividades | [`actividades.tests.test_vistas.Accesos.test_las_escrituras_exigen_csrf`](../../actividades/tests/test_vistas.py#L88) | Equipo (pendiente) | Las escrituras exigen csrf | OK | Aprobado |
| CP-ACT-103 | Actividades | [`actividades.tests.test_vistas.Accesos.test_roles_ajenos_reciben_403`](../../actividades/tests/test_vistas.py#L68) | Equipo (pendiente) | Roles ajenos reciben 403 | OK | Aprobado |
| CP-ACT-104 | Actividades | [`actividades.tests.test_vistas.Accesos.test_un_rol_ajeno_no_crea_actividades`](../../actividades/tests/test_vistas.py#L82) | Equipo (pendiente) | Un rol ajeno no crea actividades | OK | Aprobado |
| CP-ACT-105 | Actividades | [`actividades.tests.test_vistas.ArchivoDeEvidencia.test_dueno_y_delegado_de_la_delegacion_reciben_la_imagen`](../../actividades/tests/test_vistas.py#L318) | Equipo (pendiente) | Dueño y delegado de la delegación reciben la imagen | OK | Aprobado |
| CP-ACT-106 | Actividades | [`actividades.tests.test_vistas.ArchivoDeEvidencia.test_los_demas_no_acceden`](../../actividades/tests/test_vistas.py#L328) | Equipo (pendiente) | Los demas no acceden | OK | Aprobado |
| CP-ACT-107 | Actividades | [`actividades.tests.test_vistas.ColaDeValidacion.test_el_delegado_ve_solo_pendientes_de_su_delegacion`](../../actividades/tests/test_vistas.py#L222) | Equipo (pendiente) | El delegado ve solo pendientes de su delegación | OK | Aprobado |
| CP-ACT-108 | Actividades | [`actividades.tests.test_vistas.Corregir.test_correccion_que_pierde_la_carrera_responde_conflicto`](../../actividades/tests/test_vistas.py#L161) | Equipo (pendiente) | Corrección que pierde la carrera responde conflicto | OK | Aprobado |
| CP-ACT-109 | Actividades | [`actividades.tests.test_vistas.Corregir.test_el_dueno_reenvia_una_evidencia_rechazada`](../../actividades/tests/test_vistas.py#L181) | Equipo (pendiente) | El dueño reenvia una evidencia rechazada | OK | Aprobado |
| CP-ACT-110 | Actividades | [`actividades.tests.test_vistas.Corregir.test_otro_funcionario_no_corrige_lo_ajeno`](../../actividades/tests/test_vistas.py#L209) | Equipo (pendiente) | Otro funcionario no corrige lo ajeno | OK | Aprobado |
| CP-ACT-111 | Actividades | [`actividades.tests.test_vistas.Corregir.test_sin_archivo_no_cambia_nada`](../../actividades/tests/test_vistas.py#L192) | Equipo (pendiente) | Sin archivo no cambia nada | OK | Aprobado |
| CP-ACT-112 | Actividades | [`actividades.tests.test_vistas.Corregir.test_solo_se_corrige_una_rechazada`](../../actividades/tests/test_vistas.py#L200) | Equipo (pendiente) | Solo se corrige una rechazada | OK | Aprobado |
| CP-ACT-113 | Actividades | [`actividades.tests.test_vistas.HistorialDeValidaciones.test_cada_decision_enlaza_al_detalle_de_su_evidencia`](../../actividades/tests/test_vistas.py#L305) | Equipo (pendiente) | Cada decision enlaza al detalle de su evidencia | OK | Aprobado |
| CP-ACT-114 | Actividades | [`actividades.tests.test_vistas.HistorialDeValidaciones.test_el_delegado_ve_solo_las_decisiones_de_su_delegacion`](../../actividades/tests/test_vistas.py#L296) | Equipo (pendiente) | El delegado ve solo las decisiones de su delegación | OK | Aprobado |
| CP-ACT-115 | Actividades | [`actividades.tests.test_vistas.MisActividades.test_cada_actividad_con_evidencia_enlaza_a_su_foto`](../../actividades/tests/test_vistas.py#L154) | Equipo (pendiente) | Cada actividad con evidencia enlaza a su foto | OK | Aprobado |
| CP-ACT-116 | Actividades | [`actividades.tests.test_vistas.MisActividades.test_lista_solo_las_propias_con_su_estado`](../../actividades/tests/test_vistas.py#L137) | Equipo (pendiente) | Lista solo las propias con su estado | OK | Aprobado |
| CP-ACT-117 | Actividades | [`actividades.tests.test_vistas.MisActividades.test_una_rechazada_muestra_motivo_y_enlace_para_corregir`](../../actividades/tests/test_vistas.py#L147) | Equipo (pendiente) | Una rechazada muestra motivo y enlace para corregir | OK | Aprobado |
| CP-ACT-118 | Actividades | [`actividades.tests.test_vistas.Registrar.test_el_formulario_ofrece_solo_los_items_del_funcionario`](../../actividades/tests/test_vistas.py#L100) | Equipo (pendiente) | El formulario ofrece solo los items del funcionario | OK | Aprobado |
| CP-ACT-119 | Actividades | [`actividades.tests.test_vistas.Registrar.test_el_funcionario_sale_de_la_sesion_no_del_formulario`](../../actividades/tests/test_vistas.py#L116) | Equipo (pendiente) | El funcionario sale de la sesión no del formulario | OK | Aprobado |
| CP-ACT-120 | Actividades | [`actividades.tests.test_vistas.Registrar.test_registro_valido_crea_actividad_y_evidencia_pendiente`](../../actividades/tests/test_vistas.py#L107) | Equipo (pendiente) | Registro valido crea actividad y evidencia pendiente | OK | Aprobado |
| CP-ACT-121 | Actividades | [`actividades.tests.test_vistas.Registrar.test_un_registro_invalido_no_deja_nada_guardado`](../../actividades/tests/test_vistas.py#L120) | Equipo (pendiente) | Un registro inválido no deja nada guardado | OK | Aprobado |
| CP-ACT-122 | Actividades | [`actividades.tests.test_vistas.Validar.test_accion_desconocida_es_400`](../../actividades/tests/test_vistas.py#L271) | Equipo (pendiente) | Accion desconocida es 400 | OK | Aprobado |
| CP-ACT-123 | Actividades | [`actividades.tests.test_vistas.Validar.test_aprobar`](../../actividades/tests/test_vistas.py#L249) | Equipo (pendiente) | Redirige a cola de validación; evidencia aprobada y una validación registrada. | OK | Aprobado |
| CP-ACT-124 | Actividades | [`actividades.tests.test_vistas.Validar.test_el_detalle_muestra_la_actividad_y_enlaza_la_foto`](../../actividades/tests/test_vistas.py#L243) | Equipo (pendiente) | El detalle muestra la actividad y enlaza la foto | OK | Aprobado |
| CP-ACT-125 | Actividades | [`actividades.tests.test_vistas.Validar.test_el_detalle_permite_volver_a_la_cola`](../../actividades/tests/test_vistas.py#L290) | Equipo (pendiente) | El detalle permite volver a la cola | OK | Aprobado |
| CP-ACT-126 | Actividades | [`actividades.tests.test_vistas.Validar.test_no_se_resuelve_dos_veces`](../../actividades/tests/test_vistas.py#L276) | Equipo (pendiente) | No se resuelve dos veces | OK | Aprobado |
| CP-ACT-127 | Actividades | [`actividades.tests.test_vistas.Validar.test_rechazar_con_motivo`](../../actividades/tests/test_vistas.py#L257) | Equipo (pendiente) | Evidencia rechazada; observación guardada exactamente: No se ve el lugar. | OK | Aprobado |
| CP-ACT-128 | Actividades | [`actividades.tests.test_vistas.Validar.test_rechazar_sin_motivo_vuelve_al_formulario`](../../actividades/tests/test_vistas.py#L264) | Equipo (pendiente) | Rechazar sin motivo vuelve al formulario | OK | Aprobado |
| CP-ACT-129 | Actividades | [`actividades.tests.test_vistas.Validar.test_un_delegado_de_otra_delegacion_no_ve_ni_valida`](../../actividades/tests/test_vistas.py#L283) | Equipo (pendiente) | Un delegado de otra delegación no ve ni valida | OK | Aprobado |

## Matriz resumen — Agenda

31 métodos; todos aprobados.

| ID | Módulo | Caso de prueba | Responsable | Resultado esperado | Resultado obtenido | Estado |
|---|---|---|---|---|---|---|
| CP-AGE-003 | Agenda | [`agenda.tests.test_complementos.TemaTests.test_landing_y_login_ofrecen_el_selector`](../../agenda/tests/test_complementos.py#L39) | Equipo (pendiente) | Landing y login ofrecen el selector | OK | Aprobado |
| CP-AGE-004 | Agenda | [`agenda.tests.test_complementos.TuboPaginadoTests.test_20_por_pagina_y_conserva_filtros`](../../agenda/tests/test_complementos.py#L24) | Equipo (pendiente) | 20 por pagina y conserva filtros | OK | Aprobado |
| CP-AGE-005 | Agenda | [`agenda.tests.test_complementos.TuboPaginadoTests.test_el_resumen_global_no_se_pagina`](../../agenda/tests/test_complementos.py#L31) | Equipo (pendiente) | El resumen global no se pagina | OK | Aprobado |
| CP-AGE-006 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_alias_canonico_no_admite_limpiar_ni_forzar`](../../agenda/tests/test_complementos.py#L118) | Equipo (pendiente) | Alias canónico no admite limpiar ni forzar | OK | Aprobado |
| CP-AGE-007 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_base_canonica_no_admite_forzar`](../../agenda/tests/test_complementos.py#L109) | Equipo (pendiente) | Base canónica no admite forzar | OK | Aprobado |
| CP-AGE-008 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_crea_un_usuario_por_rol_con_actividades_e_historial`](../../agenda/tests/test_complementos.py#L202) | Equipo (pendiente) | Crea un usuario por rol con actividades e historial | OK | Aprobado |
| CP-AGE-009 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_exige_desarrollo_incluso_con_forzar`](../../agenda/tests/test_complementos.py#L103) | Equipo (pendiente) | Exige desarrollo incluso con forzar | OK | Aprobado |
| CP-AGE-010 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_rechaza_cantidades_no_positivas_antes_de_limpiar`](../../agenda/tests/test_complementos.py#L95) | Equipo (pendiente) | Rechaza cantidades no positivas antes de limpiar | OK | Aprobado |
| CP-AGE-011 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_rechaza_catalogos_ajenos_sin_usuarios`](../../agenda/tests/test_complementos.py#L139) | Equipo (pendiente) | Rechaza catalogos ajenos sin usuarios | OK | Aprobado |
| CP-AGE-012 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_rechaza_datos_mixtos_sin_tocar_actividad_ni_media`](../../agenda/tests/test_complementos.py#L159) | Equipo (pendiente) | Rechaza datos mixtos sin tocar actividad ni media | OK | Aprobado |
| CP-AGE-013 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_rechaza_usuario_y_actividad_ajenos_en_demo`](../../agenda/tests/test_complementos.py#L168) | Equipo (pendiente) | Rechaza usuario y actividad ajenos en demo | OK | Aprobado |
| CP-AGE-014 | Agenda | [`agenda.tests.test_complementos.UsuariosDeDemostracionTests.test_repeticion_avisa_y_reset_conserva_contratos`](../../agenda/tests/test_complementos.py#L182) | Equipo (pendiente) | Repeticion avisa y reset conserva contratos | OK | Aprobado |
| CP-AGE-001 | Agenda | [`agenda.tests.test_portal.CalculoTests.test_ejemplos_y_limites_del_origen`](../../agenda/tests/test_portal.py#L18) | Equipo (pendiente) | Cumplir CP-AGE-001 (ver ficha) | OK | Aprobado |
| CP-AGE-015 | Agenda | [`agenda.tests.test_portal.PortalTests.test_agregados_promedian_topes_individuales_y_excluyen_inactivos`](../../agenda/tests/test_portal.py#L290) | Equipo (pendiente) | Agregados promedian topes individuales y excluyen inactivos | OK | Aprobado |
| CP-AGE-016 | Agenda | [`agenda.tests.test_portal.PortalTests.test_catalogos_inactivos_conservan_lecturas_historicas`](../../agenda/tests/test_portal.py#L304) | Equipo (pendiente) | Catalogos inactivos conservan lecturas historicas | OK | Aprobado |
| CP-AGE-017 | Agenda | [`agenda.tests.test_portal.PortalTests.test_consultas_no_crecen_por_cada_miembro`](../../agenda/tests/test_portal.py#L316) | Equipo (pendiente) | Consultas no crecen por cada miembro | OK | Aprobado |
| CP-AGE-018 | Agenda | [`agenda.tests.test_portal.PortalTests.test_detalle_delegado_exige_funcionario_y_misma_delegacion`](../../agenda/tests/test_portal.py#L197) | Equipo (pendiente) | Detalle delegado exige funcionario y misma delegación | OK | Aprobado |
| CP-AGE-019 | Agenda | [`agenda.tests.test_portal.PortalTests.test_entrada_por_rol_y_login`](../../agenda/tests/test_portal.py#L77) | Equipo (pendiente) | Entrada por rol y login | OK | Aprobado |
| CP-AGE-020 | Agenda | [`agenda.tests.test_portal.PortalTests.test_estados_del_tubo_tampoco_filtran_metadatos_ajenos`](../../agenda/tests/test_portal.py#L168) | Equipo (pendiente) | Estados del tubo tampoco filtran metadatos ajenos | OK | Aprobado |
| CP-AGE-021 | Agenda | [`agenda.tests.test_portal.PortalTests.test_filtros_malformados_y_periodos_solapados_controlados`](../../agenda/tests/test_portal.py#L228) | Equipo (pendiente) | Filtros malformados y periodos solapados controlados | OK | Aprobado |
| CP-AGE-022 | Agenda | [`agenda.tests.test_portal.PortalTests.test_fotos_siguen_endpoint_canonico_sin_apertura_por_agenda`](../../agenda/tests/test_portal.py#L248) | Equipo (pendiente) | Fotos siguen endpoint canónico sin apertura por agenda | OK | Aprobado |
| CP-AGE-023 | Agenda | [`agenda.tests.test_portal.PortalTests.test_globales_solo_agregados_incluso_tubo_y_detalle_delegacion`](../../agenda/tests/test_portal.py#L185) | Equipo (pendiente) | Globales solo agregados incluso tubo y detalle delegación | OK | Aprobado |
| CP-AGE-024 | Agenda | [`agenda.tests.test_portal.PortalTests.test_limites_inclusivos_y_exclusion_fuera_de_periodo`](../../agenda/tests/test_portal.py#L132) | Equipo (pendiente) | Límites inclusivos y exclusion fuera de período | OK | Aprobado |
| CP-AGE-002 | Agenda | [`agenda.tests.test_portal.PortalTests.test_matriz_roles_directos_y_post_no_escribe`](../../agenda/tests/test_portal.py#L209) | Equipo (pendiente) | Cumplir CP-AGE-002 (ver ficha) | OK | Aprobado |
| CP-AGE-025 | Agenda | [`agenda.tests.test_portal.PortalTests.test_navegacion_preserva_operaciones_canonicas`](../../agenda/tests/test_portal.py#L276) | Equipo (pendiente) | Navegacion preserva operaciones canonicas | OK | Aprobado |
| CP-AGE-026 | Agenda | [`agenda.tests.test_portal.PortalTests.test_no_periodo_no_convierte_todo_el_historial_en_avance`](../../agenda/tests/test_portal.py#L124) | Equipo (pendiente) | No período no convierte todo el historial en avance | OK | Aprobado |
| CP-AGE-027 | Agenda | [`agenda.tests.test_portal.PortalTests.test_perfil_cuenta_solo_aprobacion_actual_en_periodo`](../../agenda/tests/test_portal.py#L85) | Equipo (pendiente) | Perfil cuenta solo aprobacion actual en período | OK | Aprobado |
| CP-AGE-028 | Agenda | [`agenda.tests.test_portal.PortalTests.test_periodo_cerrado_mantiene_identidad_y_avance_tras_editar_meta_actual`](../../agenda/tests/test_portal.py#L103) | Equipo (pendiente) | Período cerrado mantiene identidad y avance tras editar meta actual | OK | Aprobado |
| CP-AGE-029 | Agenda | [`agenda.tests.test_portal.PortalTests.test_sesion_revocada_no_accede`](../../agenda/tests/test_portal.py#L268) | Equipo (pendiente) | Sesión revocada no accede | OK | Aprobado |
| CP-AGE-030 | Agenda | [`agenda.tests.test_portal.PortalTests.test_tubo_delegado_solo_su_delegacion_y_filtros`](../../agenda/tests/test_portal.py#L156) | Equipo (pendiente) | Tubo delegado solo su delegación y filtros | OK | Aprobado |
| CP-AGE-031 | Agenda | [`agenda.tests.test_portal.PortalTests.test_tubo_funcionario_solo_propias_y_metadatos_del_mismo_alcance`](../../agenda/tests/test_portal.py#L145) | Equipo (pendiente) | Tubo funcionario solo propias y metadatos del mismo alcance | OK | Aprobado |


## Reproducción y registro de evidencia

1. Preparar el entorno según el [README](../../README.md); usar terminal separada y datos ficticios. No usar una base compartida ni `--keepdb`.
2. Desde la raíz, configurar SQLite en memoria y ejecutar las cinco aplicaciones (PowerShell):

   ```powershell
   $env:DJANGO_DB_NAME = ':memory:'
   $env:DJANGO_DEBUG = '1'
   .\.venv\Scripts\python.exe manage.py test cuentas organizacion indicadores actividades agenda --verbosity 2
   ```

3. Para reproducir una ficha, sustituir las cinco aplicaciones por la etiqueta Django completa de Observaciones, manteniendo `--verbosity 2`.
4. Registrar comando, versiones reales, fecha, responsable y salida por método. Completar Resultado obtenido/Estado solo con esa evidencia. Un fallo, error u omisión debe quedar explícito, no aprobado.
5. Completar las matrices con una fila por método descubierto, incluidos los diez detallados como referencias a sus IDs. Los restantes métodos no requieren fichas; indicar etiqueta, clasificación y resultado observado, sin contar subtests como métodos adicionales.

## Criterios de aceptación

- [x] Exactamente dos fichas por aplicación, con los catorce campos del formato y etiquetas ejecutables trazables.
- [x] Matrices completas: todos los métodos descubiertos, sin duplicar el conteo de subtests.
- [x] Resultados y fecha respaldados por evidencia automatizada enlazada.
- [ ] Autor, equipo y responsables humanos: por completar por el equipo.
- [x] Una prueba se marca aprobada solo si el método termina correctamente y satisface sus aserciones; fallos y errores se registran para corrección.
- [x] Clasificación pura, modelo/ORM o integración HTTP fiel al código; sin extrapolar garantías no comprobadas.
