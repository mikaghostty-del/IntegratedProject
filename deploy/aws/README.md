# EC2 académico: despliegue aislado, pendiente de verificar

Para el destino seleccionado y TLS confiable, seguir la [guía paso a paso](../../docs/evaluacion-3/despliegue-ec2-paso-a-paso.md). La referencia histórica siguiente no demuestra ejecución; no usar su IP de ejemplo para el destino seleccionado.

Plan para una sola EC2 Amazon Linux 2023.12 x86_64: Nginx del host termina
TLS → Gunicorn en `127.0.0.1:8000` → MySQL 8.4 en red Docker privada.
No es evidencia de despliegue. Se confirmó el inventario del host; aún faltan
build, controlador, MySQL, migraciones, TLS y pruebas públicas reales (T3).
Python 3.9 del host no se usa: la imagen usa Python 3.13 para Django 6.1.
Con ~2 GB RAM y 6,4 GB libres, comprobar capacidad antes del build; no borrar
recursos existentes para obtener espacio. No se requiere Compose.

## Ruta rápida: bootstrap de UNA sola ejecución (T3)

`bootstrap.sh` prepara una EC2 **nueva, dedicada**, Amazon Linux 2023 x86_64.
No es instalador reutilizable, herramienta de actualización ni recuperación.
La preparación y las pruebas CLI locales NO demuestran un despliegue AWS.
El padre/operador ejecuta remotamente; no ejecutar argumentos válidos en el PC.

1. Confirmar instancia, capacidad (build + MySQL en 2 GB RAM/6,4 GB libres),
   autorización y reglas de red indicadas abajo. No instalar con otros servicios.
2. Transferir un `.tar` de fuentes **revisado**, sin secretos ni DB local, y el
   script por separado. El archivo debe permanecer propiedad de root, no
   modificable por otros usuarios, durante validación y extracción. No incluir
   claves SSH. Entradas relativas desde raíz del proyecto, sin directorio padre.
3. Ejecutar una vez como root, con IPv4 pública actual y ruta absoluta del tar:

   ```sh
   bash deploy/aws/bootstrap.sh --help
   sudo bash /ruta/bootstrap.sh 54.83.57.24 /ruta/source.tar
   ```

El tar permite solo `manage.py`, `requirements.txt`, `requirements-deploy.txt`,
`.dockerignore`, los árboles `config`, `cuentas`, `actividades`, `agenda`,
`indicadores`, `organizacion`, `templates`, y **solo** `deploy/aws/Dockerfile` y
`deploy/aws/nginx.conf.example` dentro de deploy (más sus directorios).
Debe contener los dos archivos de requisitos, manage.py, Dockerfile, plantilla
Nginx y `config/settings_ec2.py`. No enlaces, dispositivos, rutas absolutas,
`..`, `.env*`, `.git`, `.venv`, `__pycache__`, `.pem`, `.key`, `.sqlite3`, `.pyc`.
Esta whitelist estructural no audita contenido: el operador revisa cada archivo
antes de empaquetar. No archivar todo el checkout sin filtrarlo.

### Contrato público y errores

`--help` solo imprime, exit 0, stderr vacío:

```text
Usage: bootstrap.sh PUBLIC_IPV4 SOURCE.tar
One-shot fresh dedicated Amazon Linux 2023 host; run as root.
```

Errores de argumentos: exit 2, stdout vacío, antes de cualquier mutación.

| Entrada | stderr (una línea) |
|---|---|
| Cantidad distinta de dos, o `--help` acompañado | `error: expected PUBLIC_IPV4 SOURCE.tar (see --help)` |
| IPv4 malformada, privada/reservada, ceros iniciales o texto de shell | `error: expected a public unicast IPv4 address` |
| Tar inexistente, ilegible, enlace o sin extensión .tar | `error: source must be an existing readable regular .tar archive` |
| Contenido de tar fuera de whitelist | `error: archive must contain only reviewed whitelisted source files` |
| Ejecución real sin root | `error: real deployment requires root` |

El preflight de solo lectura rechaza `/srv/sgr`, `/etc/sgr`, configuración propia
Nginx, contenedores sgr-app/sgr-db, red sgr-private, volumen sgr-mysql-data e
imagen sgr-app:academic existentes, puertos ocupados 80/443/8000/3306 y daemon
Docker instalado pero no inspeccionable. No adopta, borra, limpia ni reutiliza.
Instala solo Docker, Nginx y openssl con dnf (dependencias normales incluidas),
sin upgrade global ni cambiar Python del host; curl, ss, timeout, tar y python3
son prerrequisitos. El runtime Python 3.13 lo proporciona la imagen existente.

Genera secretos aleatorios remotos en `/etc/sgr/{app,db}.env` root:root 600,
directorio 700; nunca imprimirlos ni ejecutar con trazado. Docker/root pueden
leerlos: no conceder acceso al daemon a usuarios no confiables. MySQL 8.4 usa
volumen NUEVO sin puerto publicado; la sonda SELECT 1 autentica al usuario sgr
con contraseña en entorno, no argumentos. Deadline 180 s, sondas de máximo 5 s.
Solo después migra UNA vez y recolecta static con UID 10001, luego arranca app
no root en loopback. No seed/import/reset ni administrador automático.

