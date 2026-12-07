# Despliegue 54.83.57.24: ejecución y evidencias reales

**Infraestructura instalada y verificada.** Aplicación: <https://54.83.57.24/login/>. phpMyAdmin quedó publicado en <https://54.83.57.24/phpmyadmin/> con doble autenticación y modo solo lectura (ver [evidencia de publicación](phpmyadmin-publico-54.83.57.24.md)). Se creó el Administrador privadamente y se habilitó y comprobó Gmail SMTP con restablecimiento de contraseña real.

## Candidato y preparación

- Commit desplegado: `0cd72d651793a7a0a109e619df02acf985e752db`, rama `feat/eva3-ec2-deployment`.
- Suite local: **910 pruebas aprobadas en 248,415 s**; check limpio y sin deriva de migraciones. No se presenta como suite ejecutada sobre MySQL en EC2.
- 15 comprobaciones focalizadas, sintaxis shell y diff aprobados. Verificación independiente y recheck dirigido cerraron la carrera de arranque de phpMyAdmin y los comandos de copia/acceso incompletos.
- Revisión nativa de `a473881..0cd72d6`: cuatro enfoques aprobados y reconocimiento exacto consumido. La advertencia informativa R3-001 del validador no abrió corrección. La revisión no sustituye la prueba real de despliegue.

## Paquete inmutable y transferencia

Se exportaron del commit los archivos de aplicación permitidos, sin DB local, media, claves, `.env`, `.venv`, documentación ni evidencia. El validador aprobó el tar; los tres scripts corresponden al mismo commit.

| Archivo | Bytes | SHA-256 |
| --- | ---: | --- |
| source.tar | 1884160 | `93b0b091e7f9ae2bb2ce661d1bc9bb91c99c00c9caea8954864e485a01eefe18` |
| bootstrap.sh | 10114 | `1d3847bbbc525bad27bdf484c55639427fabe1b6ed294fb814aa1fb8674b8654` |
| secure_finalize.sh | 7718 | `15ebdbc1b842d0a1a9b8b2bfbb81eaa6a007043b7bd75d10308721e9f262db05` |
| validate_release.py | 2192 | `828664aad060b0f57efb0939ca1ac479707a806c97cc0616369a41ed3fdbfc46` |

La primera transferencia copió los cuatro archivos, pero el verificador local convirtió una ruta remota por MSYS y emitió CRLF; se detuvo antes de la copia root o el bootstrap. Un diagnóstico de solo lectura confirmó los cuatro hashes correctos y la ausencia de `/root/sgr-release`. Se continuó desde esos mismos archivos, con argumentos nativos de Python y manifiestos ASCII/LF: los cuatro hashes se verificaron otra vez, la copia root quedó con directorio 700/archivos 600 y el tar se validó en el servidor.

Bootstrap se invocó **una vez** y finalización **una vez**, solamente después del éxito del paso anterior. Ambos terminaron con salida **0**; el trabajo completo duró 3 min 8 s. No se reintentó la inicialización ni se borraron recursos al fallar la transferencia.

## Resultados del servidor

Observaciones del 3 de noviembre de 2026, alrededor de las 03:55 UTC:

| Área | Evidencia observada |
| --- | --- |
| Sistema | Amazon Linux 2023 x86_64, SELinux Permissive preexistente, sin cambiar esa política |
| Aplicación | Python 3.13.18, Django 6.1.2, Nginx 1.30.6 |
| Base | MySQL 8.4.13; 27 tablas; las 39 migraciones aparecen aplicadas |
| phpMyAdmin | Línea 5.2, versión base 5.2.3 según la fuente de la imagen; digest exacto debajo |
| Usuarios SGR | Consulta ORM: `users 0`; no se importaron usuarios ni datos locales |
| Puertos | Nginx público en 80/443; aplicación `127.0.0.1:8000`; phpMyAdmin `127.0.0.1:8080`; MySQL sin publicación Docker |
| Recursos posteriores | Raíz: 3,8 GiB disponibles, 54 % utilizado; RAM disponible: 778 MiB, sin swap |
| Persistencia configurada | Volumen `sgr-mysql-data` → `/var/lib/mysql`; binds `/srv/sgr/media` y `/srv/sgr/static` |

La consulta opcional de versión mediante inclusión directa de `Version.php` falló porque no cargaba `VERSION_SUFFIX` del bootstrap de phpMyAdmin. No se tomó como fallo de la aplicación: la versión se recogió como metadato fuente, y el conector PHP y el login HTTP real sí se probaron. No se modificó código para ocultar esa comprobación fallida.

### Identidades de imágenes

