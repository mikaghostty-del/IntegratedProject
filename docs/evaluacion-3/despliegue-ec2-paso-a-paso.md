# EC2: guía de despliegue y evidencia

**Infraestructura instalada y comprobada:** <https://54.83.57.24/login/>.
Ver [resultados y capturas reales](evidencias/despliegue-54.83.57.24-ejecucion.md).
Destino: `54.83.57.24`, usuario `ec2-user`, AL2023 x86_64; correo ACME
`contacto.sistema.sgr@gmail.com`. El operador creó el Administrador, verificó el
acceso a phpMyAdmin público y comprobó la recuperación de contraseña por SMTP con Gmail.

**En esta instancia no repetir el paso 3:** los scripts son de una sola ejecución.
Los pasos 1–4 describen la preparación y ejecución ya realizadas; para usar la
instancia actual, continuar con el paso 5 y la configuración privada pendiente.
Identidad SSH local, solo referencia del operador: `C:\Users\aleja\Downloads\backendeva3sgr.pem`.
Nunca subir ni mostrar la clave. Inventario anterior: 1909 MiB RAM, raíz 8 GiB
con 6,4 GiB libres, SELinux permissive, Python 3.9.25. Confirmar capacidad real
antes del build y las imágenes; no borrar datos para liberar espacio.

## 1. Antes de conectar

- Confirmar IP elástica, identidad del servidor y huella SSH por canal confiable.
- AWS: SSH 22 únicamente desde la IP administrativa; 80 y 443 públicos. No abrir
  8080, 8000 ni 3306. La DB será nueva y vacía; no importar datos locales.
- Revocar/reemplazar la contraseña de aplicación de Gmail expuesta. SMTP queda
  en consola hasta introducir la sustituta privadamente; nunca usar la anterior.
- Bootstrap es de **una sola ejecución**, no actualizador ni recuperación.
  Tras fallo conservar recursos y diagnosticar: no repetirlo ni borrar volúmenes.

## 2. Preparar una versión inmutable

Desde la raíz del checkout, tras revisión semántica de todos los archivos del
commit seleccionado y confirmación por el operador de HEAD:

```sh
git archive --format=tar HEAD manage.py requirements.txt requirements-deploy.txt .dockerignore config cuentas actividades agenda indicadores organizacion templates deploy/aws/Dockerfile deploy/aws/nginx.conf.example > source.tar
python deploy/aws/validate_release.py source.tar
sha256sum source.tar
```

Excluir claves, known_hosts, `.venv`, docs, evidencia, DB local, media y secretos.
El validador revisa estructura, **no garantiza ausencia de secretos dentro de
archivos**. No ejecutar ni extraer archivos no revisados. Antes de transferir,
confirmar que los tres scripts del checkout coinciden con el HEAD revisado:

```sh
git diff --exit-code HEAD -- deploy/aws/bootstrap.sh deploy/aws/secure_finalize.sh deploy/aws/validate_release.py
```

En Git Bash, usar el known_hosts local ignorado del inventario. Antes de
continuar, verificar su huella con `ssh-keygen -lf "$KH"` y por un canal
independiente con el operador; el primer contacto anterior fue TOFU, no prueba
independiente. Si falta o no coincide, detenerse y verificar la identidad antes
de registrar la clave pública del host; nunca desactivar la comprobación.

```sh
KEY='C:/Users/aleja/Downloads/backendeva3sgr.pem'
KH="$PWD/.venv/deploy-54.83.57.24/known_hosts"
ssh-keygen -lf "$KH"
SSH_OPTS=(-i "$KEY" -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$KH")
sha256sum source.tar deploy/aws/bootstrap.sh deploy/aws/secure_finalize.sh deploy/aws/validate_release.py
SHA=$(sha256sum source.tar); SHA=${SHA%% *}
STAGE=$(ssh "${SSH_OPTS[@]}" ec2-user@54.83.57.24 'umask 077; mktemp -d /tmp/sgr-upload.XXXXXXXX')
scp "${SSH_OPTS[@]}" source.tar deploy/aws/bootstrap.sh deploy/aws/secure_finalize.sh deploy/aws/validate_release.py "ec2-user@54.83.57.24:$STAGE/"
ssh "${SSH_OPTS[@]}" ec2-user@54.83.57.24 "sha256sum '$STAGE/source.tar' '$STAGE/bootstrap.sh' '$STAGE/secure_finalize.sh' '$STAGE/validate_release.py'"
```

