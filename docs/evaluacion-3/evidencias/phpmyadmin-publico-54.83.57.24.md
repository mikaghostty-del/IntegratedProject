# phpMyAdmin público: ejecución en 54.83.57.24

URL: <https://54.83.57.24/phpmyadmin/>. Publicación aplicada una vez, sin lista de IP permitidas en Nginx. Continúan dos autenticaciones: entrada HTTP Basic y cuenta SQL por cookie, limitada a consulta. No se publicó MySQL ni el puerto 8080.

## Candidato y revisión

- Commit funcional: `47245113da74a7cdd2da215fc4217a3899880572`, base `5a015f33227723f50ce538099a781728b86e7b74`, rama `feat/eva3-phpmyadmin-public`.
- Unidad: 6 archivos, 312 líneas escritas/eliminadas; evaluación nativa: 314 líneas cambiadas. No es la historia acumulada de la rama.
- Padre: **16 pruebas focalizadas aprobadas en 1,813 s**, sintaxis shell y comprobación del diff correctas. El control staged detectó un espacio final en un test nuevo; fue eliminado y el control pasó antes del commit.
- Verificación independiente: 15 pruebas en 1,727 s y una matriz aislada de cinco escenarios. Fallos simulados de stop, rename, creación parcial y recarga restauraron configuración/contenedor; éxito conservó el respaldo detenido. No fue prueba de rollback en el servidor real.
- La revisión nativa de este candidato fue **declinada**; no se creó lineage ni se emitió aprobación. La evaluación mantuvo el requisito de verificación independiente, que ya estaba satisfecho. No se deshabilitó RDD ni se reutilizó autoridad del despliegue anterior.

## Aplicación real

El helper se extrajo del commit, no de una copia mutable, y se transfirió por stdin de SSH. SHA-256 verificado antes de ejecutar:

`8d615d4c001643b8ec4c7498493e1bdc9dec7c862141bf2860ca94f081923b48`

Copia root: `/root/sgr-publication-4724511/publish_phpmyadmin.sh`, archivo 600, directorio 700. Sintaxis y plan aprobados; apply terminó con salida **0** en 6 s. No se repitió bootstrap, finalizador ni apply.

La imagen phpMyAdmin sigue siendo exactamente la imagen anterior. El contenedor previo quedó detenido como `sgr-phpmyadmin-public-backup`. Se conservó el Nginx anterior en `/etc/sgr/phpmyadmin-nginx.previous`.

## Comprobaciones observadas

| Comprobación | Resultado |
| --- | --- |
| HTTPS externo, sin omitir validación TLS | Correcto |
| `/phpmyadmin`, `/phpmyadmin/`, `index.php` y ruta de assets, sin credencial | 401 con challenge Basic |
| Las mismas rutas con credencial incorrecta | 401 |
| Credencial Basic válida, ruta exacta y con barra | 200 y formulario SQL |
| CSS y JavaScript del formulario por el prefijo público | 200 |
| Login SQL cookie y estructura `sgr` a través del proxy HTTPS | 200; presentes `cuentas_usuario`, `django_migrations`, `organizacion_felicitacionreclamo` |
| Cuenta SQL válida de aplicación, distinta del lector | Conecta a MySQL, pero el panel la rechaza y mantiene el formulario de login |
| Cookies observadas de sesión/idioma | Prefijo `__Secure-`, Secure y HttpOnly; sin registrar valores |
| SQL con `sgr_viewer` | 27 tablas; INSERT rechazado 1142 |
| Contador de migraciones antes/después del rechazo | 39 → 39; transacción con rollback previsto si se permitía escribir |
| Configuración antigua, retirando solo el bloque phpMyAdmin insertado | Idéntica byte a byte |
| SGR `/login/` y media directa | 200 / 404 |
| HTTP raíz y challenge ACME inexistente | 308 / 404 |
| Puerto MySQL / puerto phpMyAdmin Docker | Sin publicación / `127.0.0.1:8080` |
| Imagen de SGR / timer de renovación | Sin cambios / activo |
| Credencial Basic / archivo de hashes | root:root 600 / root:nginx 640 |

Las peticiones autenticadas se realizaron desde el servidor contra Nginx local, manteniendo el hostname público y validación TLS, para no sacar las contraseñas del servidor. Las peticiones externas probaron TLS y los rechazos. No se imprimieron contraseñas, hashes, tokens ni cookies.

El diagnóstico CLI de configuración no produjo el JSON esperado y falló después de las comprobaciones HTTP correctas. La consulta diagnóstica siguiente salió 0 sin un JSON interpretable; la búsqueda del supuesto guard `PHPMYADMIN` no lo encontró, por lo que no se inventó un bootstrap ni se siguió reintentando. Esa inspección efectiva por CLI queda **no disponible**, no aprobada. La restricción se comprobó por la interfaz real: la cuenta SQL válida de aplicación pudo ejecutar SELECT en MySQL, pero fue rechazada por phpMyAdmin, mientras que `sgr_viewer` sí inició sesión. El rechazo SQL 1142 y el contador intacto se comprobaron separadamente porque el diagnóstico interrumpió el primer trabajo antes de esa parte. No se modificó código para esconder el fallo.

No se hizo una nueva captura autenticada en navegador ni se manipuló un diálogo de contraseña propiedad del navegador. La validación funcional fue HTTP real de ambas autenticaciones, HTML, CSS/JS y estructura; no se modificó la UI ni la imagen. La comprobación visual final la hace el operador al ingresar sus credenciales privadamente.

Observación de preservación de servicios: **2026-11-03T05:57:51Z**. No se afirma auditoría del Security Group AWS ni restauración/reinicio real: se comprobaron bindings, conectividad externa y respaldo retenido.

## Acceso del colega

Seguir [la guía de acceso](../phpmyadmin-publico.md). Compartir únicamente con colegas autorizados la URL y las credenciales mediante un canal privado. Nunca compartir el PEM, credenciales root o contraseñas de SGR. Solo lectura no implica datos públicos: las tablas pueden contener datos sensibles.