| Imagen | Identidad observada |
| --- | --- |
| sgr-app:academic | ID `sha256:85bae2d179bd5106bce6b921c125beb577135fd06ab7eb75f935394f54311ea9` (construcción local, sin RepoDigest) |
| mysql:8.4 | `mysql@sha256:a81d043930e51745522bd5c430961cf8286f0a23f0a9a2a6e0108f7ea71b0902` |
| certbot/certbot:v5.4.0 | `certbot/certbot@sha256:c23159d30afdd9c97960578aa4654f5901de6cae394958f894074dedd55e599d` |
| phpmyadmin:5.2-apache | `phpmyadmin@sha256:fb0cb638f7d1c2529407921d86679b2b2faf5bb8542314821e9f16e7e3d2954f` |

## HTTPS y renovación

- Let’s Encrypt, emisor `YE1`; SAN crítico `IP Address:54.83.57.24`.
- Vigencia observada: **2026-11-03 02:55:22 UTC → 2026-11-09 18:55:21 UTC**.
- Huella pública SHA-256: `21:EB:62:42:2C:7B:98:5C:28:98:04:42:10:40:AA:CF:76:73:09:69:88:BE:54:81:AB:6F:9F:7F:59:9A:59:85`.
- Desde el equipo externo, sin `-k`: HTTP raíz **308**, HTTPS login **200**, media directa **404**, challenge HTTP inexistente **404** sin redirección.
- `sgr-certbot.timer`: activo y habilitado, dos ejecuciones diarias.
- Renovación `--dry-run`: **todas las renovaciones simuladas correctas**.
- Servicio de renovación ejecutado: `Result=success`, `ExecMainStatus=0`; `nginx -t` correcto. Esto no afirma haber observado un ciclo futuro de renovación automática ni un reinicio completo de EC2.

## phpMyAdmin y lector SQL

- Túnel temporal del verificador: `127.0.0.1:18080` local → `127.0.0.1:8080` remoto; cerrado después de las capturas.
- Desde fuera no se pudo abrir TCP 3306 ni 8080 durante la comprobación. Se combina esta observación con los bindings loopback y la ausencia de publicación MySQL; no se afirma inspección de la configuración AWS del Security Group.
- Cuenta `sgr_viewer`: únicamente `USAGE` global y `SELECT, SHOW VIEW` en `sgr.*`.
- `SHOW TABLES`: 27 tablas. Un `INSERT` dentro de una transacción fue rechazado con **1142**; el contador de migraciones permaneció en 39. La prueba contemplaba rollback si se permitía escribir inesperadamente.
- El `mysqli` de la imagen phpMyAdmin conectó y leyó las 27 tablas.
- Login cookie HTTP real, con credenciales mantenidas solo en memoria del servidor: **200**, y la estructura mostró `cuentas_usuario`, `django_migrations` y `organizacion_felicitacionreclamo`.
- La contraseña del lector permanece en `/etc/sgr/phpmyadmin-reader.env`, root 600; no se copió a esta evidencia, al chat ni a los argumentos de procesos.

## Capturas reales inspeccionadas

- [Login de SGR servido por HTTPS](ec2-54-83-57-24-login-https.png).
- [Formulario phpMyAdmin mediante túnel SSH](ec2-phpmyadmin-tunel.png).

Ambas fueron tomadas en navegador real e inspeccionadas. La segunda muestra el formulario vacío, no una captura autenticada de tablas. La consulta autenticada de estructura se verificó por HTTP privado como se describe arriba. El espacio de navegador fue finalizado y el túnel temporal detenido.

## Advertencia MySQL y pendientes explícitos

**Django emitió `models.W036`: MySQL no soporta la restricción única condicional `una_correccion_activa` de `actividades.CorreccionActividad`.** Esa protección no se creó a nivel de base. Es código preexistente del flujo R8; no se silenció la advertencia ni se afirmó equivalencia de concurrencia entre SQLite y MySQL. Su adaptación/validación requiere un alcance posterior explícito antes de asegurar ese comportamiento en producción.

- [x] Bootstrap/finalización, migraciones y versiones observados.
- [x] HTTPS público, redirección, media protegida y excepción ACME comprobados.
- [x] Timer, dry-run y recarga de Nginx comprobados.
- [x] phpMyAdmin privado inicial y posterior publicación HTTPS con doble capa y solo lectura comprobados.
- [x] Crear el Administrador privadamente y verificar acceso autenticado.
- [x] Configurar Gmail con una contraseña de aplicación nueva en `/etc/sgr/app.env` y comprobar restablecimiento de contraseña real por correo.
- [ ] Ensayar reinicio/persistencia y copia/restauración en estado aislado antes de uso con datos reales; aquí solo se verificaron los mounts.
- [ ] Decidir la adaptación/validación MySQL de la restricción condicional R8.

La contraseña de Gmail expuesta no se utilizó. No se incluyeron claves privadas ni cabeceras de cookies en esta evidencia. SSH conserva la huella registrada del [inventario](despliegue-54.83.57.24-inventario.md): su primera adquisición fue TOFU, no verificación por un canal independiente.

Guía: [despliegue paso a paso](../despliegue-ec2-paso-a-paso.md).