Comparar **los cuatro hashes** remotos con los locales antes de seguir. Solo se
transfieren esos cuatro archivos, nunca el PEM. Si coinciden, crear la copia
privada root sin adoptar un directorio preexistente, verificar de nuevo el tar
contra SHA local y ejecutar el validador de la copia root antes de bootstrap:

```sh
ssh "${SSH_OPTS[@]}" ec2-user@54.83.57.24 "sudo test ! -e /root/sgr-release && sudo install -d -o root -g root -m 700 /root/sgr-release && sudo install -o root -g root -m 600 '$STAGE/source.tar' '$STAGE/bootstrap.sh' '$STAGE/secure_finalize.sh' '$STAGE/validate_release.py' /root/sgr-release/"
ssh "${SSH_OPTS[@]}" ec2-user@54.83.57.24 "printf '%s  %s\\n' '$SHA' /root/sgr-release/source.tar | sudo sha256sum -c - && sudo python3 /root/sgr-release/validate_release.py /root/sgr-release/source.tar"
```

Comprobar también los hashes de los tres scripts root contra los locales antes
de ejecutarlos:

```sh
ssh "${SSH_OPTS[@]}" ec2-user@54.83.57.24 'sudo sha256sum /root/sgr-release/bootstrap.sh /root/sgr-release/secure_finalize.sh /root/sgr-release/validate_release.py'
```

Si falla cualquier comando o comparación, detenerse. El archivo root debe
permanecer inmutable frente a otros usuarios durante validación y extracción;
no repetir la preparación a ciegas si falla a medias.

## 3. Inicializar y finalizar una vez

Solo después de verificar host, ingress, archivo, capacidad y estado vacío:

```sh
sudo bash /root/sgr-release/bootstrap.sh 54.83.57.24 /root/sgr-release/source.tar
sudo bash /root/sgr-release/secure_finalize.sh --plan 54.83.57.24 contacto.sistema.sgr@gmail.com
sudo bash /root/sgr-release/secure_finalize.sh 54.83.57.24 contacto.sistema.sgr@gmail.com
```

Bootstrap crea DB, migraciones y static con TLS autofirmado **temporal**, no
confiable públicamente. Finalización usa Certbot 5.4 en Docker y ACME webroot:
staging separado, luego producción IP `sgr-ip`, con términos CA aceptados.
Cualquier error conserva estado y secretos; detenerse y revisar la fase, sin
repetir ciegamente ninguno de los dos scripts ni borrar volúmenes. Una falla
puede dejar TLS, cuenta, timer o contenedor parcialmente creados; reanudar solo
tras diagnóstico y decisión explícita. No cambiar SELinux silenciosamente.

## 4. Comprobar externamente y registrar evidencia

```sh
curl -I http://54.83.57.24/
curl -I https://54.83.57.24/
sudo systemctl status sgr-certbot.timer
sudo systemctl list-timers sgr-certbot.timer
sudo docker run --rm -v /etc/letsencrypt:/etc/letsencrypt -v /var/lib/letsencrypt:/var/lib/letsencrypt -v /srv/sgr/acme:/var/www/acme certbot/certbot:v5.4.0 renew --cert-name sgr-ip --dry-run
sudo docker image inspect --format '{{.Id}} {{json .RepoDigests}}' certbot/certbot:v5.4.0 phpmyadmin:5.2-apache mysql:8.4 sgr-app:academic
sudo docker port sgr-db
sudo docker port sgr-phpmyadmin
sudo bash /root/sgr-release/secure_finalize.sh --check-phpmyadmin
```

El diagnóstico `--check-phpmyadmin` solo consulta puertos Docker y espera la
respuesta HTTP local: no crea contenedores ni modifica usuarios o datos. Limita
cada petición a cinco segundos y los reintentos a un plazo aproximado de un minuto.

No usar `-k` para demostrar confianza. Registrar resolución de patch phpMyAdmin,
digests y fecha sin `docker inspect` completo (puede revelar entorno). Confirmar
HTTP 308 salvo ACME, HTTPS confiable y acceso externo no disponible en 3306/8080.
Verificar persistencia DB y media, autorización de media, login y funcionalidad;
definir respaldo y prueba de restauración privados de volumen MySQL y media
antes de uso real. Un dry-run no sustituye prueba de renovación real.