TLS autofirmado temporal dura **7 días**, SAN IPv4; no es confiable públicamente. Certificado y clave quedan en
`/etc/sgr/tls` root 700 (archivos 600). Compartir únicamente el certificado
público y verificar huella por canal independiente para confiar en el navegador;
jamás compartir la clave ni saltarse TLS. Cambiar IP invalida hosts/SAN.
La configuración propia tiene server_name explícito, sin default_server, y no
modifica sitios empaquetados. HTTP redirige salvo la ruta ACME; media no tiene alias.
`nginx -t` precede al arranque. SELinux no se desactiva ni se cambia su política:
si bloquea proxy/static, detenerse y revisar etiquetas/permisos con el operador.
Los bind mounts Docker usan `:Z`; una política enforcing puede necesitar una
etiqueta compartida apropiada para static y autorización explícita del proxy.

Sondas locales: puertos Docker, HEAD HTTPS con certificado público mediante
`--cacert --resolve` (sin `-k`), HEAD HTTP 308 y media 404. Readiness HTTPS tiene
deadline 60 s, sondas de máximo 5 s. No envían credenciales ni imprimen cookies.
Solo readiness se sondea repetidamente: no se reintenta instalar/build/migrar.
Cualquier fallo detiene la ejecución y conserva recursos para diagnóstico;
**no volver a ejecutar** ni borrar recursos para forzar el preflight. Un fallo
puede dejar servicios activos y migraciones parciales; el operador decide cómo
continuar tras revisar el estado, sin publicar logs sensibles ni docker inspect.

Después del éxito, crear administrador **interactivamente**:

```sh
sudo docker run --rm -it --network sgr-private --env-file /etc/sgr/app.env \
  sgr-app:academic python manage.py createsuperuser
```

Registrar versiones/digests sin inspect completo, resultados públicos externos,
login, permisos, persistencia y CRUD antes de atribuir S3/S4/S6 como demostrados.
La suite previa de 445 pruebas no cubre este script ni demuestra AWS. Las pruebas
CLI nuevas solo ejercitan ayuda/errores sin recursos reales. Los siguientes
apartados son referencia manual, **no pasos adicionales tras el bootstrap**.

## 1. Preparar host y entorno externo

Operador autorizado: instalar Docker siguiendo la guía oficial de AL2023 y
Nginx con el gestor del host. Estos pasos no se han ejecutado aquí.
En el grupo de seguridad permitir 443; 80 solo para redirección y SSH solo
desde la IP administrativa. Nunca abrir 3306 ni 8000.

Crear fuera del repositorio dos archivos de entorno, modo 600, en directorio
700; las variables `APP_ENV_FILE` y `DB_ENV_FILE` de los comandos siguientes
son sus ubicaciones elegidas por el operador. No versionarlos ni imprimirlos.
Docker recibe secretos en entorno: restringir también acceso al daemon.

| Archivo | Variables requeridas |
|---|---|
| Aplicación | `DJANGO_SETTINGS_MODULE=config.settings_ec2`, `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_HOST=sgr-db`, `MYSQL_PORT=3306` |
| MySQL oficial | `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_ROOT_PASSWORD` |

Usar una clave Django aleatoria de al menos 50 caracteres, no prefijo
`django-insecure-`. Nombres de DB/usuario: letras, números o guion bajo; usuario
no root. Contraseñas distintas y fuertes; root solo para administración.
Los tres valores de aplicación de DB deben coincidir con los del contenedor.
Hosts: nombres DNS o IPv4 explícitos separados por comas, sin comodines,
esquemas ni puertos. Orígenes CSRF: `https://` con esos mismos hosts, sin ruta,
solo puerto 443 opcional. Ejemplo público no secreto: host `sgr.example.org`,
origen `https://sgr.example.org`. No se cargan archivos .env automáticamente.
No definir `DJANGO_DB_NAME` local en este entorno.

Preparar directorios persistentes del host: `/srv/sgr/media` propietario
10001:10001 modo 700, `/srv/sgr/static` propietario 10001:10001 modo 755.
Nginx solo necesita lectura de static, jamás de media. Mantener SELinux activo:
ajustar etiquetas de los bind mounts y permiso de proxy local según política
del host; verificar denegaciones, no resolverlas con chmod 777 ni desactivación.
La imagen ejecuta la aplicación como UID/GID 10001, no root.

## 2. Construir e inicializar una base NUEVA

Comandos propuestos para ejecutar desde la raíz del código, después de revisar
los archivos de entorno y confirmar que NO existe una DB que deba conservarse:

