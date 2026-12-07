#!/usr/bin/env bash
# One-shot only. Never trace this script: environment contains generated secrets.
set +x
set -Eeuo pipefail
help_text() {
    printf 'Usage: bootstrap.sh PUBLIC_IPV4 SOURCE.tar\nOne-shot fresh dedicated Amazon Linux 2023 host; run as root.\n'
}
arg_error() { printf 'error: %s\n' "$1" >&2; exit 2; }
fail() { printf 'error: %s; resources retained, do not rerun\n' "$1" >&2; exit 1; }
phase=arguments
trap 'printf "error: phase %s failed; resources retained, do not rerun\n" "$phase" >&2' ERR
if [[ $# == 1 && $1 == --help ]]; then help_text; exit 0; fi
[[ $# == 2 && $1 != --help ]] || arg_error 'expected PUBLIC_IPV4 SOURCE.tar (see --help)'
ip=$1
[[ $ip =~ ^([1-9][0-9]{0,2})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || arg_error 'expected a public unicast IPv4 address'
IFS=. read -r a b c d <<< "$ip"
for octet in "$a" "$b" "$c" "$d"; do
    [[ $octet == 0 || $octet != 0* ]] && ((10#$octet <= 255)) || arg_error 'expected a public unicast IPv4 address'
done
if ((a == 10 || a == 127 || a >= 224 || (a == 169 && b == 254) ||
     (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168) ||
     (a == 100 && b >= 64 && b <= 127) || (a == 192 && b == 0) ||
     (a == 198 && (b == 18 || b == 19 || b == 51)) || (a == 203 && b == 0 && c == 113))); then
    arg_error 'expected a public unicast IPv4 address'
fi
archive=$2
[[ $archive == *.tar && -f $archive && -r $archive && ! -L $archive ]] || arg_error 'source must be an existing readable regular .tar archive'
# Read-only archive validation before any mutation. Only plain files/directories,
# no links, devices, traversal, credentials, local DBs or unexpected roots.
python3 - "$archive" <<'PY'
import sys, tarfile
from pathlib import PurePosixPath
roots = {'manage.py', 'requirements.txt', 'requirements-deploy.txt', '.dockerignore',
         'config', 'cuentas', 'actividades', 'agenda', 'indicadores', 'organizacion',
         'templates', 'deploy'}
required = {'manage.py', 'requirements.txt', 'requirements-deploy.txt',
            'deploy/aws/Dockerfile', 'deploy/aws/nginx.conf.example', 'config/settings_ec2.py'}
try:
    with tarfile.open(sys.argv[1], 'r:') as tar:
        seen = set()
        for member in tar:
            name = member.name.removeprefix('./')
            path = PurePosixPath(name)
            if (not name or path.is_absolute() or '..' in path.parts or
                path.parts[0] not in roots or name in seen or
                not (member.isfile() or member.isdir()) or
                any(p.startswith('.env') or p in {'.git', '__pycache__', '.venv'} for p in path.parts) or
                path.suffix.lower() in {'.pem', '.key', '.sqlite3', '.pyc'} or
                (path.parts[0] == 'deploy' and name not in {'deploy', 'deploy/aws',
                 'deploy/aws/Dockerfile', 'deploy/aws/nginx.conf.example'})):
                raise ValueError()
            seen.add(name)
        if not required <= seen:
            raise ValueError()
except (OSError, tarfile.TarError, ValueError):
    print('error: archive must contain only reviewed whitelisted source files', file=sys.stderr)
    sys.exit(2)
PY
((EUID == 0)) || arg_error 'real deployment requires root'
phase=preflight
printf 'phase: preflight\n'
source /etc/os-release
[[ $ID == amzn && $VERSION_ID == 2023 && $(uname -m) == x86_64 ]] || fail 'requires Amazon Linux 2023 x86_64'
for cmd in ss curl timeout tar systemctl dnf python3; do command -v "$cmd" >/dev/null || fail "missing prerequisite $cmd"; done
for path in /srv/sgr /etc/sgr /etc/nginx/conf.d/sgr.conf; do
    [[ ! -e $path && ! -L $path ]] || fail "existing $path"
done
listening_ports=$(ss -H -ltn '( sport = :80 or sport = :443 or sport = :8000 or sport = :3306 )') || fail 'listening port inspection failed'
[[ -z $listening_ports ]] || fail 'conflicting listening port'
# Refuse existing daemon state even if the daemon is stopped. This is not an
# adoption/recovery tool. A fresh Docker installation has no such directories.
if command -v docker >/dev/null; then
    docker info >/dev/null 2>&1 || fail 'existing Docker daemon unavailable for resource preflight'
    for name in sgr-app sgr-db; do
        containers=$(docker ps -aq --filter "name=^/${name}$") || fail "container inspection failed for $name"
        [[ -z $containers ]] || fail "existing container $name"
    done
    volumes=$(docker volume ls -q --filter name='^sgr-mysql-data$') || fail 'database volume inspection failed'
    [[ -z $volumes ]] || fail 'existing database volume'
    networks=$(docker network ls -q --filter name='^sgr-private$') || fail 'private network inspection failed'
    [[ -z $networks ]] || fail 'existing private network'
elif [[ -e /var/lib/docker ]]; then
    fail 'existing Docker state without inspectable daemon'
fi
# Existing academic image must not be overwritten either.
if command -v docker >/dev/null; then
    images=$(docker image ls -q sgr-app:academic) || fail 'application image inspection failed'
    [[ -z $images ]] || fail 'existing application image'
fi
phase=packages
printf 'phase: packages\n'
dnf install -y docker nginx openssl
systemctl enable --now docker
phase=directories
printf 'phase: directories\n'
umask 077
mkdir /srv/sgr /etc/sgr
chmod 755 /srv/sgr
mkdir /srv/sgr/source /srv/sgr/static /srv/sgr/media /etc/sgr/tls
chmod 700 /etc/sgr /etc/sgr/tls /srv/sgr/media /srv/sgr/source
chmod 755 /srv/sgr/static
chown 10001:10001 /srv/sgr/static /srv/sgr/media
tar --extract --file "$archive" --directory /srv/sgr/source --no-same-owner --no-same-permissions
chmod -R a+rX /srv/sgr/source
# Parent supplies a reviewed archive, owned by root and immutable to other users
# for the duration of validation/extraction. Never transfer local private data.
phase=secrets
printf 'phase: secrets\n'
db_password=$(openssl rand -hex 32)
root_password=$(openssl rand -hex 32)
secret=$(openssl rand -hex 48)
printf 'MYSQL_DATABASE=sgr\nMYSQL_USER=sgr\nMYSQL_PASSWORD=%s\nMYSQL_ROOT_PASSWORD=%s\n' "$db_password" "$root_password" > /etc/sgr/db.env
printf 'DJANGO_SETTINGS_MODULE=config.settings_ec2\nDJANGO_DEBUG=0\nDJANGO_SECRET_KEY=%s\nDJANGO_ALLOWED_HOSTS=%s\nDJANGO_CSRF_TRUSTED_ORIGINS=https://%s\nMYSQL_DATABASE=sgr\nMYSQL_USER=sgr\nMYSQL_PASSWORD=%s\nMYSQL_HOST=sgr-db\nMYSQL_PORT=3306\n' "$secret" "$ip" "$ip" "$db_password" > /etc/sgr/app.env
chmod 600 /etc/sgr/*.env
unset db_password root_password secret
phase=database
printf 'phase: database\n'
docker network create sgr-private >/dev/null
docker volume create sgr-mysql-data >/dev/null
docker run -d --name sgr-db --restart unless-stopped --network sgr-private \
    --env-file /etc/sgr/db.env -v sgr-mysql-data:/var/lib/mysql mysql:8.4 >/dev/null
# App-user authentication and database selection, bounded per probe and overall.
# MYSQL_PWD stays in container environment, never a CLI argument or probe output.
deadline=$((SECONDS + 180))
until timeout 5 docker exec sgr-db sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql --user="$MYSQL_USER" --database="$MYSQL_DATABASE" --batch --skip-column-names --execute="SELECT 1"' 2>/dev/null | grep -qx 1; do
    ((SECONDS < deadline)) || fail 'database readiness deadline exceeded'
    sleep 2
done
printf 'probe: database app-user SELECT 1 OK\n'
phase=application
printf 'phase: application\n'
docker build -f /srv/sgr/source/deploy/aws/Dockerfile -t sgr-app:academic /srv/sgr/source
docker run --rm --network sgr-private --env-file /etc/sgr/app.env sgr-app:academic python manage.py migrate --noinput
docker run --rm --network sgr-private --env-file /etc/sgr/app.env \
    -v /srv/sgr/static:/app/staticfiles:Z sgr-app:academic python manage.py collectstatic --noinput
docker run -d --name sgr-app --restart unless-stopped --network sgr-private \
    --env-file /etc/sgr/app.env -p 127.0.0.1:8000:8000 \
    -v /srv/sgr/media:/app/media:Z -v /srv/sgr/static:/app/staticfiles:Z sgr-app:academic >/dev/null
phase=tls
printf 'phase: tls\n'
openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 7 \
    -subj "/CN=$ip" -addext "subjectAltName=IP:$ip" \
    -keyout /etc/sgr/tls/server.key -out /etc/sgr/tls/server.crt 2>/dev/null
chmod 600 /etc/sgr/tls/*
sed -e "s/<HOSTNAME>/$ip/g" \
    -e 's|<CERTIFICATE_FILE>|/etc/sgr/tls/server.crt|g' \
    -e 's|<PRIVATE_KEY_FILE>|/etc/sgr/tls/server.key|g' \
    /srv/sgr/source/deploy/aws/nginx.conf.example > /etc/nginx/conf.d/sgr.conf
chmod 644 /etc/nginx/conf.d/sgr.conf
# Do not disable SELinux or alter policy silently. Fail for operator diagnosis
# when enforcing policy needs explicit proxy/static labeling authorization.
nginx -t
systemctl enable --now nginx
phase=probes
printf 'phase: probes\n'
app_ports=$(docker port sgr-app) || fail 'application published port inspection failed'
[[ $app_ports == '8000/tcp -> 127.0.0.1:8000' ]] || fail 'unexpected application published port'
db_ports=$(docker port sgr-db) || fail 'database published port inspection failed'
[[ -z $db_ports ]] || fail 'unexpected database published port'
# Bounded readiness, no login or credentials; trust the generated PUBLIC cert.
deadline=$((SECONDS + 60))
until code=$(curl --silent --show-error --head --output /dev/null --write-out '%{http_code}' \
    --max-time 5 --noproxy '*' --cacert /etc/sgr/tls/server.crt \
    --resolve "$ip:443:127.0.0.1" "https://$ip/") && [[ $code == 200 || $code == 302 ]]; do
    ((SECONDS < deadline)) || fail 'HTTPS readiness deadline exceeded'
    sleep 2
done
[[ $(curl --silent --show-error --head --output /dev/null --write-out '%{http_code}' --max-time 5 --noproxy '*' --resolve "$ip:80:127.0.0.1" "http://$ip/") == 308 ]] || fail 'HTTP redirect probe'
[[ $(curl --silent --show-error --head --output /dev/null --write-out '%{http_code}' --max-time 5 --noproxy '*' --cacert /etc/sgr/tls/server.crt --resolve "$ip:443:127.0.0.1" "https://$ip/media/probe") == 404 ]] || fail 'protected media probe'
printf 'probe: loopback app, unpublished database, HTTPS, HTTP redirect, protected media OK\nAcademic TLS expires in 7 days; verify public certificate fingerprint and trust manually.\nCreate admin interactively as documented. External access and functional evidence remain pending.\n'