| Evidencia | Estado |
|---|---|
| Certificado público y cadena verificados sin `-k` | [x] HTTPS 200 y HTTP 308; LE para la IP |
| Timer y renovación dry-run | [x] activo/habilitado; simulación y servicio correctos |
| Loopback, DB sin puerto y túnel | [x] bindings y acceso por túnel comprobados |
| phpMyAdmin: login cookie, tablas, lectura sin escritura | [x] 27 tablas; INSERT rechazado 1142, sin cambios |
| Login/operaciones autenticadas de SGR y SMTP | [x] Administrador creado y recuperación de contraseña por Gmail verificada |
| Persistencia, respaldo y recuperación | [ ] mounts configurados; no se ensayó restauración |

## 5. Administrador y acceso actual a phpMyAdmin

phpMyAdmin ya está publicado en **<https://54.83.57.24/phpmyadmin/>**, sin filtro
IP en Nginx y con dos autenticaciones. Seguir [la guía de acceso](phpmyadmin-publico.md)
y consultar [la evidencia real](evidencias/phpmyadmin-publico-54.83.57.24.md).
La prueba por túnel de la instalación inicial queda como evidencia histórica.

Crear administrador de producto interactivamente, completar rol y demás campos
obligatorios que solicite la aplicación; no usar contraseña predeterminada:

```sh
sudo docker exec -it sgr-app python manage.py createsuperuser
```

Elegir **Administrador** cuando pregunte el rol. La contraseña se escribe solo
en ese terminal privado; no copiarla al chat ni a las capturas. Para abrir la
sesión interactiva desde Git Bash, con las variables verificadas del paso 2:

```sh
ssh -t "${SSH_OPTS[@]}" ec2-user@54.83.57.24 'sudo docker exec -it sgr-app python manage.py createsuperuser'
```

Para phpMyAdmin ya no hace falta túnel. No usar la antigua URL localhost:
la configuración actual genera enlaces hacia el prefijo HTTPS público.
SSH se conserva únicamente para administración y lectura privada de credenciales:

```sh
sudo less /etc/sgr/phpmyadmin-panel.env
sudo less /etc/sgr/phpmyadmin-reader.env
```

El primer diálogo usa `sgr_panel`/`PANEL_PASSWORD`; el formulario SQL usa
`sgr_viewer`/`MYSQL_PASSWORD`. Salir de cada visor con `q`. No grabar ni compartir
ese terminal; entregar las credenciales solo por canal privado a colegas autorizados.
No compartir el PEM ni las contraseñas de SGR/Gmail. El lector conserva únicamente
SELECT y SHOW VIEW en `sgr.*`; el panel rechaza otras cuentas SQL.
No habilitar PMA_USER/PMA_PASSWORD ni selección arbitraria de servidor.

## 6. SMTP habilitado y verificado

La contraseña de aplicación reemplazo se introdujo privadamente en `/etc/sgr/app.env`
(`root:root 600`) con `DJANGO_MAIL_MODE=smtp`, `DJANGO_SMTP_HOST=smtp.gmail.com`,
`DJANGO_SMTP_PORT=587` y `DJANGO_SMTP_USER=contacto.sistema.sgr@gmail.com`,
recreando `sgr-app` sobre la misma red y volúmenes. Se comprobó la apertura TLS
del backend SMTP (`get_connection().open() == True`) y la recepción real del
correo de restablecimiento de contraseña.

## 7. Advertencia de compatibilidad y límites

El despliegue emitió `models.W036`: MySQL no crea la restricción única condicional
`una_correccion_activa` de `actividades.CorreccionActividad` (flujo R8 preexistente).
No se silenció ni se modificó ese comportamiento. Antes de asegurar equivalencia
de concurrencia con SQLite o usarlo con datos reales, requiere adaptación y
comprobación con alcance explícito. Ver el registro de ejecución para la advertencia
y los límites observados.

Las credenciales antiguas de Gmail no se usaron. El administrador de SGR, el
acceso público protegido a phpMyAdmin y la prueba de recuperación de contraseña
por correo quedaron verificados. Los mounts se observaron; no se afirman reinicio
integral, copia/restauración o una futura renovación automática ya observados.

Referencias: [Let's Encrypt IP y certificados cortos](https://letsencrypt.org/2026/03/11/shorter-certs-certbot/),
[phpMyAdmin setup](https://docs.phpmyadmin.net/en/latest/setup.html).
