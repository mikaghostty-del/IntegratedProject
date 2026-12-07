# Reglas globales y avisos visuales de solicitudes

Implementación local en `feat/reglas-alertas-globales`, sobre `52d2a2d`, activada con autorización en el servidor del puerto 8001. No acredita despliegue en EC2 ni SMTP.

## Alcance

- Mantenedor exclusivo de Administrador activo: búsqueda, filtros, creación de tipos no existentes, edición, desactivación/reactivación con confirmación y atribución de última modificación.
- Una regla global por tipo: Por vencer y Vencida. La migración inicial conserva siete días de anticipación y prioridad advertencia; vencidas usan cero días y prioridad crítica.
- Motor compartido para clasificación Python, filtros SQL, contadores, tarjetas y detalle. Una instantánea de configuración por consulta, sin escrituras ni notificaciones persistentes.
- Desactivar suprime el aviso y su severidad visual, no la clasificación operativa del plazo, los contadores, las fechas ni el estado de la solicitud.
- Sin cambios en puntajes/metas, avisos de evidencias/correcciones de la mesa, permisos de detalle o privacidad de agregados.

## Pruebas observadas por unidad

| Unidad | Evidencia |
| --- | --- |
| Modelo y motor | RED observado por escritor, cuatro pruebas GREEN repetidas por el padre; verificación independiente aprobada de migración, preservación y fronteras. |
| Mantenedor | RED de rutas inexistentes y de rechazo explícito de campos protegidos; quince pruebas GREEN repetidas por el padre. Verificación independiente y revalidación dirigida aprobadas. |
| Integración | RED de mensaje/umbral observado por escritor; cuarenta y ocho pruebas focalizadas GREEN del escritor y verificador independiente. Límites −1/0/7/8 y umbrales 0/2/5/7, realizada/por verificar, permisos, consultas constantes y conservación de datos. |
| Diferencial | Comparación única contra `723de0b`: status, contadores y filas equivalentes con reglas iniciales, roles y filtros ejercitados. stdout JSON idéntico, stderr vacío y salida 0; normalización de presentación ajena documentada por el escritor. |

El verificador de integración no detectó requisitos incumplidos. No se exige una matriz exhaustiva de todos los campos y selectores ajenos a este cambio.

## Cierre observado

- Padre: 48 pruebas focalizadas y **867 pruebas globales aprobadas**, salida 0; `makemigrations --check --dry-run` sin cambios y `manage.py check` sin problemas.
- Navegador sobre SQLite ficticia separada en 8002: login/listado administrativo, edición de anticipación 7→2 y prioridad crítica, desactivación/reactivación confirmadas. Como Delegado se observaron mensajes de vencimiento, umbral actualizado y respuesta 403 al mantenedor. No hubo desbordamiento de página en escritorio ni a 390 px.
- Tras restaurar la ventana con intervención del usuario, se capturaron e inspeccionaron [escritorio](reglas-alertas-desktop.png) y [móvil oscuro](reglas-alertas-mobile-dark.png). No se afirma un recorrido exhaustivo de todos los tamaños/temas. Se detuvo el servidor aislado y se retiraron su script y SQLite de prueba.
- ASSESS nativo no evaluable por archivos previos sin seguimiento; no devolvió `reviewDue` ni continuación. No se inició ni se declara aprobada una revisión nativa.
- Con autorización explícita y pruebas aprobadas, se generó el respaldo local `db_agenda-before-reglas-alerta-20261102-195918.sqlite3` mediante SQLite backup y se comprobó `integrity_check=ok`. Se aplicó `organizacion.0005_reglaalerta` y se reinició únicamente el servidor propio en 8001. Login HTTP 200; mantenedor anónimo redirige correctamente al acceso. Las reglas reales arrancan con siete días/advertencia y vencida cero/crítica, ambas activas. Las modificaciones de la prueba de navegador no se copiaron a la base compartida.

No se realizaron push, PR, merge ni cambios en EC2. Los cambios previos del usuario permanecen fuera de los commits de esta funcionalidad.
