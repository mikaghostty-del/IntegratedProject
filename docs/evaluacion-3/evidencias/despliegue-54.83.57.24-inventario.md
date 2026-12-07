# Inventario previo al despliegue en 54.83.57.24

**Estado: conexión SSH e inventario de solo lectura comprobados. No se instaló ni desplegó la aplicación.**

## Destino y acceso

| Comprobación | Resultado observado |
| --- | --- |
| Destino seleccionado por el usuario | IPv4 elástica pública `54.83.57.24` |
| Usuario SSH | `ec2-user` |
| Identidad local | PEM indicado por el usuario; utilizado como identidad SSH, sin mostrar ni transferir su contenido |
| Huella pública del servidor | ED25519 `SHA256:/A9f+YtwXXg8mDzCI8UisKWJsm/tLRpqF6jCprfcohY` |
| Registro de host | Primera conexión con TOFU (`accept-new`), guardada en un `known_hosts` local excluido de Git; no se verificó esta huella por un canal independiente |
| Administración | `sudo -n true` terminó correctamente |

La primera conexión emitió un aviso de OpenSSH por no negociar intercambio de claves poscuántico. No impidió el inventario; no se afirma protección poscuántica. Las conexiones posteriores deben exigir la huella guardada y detenerse si cambia.

## Recursos y estado

| Comprobación | Resultado observado |
| --- | --- |
| Sistema | Amazon Linux 2023, `x86_64` |
| Memoria total | 1909 MiB; 1616 MiB disponibles durante el inventario |
| Swap | 0 MiB |
| Disco raíz | 8,0 GiB, 1,6 GiB utilizados, 6,4 GiB disponibles |
| Puertos TCP en escucha | Solo 22, en IPv4 e IPv6 |
| Servicios consultados | Nginx, Docker, MariaDB, MySQL y Gunicorn: inactivos |
| Herramientas observadas | `/usr/bin/python3`; no aparecieron Docker, Nginx ni cliente MySQL en PATH |
| Rutas consultadas | `/opt/sgr`, `/srv/sgr` y `/var/www/sgr`: ausentes |

Estas observaciones son consistentes con el servidor nuevo informado por el usuario, pero no sustituyen el preflight completo del instalador ni prueban que no existan otros datos fuera de las rutas consultadas. No se borró ni modificó ningún recurso remoto. Los 6,4 GiB libres deben volver a comprobarse antes de descargar imágenes o construir la aplicación.

## Orden de comprobaciones

1. Verificar la existencia del PEM seleccionado sin mostrar su contenido.
2. Conectar por SSH sin contraseña interactiva ni reenvío de agente.
3. Consultar identidad, arquitectura y versión del sistema.
4. Consultar memoria, disco, servicios, listeners, herramientas y rutas objetivo.
5. Comprobar disponibilidad de sudo sin instalar paquetes ni escribir configuración remota.
6. Obtener la huella desde el registro local de host; mantenerlo excluido de Git.

El comando SSH de inventario terminó con **salida 0**. Las líneas de consola anteriores se transcribieron sin credenciales. No se toma este inventario como evidencia de aplicación, base, HTTPS, recuperación de contraseña o acceso funcional externo.

## Decisiones pendientes antes de instalar

- El instalador anterior generaba un certificado autofirmado de siete días. No equivale a HTTPS confiable en un navegador.
- La documentación oficial de [Let's Encrypt y Certbot, 11 de marzo de 2026](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/) permite certificados públicos para IP con Certbot 5.4 o posterior y perfil `shortlived`, con seis días de vigencia. Requiere validación pública, renovación automática y recarga de Nginx; debe probarse primero contra staging.
- Antes de registrar una cuenta o emitir el certificado se necesita elegir esa modalidad y aceptar los [términos aplicables de la CA](https://letsencrypt.org/repository/). No se aceptaron términos ni se emitió ningún certificado.
- La contraseña de aplicación compartida en el chat se considera expuesta: no se utilizó ni se transcribió. Gmail queda pendiente hasta su revocación y configuración privada de una nueva credencial.
- No se autorizó copiar una base local ni archivos de usuarios al servidor. La propuesta inicial es una base nueva; cualquier importación de datos debe decidirse aparte.

## Actualización de preparación autorizada

El usuario confirmó HTTPS público, términos/cuenta de la CA y base MySQL vacía, y pidió phpMyAdmin básico. Se preparó acceso de phpMyAdmin únicamente por túnel SSH y lector SQL de consulta. El host confirmó SELinux `Permissive` y Python 3.9.25, sin cambiar esa política.

Una sonda HTTP de 25 segundos, sin servir archivos ni escribir configuración persistente, respondió desde Internet exactamente `sgr-network-preflight`; la petición externa terminó con salida 0. Esto verifica ingreso por 80 en ese momento, no la aplicación ni el certificado. La sonda se cierra automáticamente antes de instalar Nginx.

Comprobaciones locales del candidato: 15 pruebas focalizadas, shell syntax y revisión dirigida aprobadas; suite completa de 910 pruebas, check limpio y sin deriva de migraciones. Se corrigió la espera de arranque de phpMyAdmin y la guía de copia/túnel con PEM. La guía ejecutable está en [paso a paso](../despliegue-ec2-paso-a-paso.md).

Instalación, migraciones, certificado público, renovación real, aplicación y correo permanecen pendientes de ejecutar y observar. La contraseña expuesta no se utilizó.