```sh
docker build -f deploy/aws/Dockerfile -t sgr-app:academic .
docker network create sgr-private
docker volume create sgr-mysql-data
docker run -d --name sgr-db --restart unless-stopped \
  --network sgr-private --env-file "$DB_ENV_FILE" \
  -v sgr-mysql-data:/var/lib/mysql mysql:8.4
```

La red bridge es privada para la comunicación entre contenedores; MySQL NO
publica puertos (no agregar `-p`). El volumen debe ser nuevo y vacío: la imagen
oficial solo inicializa credenciales/DB en ese caso. Nunca reutilizar ni borrar
un volumen desconocido. Registrar digest de ambas imágenes en la evidencia.

Esperar disponibilidad real, no un tiempo fijo. Este sondeo solicita la clave
interactivamente, sin ponerla en argumentos ni historial:

```sh
docker exec -it sgr-db mysql --user=root --password \
  --execute='SELECT VERSION(), 1;'
```

Solo tras éxito y confirmación de DB nueva vacía, ejecutar UNA VEZ migraciones:

```sh
docker run --rm --network sgr-private --env-file "$APP_ENV_FILE" \
  sgr-app:academic python manage.py migrate --noinput
docker run --rm --env-file "$APP_ENV_FILE" \
  -v /srv/sgr/static:/app/staticfiles \
  sgr-app:academic python manage.py collectstatic --noinput
docker run --rm -it --network sgr-private --env-file "$APP_ENV_FILE" \
  sgr-app:academic python manage.py createsuperuser
docker run -d --name sgr-app --restart unless-stopped \
  --network sgr-private --env-file "$APP_ENV_FILE" \
  -p 127.0.0.1:8000:8000 \
  -v /srv/sgr/media:/app/media \
  -v /srv/sgr/static:/app/staticfiles \
  sgr-app:academic
```

El administrador se crea mediante el prompt, nunca con una clave en código.
El arranque NO migra, importa SQLite, resetea ni carga datos demo. No ejecutar
comandos de seed/reset. Respaldar DB y media de forma privada antes de cambios
posteriores; definir recuperación antes de un uso no académico.

## 3. Activar TLS antes de iniciar sesión

Adaptar `nginx.conf.example`: reemplazar los tres marcadores con hostname y
ubicaciones administradas fuera del repositorio. Instalar certificado/cadena
y clave con permisos restringidos. Verificar configuración con `sudo nginx -t`
antes de recargar Nginx. El proxy sobrescribe la cabecera de esquema; Gunicorn
solo debe ser alcanzable desde el host, nunca desde Internet.

Un certificado autofirmado académico cifra, pero NO es HTTPS públicamente
confiable. Verificar su huella por canal independiente e instalar confianza
en el cliente de prueba; para acceso público usar certificado de CA válido.
Nunca enviar credenciales por HTTP ni usar `curl -k` como prueba de confianza.
El puerto 80 solo redirige: acceder directamente a HTTPS para autenticarse.

## 4. Evidencia pendiente (no confundir con pruebas locales)

- Ejecutar `python manage.py check --deploy` dentro de la imagen con entorno
  EC2 y revisar advertencias; definir HSTS solo cuando TLS confiable esté probado.
- Desde un cliente externo: `curl -I https://sgr.example.org/` con CA confiable
  (o `--cacert "$ACADEMIC_CA_FILE"` para la CA académica verificada).
- `curl -I http://sgr.example.org/` debe redirigir sin enviar credenciales;
  `https://sgr.example.org/media/prueba` debe devolver 404.
- Comprobar `docker port sgr-app` (solo 127.0.0.1:8000) y
  `docker port sgr-db` (sin salida); confirmar inaccesibles 8000/3306 externamente.
- Crear evidencia con usuario autorizado por la vista protegida existente;
  comprobar descarga permitida y denegación con otro usuario/sin sesión. Nunca
  configurar alias Nginx para `/app/media`; ese directorio permanece privado.
- Registrar fecha, responsable, versiones y resultados de CRUD/login, persistencia
  y autorización. No adjuntar secretos, claves, cookies ni datos personales.

La configuración SQLite local y su clave efímera de desarrollo no se cambian.
Las pruebas de importación sin mysqlclient no demuestran compatibilidad real
con MySQL, ni que este procedimiento haya sido ejecutado en AWS.

## Key Learnings

- Docker aísla Python compatible sin sustituir Python 3.9 del host AL2023.
- Nginx empaquetado puede tener default_server: el sitio propio usa nombre
  explícito sin competir por ese atributo; nunca modificar otros sitios.
- Una sonda MySQL root no demuestra acceso de la aplicación: usar SELECT 1 con
  el usuario y DB reales, contraseña en entorno y deadline acotado.
- TLS autofirmado y CLI verde son preparación, no evidencia de confianza pública
  ni de funcionamiento en AWS. La evidencia remota sigue pendiente hasta medirla.

## Referencias

- https://docs.djangoproject.com/en/6.1/faq/install/
- https://docs.djangoproject.com/en/6.1/ref/databases/#mysql-notes
- https://hub.docker.com/_/mysql
- https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html
