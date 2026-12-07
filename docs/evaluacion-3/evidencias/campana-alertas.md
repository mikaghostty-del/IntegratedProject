# Campana de alertas actuales

Rama `feat/campana-alertas-actuales`, base `4610ed2`. Implementación local sin nuevas tablas, migraciones, historial, estados de lectura ni canales de envío.

## Comportamiento y privacidad

- Botón SVG junto al selector de tema en el header compartido; contador de todos los avisos visibles y desplegable nativo con hasta cinco solicitudes, ordenadas por plazo.
- Funcionario: solo solicitudes propias; Delegado: solicitudes de su delegación activa y con ítem del mismo territorio.
- Administrador/Coordinador: cantidades por tipo y enlaces a filtros agregados, sin solicitudes individuales ni enlaces privados.
- Reglas ausentes/inactivas y solicitudes realizadas no generan avisos. Las reglas se consultan nuevamente en la siguiente pantalla; no hay caché global ni mutación al leer.
- La instantánea del Tubo se reutiliza para evitar consultas duplicadas de configuración. Estilos acotados a `.campana*` con tokens de tema.

## Evidencia observada

- RED inicial observado por escritor: campana y selector ausentes. Seis pruebas nuevas GREEN.
- Conjunto focalizado: 28 pruebas GREEN del escritor y del verificador independiente; check limpio y sin deriva de migraciones.
- Verificador: dos probes adicionales aprobaron identidad persistida, territorio, enlaces autorizados, privacidad de resúmenes y ausencia de mutaciones. Sin bloqueos atribuibles al candidato.
- La prueba anterior de solicitud realizada se acotó al detalle con autorización explícita del usuario; sigue comprobando ausencia de aviso propio y permite un aviso válido de otra solicitud en el header.
- Comparación diferencial: status, contadores y filas del Tubo coinciden. La diferencia restante de enlaces de navegación corresponde a cambios previos ajenos en las plantillas administrativas/delegado; no se declara stdout completo idéntico ni se revierten esos cambios.
- Navegador aislado: Enter abre; Escape y clic exterior cierran. Funcionario: contador 6, cinco entradas y enlace propio al detalle comprobados. Administrador: contador 7 en dos resúmenes, sin enlaces privados. Desactivar ambas reglas en la demo produjo contador 0 y «No hay alertas activas.».
- Se capturaron e inspeccionaron [escritorio](campana-alertas-desktop.png) y [móvil oscuro a 390 px](campana-alertas-mobile-dark.png): sin desbordamiento y panel dentro del viewport. Los estilos usan tokens del tema. No se afirma una prueba exhaustiva de tamaños o temas.
- Commit funcional `28d81b5`: se añadió únicamente la línea de CSS propia en la base compartida; branding y navegación anteriores permanecen sin incorporar. Servidor aislado detenido, espacio navegador cerrado y SQLite/script ficticios retirados.

## Corrección de prueba histórica

La repetición focalizada del padre aprobó 28 pruebas. La primera suite completa ejecutó 873 pruebas y falló en una prueba histórica de comunitarias: después de migrar a 0004 abría vistas actuales cuya campana requiere la tabla creada en 0005. Se reprodujo el error y se corrigió el fixture, no el código de producción: los valores históricos se verifican antes de restaurar el esquema completo para el recorrido HTTP; el finally también restaura todas las migraciones. Nueve pruebas focalizadas aprobaron, sin deriva de migraciones ni problemas de check.

## Cierre de pruebas

- Suite corregida del padre (`job-27`): **873 pruebas aprobadas**, salida 0. `makemigrations --check --dry-run` sin cambios y `manage.py check` sin problemas.
- Corrección de fixture histórico guardada en `9cbdaf7`, sin cambiar código del producto.
- Servidor propio del puerto 8001 reiniciado con la campana después de aprobar la suite (`job-28`). Comprobación de arranque aprobada (`job-29`): login y CSS HTTP200; header de Administrador renderizado con datos locales sin escrituras, con botón y panel de campana presentes.
- No se requirieron migraciones nuevas ni se copiaron datos ficticios a la base compartida. El único fallo observado de la suite quedó corregido y la repetición global aprobó. Capturas y evidencia registradas en el corte documental de cierre.
- Revisión nativa no disponible: ASSESS no evaluable por archivos previos sin seguimiento; no devolvió `reviewDue` ni se inició autoridad.

No hay publicación, PR, merge ni intervención en EC2/8000. Los datos del navegador son ficticios en una SQLite separada; ninguna prueba debe escribir datos reales.
