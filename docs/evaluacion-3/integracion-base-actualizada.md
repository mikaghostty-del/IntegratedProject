# Integración de Evaluación 3 sobre la base actualizada

**Integración aplicada sin conflictos: 45 pruebas focalizadas y 791 pruebas de la suite completa aprobadas. El usuario confirmó que funciona; el envío de Metas no quedó verificado por la automatización de navegador.**
El worktree original permanece intacto. No hubo publicación, commits, despliegue ni cambios de datos reales.

## Versión y ubicación

| Elemento | Identificación |
| --- | --- |
| Origen preservado | `feat/tubo-municipal-vista` en `d239db2a447e6d2be8f7794d6039a9b4bb5686ac`, más cambios pendientes. |
| Base actualizada | `6dddb93ced3e5bce45c53dc2abcca072a3f6440a`, punta de `feat/revision-saas-04-compatibility` al preparar la integración. |
| Rama de integración | `feat/eval3-base-actualizada`, basada en ese commit; mejoras Eval3 aún sin commit. |
| Worktree de integración | `.venv/eval3-next/` relativo al worktree de origen. |

La base incorpora once commits posteriores al origen, incluidas correcciones R8 y la mesa/navegación
nueva del Delegado. No se hizo `pull`, ni se sobrescribió otra rama o worktree. Esto no acredita
que GitHub, EC2 o un servidor ya iniciado estén ejecutando esta versión.

## Preservación y traslado

- Se guardó inventario SHA-256 de **54 archivos** originales modificados/nuevos y su estado Git.
- La comprobación posterior confirmó los mismos contenidos, HEAD y estado en el worktree original.
- El respaldo y el parche están en `.venv/eval3-respaldo/` del origen, ignorados por Git.
- Se aplicaron siete archivos versionados mediante un parche específico y se copiaron diez
  archivos nuevos de Eval3. La comprobación inicial confirmó copias idénticas de esos diez archivos.
- El parche pasó `git apply --check` y se aplicó directamente, sin conflictos.
- Se conservó el cambio de etiquetas de la base nueva en las pruebas del menú del Delegado:
  **Metas y Objetivos** e **Ítems y Metas**.
- No se trasladaron los cambios de diseño pendientes ajenos a Eval3. Los diseños ya comprometidos
  en la base nueva permanecen como parte de esa base.

Se conservaron filtros/conteo de Delegaciones y Cargos, validación de Metas con ítems inactivos,
pruebas, guía de uso e instrucciones UTF-8. No se agregaron dependencias ni cambios de esquema.
La migración R8 heredada se ejecutó únicamente sobre bases efímeras de pruebas; no sobre la compartida.

## Verificación de integración

Proceso con `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`,
`DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1` y `DJANGO_MAIL_MODE=console`.

```sh
python manage.py check
python manage.py test organizacion.tests.test_busqueda_catalogos organizacion.tests.test_integracion organizacion.tests.test_gestion_coordinador organizacion.tests.test_navegacion indicadores.tests.test_items_metas --verbosity 1
```

- Worker: **45 pruebas aprobadas en 7,085 s**, comprobación del sistema limpia y salida 0.
- Coordinador: **45 pruebas aprobadas en 7,398 s**, comprobación del sistema limpia y salida 0.
- Suite completa en este worktree: **791 pruebas aprobadas en 1126,607 s**, salida 0 y
  `manage.py check` sin problemas, con el mismo entorno UTF-8 y base efímera.
- Las 720 pruebas y cinco capturas anteriores son evidencia de la base de origen, no una aprobación
  automática de esta integración. No se inventó un RED nuevo para trasladar comportamiento ya probado.

## Navegador y límite de prueba

Servidor temporal de este worktree en `http://127.0.0.1:8873/`, con SQLite en memoria y datos ficticios.

| Caso | Observación |
| --- | --- |
| Administrador, Delegaciones | Buscar `  nOrTe  ` con estado activo muestra solo Norte y total 2: un funcionario activo y otro inactivo. |
| Administrador, Cargos | Buscar `sOpOrTe` con estado inactivo muestra solo Tecnico, descripción Soporte. |
| Delegado, inicio | Se muestra la nueva mesa y su navegación lateral. |
| Delegado, Metas y Objetivos | Abre Metas y muestra 80 % activo + 20 % inactivo, con el ítem inactivo sin controles editables. |
| Guardar y rechazar Metas desde navegador | La automatización agotó 30 s; la inspección posterior no mostró POST ni cambios de valores. No se repitió el envío automáticamente. Después, el usuario informó «funciona»; no se atribuye a esa confirmación una prueba detallada de cada caso. |

Hubo además una conexión inicial rechazada antes de la señal de servidor disponible; se diagnosticó
el arranque y se recuperó el mismo espacio del navegador tras esa señal. No se reinició el servidor.

La [captura del inicio integrado](evidencias/integracion-delegado.png) se inspeccionó visualmente.
Las pruebas HTTP de Metas aprobaron. El espacio del navegador se entregó al usuario para inspección
manual, quien luego confirmó «funciona» y señaló desorientación al navegar desde Metas a crear/editar
Ítems. Esto se registra como reporte humano, no como una observación automática adicional.
El servidor temporal sigue activo para esa revisión; solo contiene datos ficticios, no la base compartida.

## Antes de continuar con datos reales

- Si el informe requiere capturas del guardado sobre esta base, reunirlas indicando los pasos:
  la confirmación general del usuario no reemplaza ese registro detallado.
- La suite completa ya aprobó; no se requiere repetirla por actualizar esta evidencia.
- Definir qué worktree se usará para el servidor y futuras tareas: no confundir el origen con esta copia.
- Revisar y respaldar la base antes de autorizar migraciones heredadas necesarias para usar R8 con datos existentes.
- Confirmar por separado cualquier commit, publicación o intervención de EC2.

La evaluación nativa no pudo determinar el candidato por archivos sin seguimiento y no produjo dictamen.
Autorización del usuario para esta integración, textual: «dale sigue tu recomendacion».
