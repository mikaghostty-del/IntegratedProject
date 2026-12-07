#!/usr/bin/env bash
# One-shot finalization after successful bootstrap. Never enable shell tracing.
set +x
set -Eeuo pipefail
help_text() { printf 'Usage: secure_finalize.sh [--plan] PUBLIC_IPV4 ACME_EMAIL\n       secure_finalize.sh --check-phpmyadmin\n       secure_finalize.sh --help\n'; }
arg_error() { printf 'error: %s\n' "$1" >&2; exit 2; }
fail() { printf 'error: %s; recursos conservados, no repetir a ciegas\n' "$1" >&2; exit 1; }
phase=arguments
trap 'printf "error: fase %s falló; recursos conservados, no repetir a ciegas\n" "$phase" >&2' ERR
check_phpmyadmin() {
    local ports deadline attempts
    ports=$(docker port sgr-phpmyadmin) || fail 'no se pudo inspeccionar puerto phpMyAdmin'
    [[ $ports == '80/tcp -> 127.0.0.1:8080' ]] || fail 'puerto phpMyAdmin inesperado'
    ports=$(docker port sgr-db) || fail 'no se pudo inspeccionar puerto de base'
    [[ -z $ports ]] || fail 'base publicada'
    deadline=$((SECONDS + 60))
    attempts=0
    until curl --fail --silent --output /dev/null --max-time 5 --noproxy '*' http://127.0.0.1:8080/; do
        attempts=$((attempts + 1))
        ((SECONDS < deadline && attempts < 12)) || fail 'phpMyAdmin no responde antes del plazo'
        sleep 1
    done
    printf 'phpMyAdmin: loopback y respuesta HTTP OK.\n'
}
if [[ $# == 1 && $1 == --help ]]; then help_text; exit 0; fi
if [[ $# == 1 && $1 == --check-phpmyadmin ]]; then
    phase=phpmyadmin_diagnostic
    check_phpmyadmin
    exit 0
fi
plan=0
if [[ ${1:-} == --plan ]]; then plan=1; shift; fi
[[ $# == 2 && $1 != --help ]] || arg_error 'expected PUBLIC_IPV4 ACME_EMAIL (see --help)'
ip=$1; email=$2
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
[[ $email =~ ^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || arg_error 'expected a valid ACME email'
if ((plan)); then printf 'Plan: %s; staging, TLS, renewal, phpMyAdmin (no changes).\n' "$ip"; exit 0; fi
((EUID == 0)) || arg_error 'real deployment requires root'
phase=preflight
. /etc/os-release
[[ $ID == amzn && $VERSION_ID == 2023 && $(uname -m) == x86_64 ]] || fail 'requiere Amazon Linux 2023 x86_64'
for cmd in docker nginx systemctl openssl curl ss df free; do command -v "$cmd" >/dev/null || fail "falta $cmd"; done
[[ -f /etc/sgr/app.env && -f /etc/sgr/db.env && -f /etc/nginx/conf.d/sgr.conf ]] || fail 'bootstrap no encontrado'
grep -Fxq "DJANGO_ALLOWED_HOSTS=$ip" /etc/sgr/app.env || fail 'IP no coincide con bootstrap'
for name in sgr-app sgr-db; do [[ $(docker inspect --format '{{.State.Running}}' "$name") == true ]] || fail "contenedor $name no activo"; done
docker network inspect sgr-private --format '{{.Name}}' | grep -Fxq sgr-private || fail 'red privada ausente'
[[ -z $(docker port sgr-db) ]] || fail 'base publicada'
[[ -z $(docker ps -aq --filter 'name=^/sgr-phpmyadmin$') ]] || fail 'phpMyAdmin existente'
[[ -z $(ss -H -ltn '( sport = :8080 )') ]] || fail 'puerto 8080 ocupado'
for path in /etc/sgr/phpmyadmin-reader.env /srv/sgr/acme /etc/letsencrypt /var/lib/letsencrypt /etc/sgr/certbot-staging /etc/sgr/renew-sgr.sh /etc/systemd/system/sgr-certbot.service /etc/systemd/system/sgr-certbot.timer /etc/nginx/conf.d/sgr.conf.previous /etc/nginx/conf.d/sgr.conf.candidate; do
    [[ ! -e $path && ! -L $path ]] || fail "recurso existente: $path"
done
# Refuse an existing account, rather than silently replacing credentials.
existing=$(docker exec sgr-db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot --batch --skip-column-names -e "SELECT COUNT(*) FROM mysql.user WHERE User = '\''sgr_viewer'\''"')
[[ $existing == 0 ]] || fail 'usuario sgr_viewer ya existe'
# Do not guess whether this small instance has enough capacity; display facts for operator.
df -h /; free -m
phase=acme_setup
umask 077
mkdir -p /srv/sgr/acme /etc/letsencrypt /var/lib/letsencrypt /etc/sgr/certbot-staging
chmod 755 /srv/sgr/acme
# bootstrap installed the reviewed Nginx template with the ACME exception.
grep -Fq 'location ^~ /.well-known/acme-challenge/' /etc/nginx/conf.d/sgr.conf || fail 'falta ruta ACME en Nginx'
nginx -t
systemctl reload nginx
phase=certbot_staging
docker run --rm -v /etc/sgr/certbot-staging:/etc/letsencrypt -v /srv/sgr/acme:/var/www/acme \
    certbot/certbot:v5.4.0 certonly --staging --non-interactive --agree-tos --email "$email" \
    --webroot -w /var/www/acme --preferred-profile shortlived --ip-address "$ip" --cert-name sgr-ip-staging
phase=certbot_production
docker run --rm -v /etc/letsencrypt:/etc/letsencrypt -v /var/lib/letsencrypt:/var/lib/letsencrypt \
    -v /srv/sgr/acme:/var/www/acme certbot/certbot:v5.4.0 certonly --non-interactive --agree-tos \
    --email "$email" --webroot -w /var/www/acme --preferred-profile shortlived --ip-address "$ip" --cert-name sgr-ip
phase=nginx
# Test the candidate independently, then the complete host configuration before reload.
cp -p /etc/nginx/conf.d/sgr.conf /etc/nginx/conf.d/sgr.conf.previous
sed -e 's|/etc/sgr/tls/server.crt|/etc/letsencrypt/live/sgr-ip/fullchain.pem|' \
    -e 's|/etc/sgr/tls/server.key|/etc/letsencrypt/live/sgr-ip/privkey.pem|' \
    /etc/nginx/conf.d/sgr.conf.previous > /etc/nginx/conf.d/sgr.conf.candidate
grep -Fq '/etc/letsencrypt/live/sgr-ip/fullchain.pem' /etc/nginx/conf.d/sgr.conf.candidate || fail 'configuración TLS inesperada'
printf 'events {}\nhttp { include /etc/nginx/conf.d/sgr.conf.candidate; }\n' > /etc/sgr/nginx-candidate.conf
nginx -t -c /etc/sgr/nginx-candidate.conf
chmod 644 /etc/nginx/conf.d/sgr.conf.candidate
mv /etc/nginx/conf.d/sgr.conf.candidate /etc/nginx/conf.d/sgr.conf
nginx -t
systemctl reload nginx
phase=renewal
cat > /etc/sgr/renew-sgr.sh <<'RENEW'
#!/usr/bin/env bash
set -Eeuo pipefail
set +x
docker run --rm -v /etc/letsencrypt:/etc/letsencrypt -v /var/lib/letsencrypt:/var/lib/letsencrypt -v /srv/sgr/acme:/var/www/acme certbot/certbot:v5.4.0 renew --cert-name sgr-ip
nginx -t
systemctl reload nginx
RENEW
chmod 700 /etc/sgr/renew-sgr.sh
cat > /etc/systemd/system/sgr-certbot.service <<'UNIT'
[Unit]
Description=Renew SGR IP certificate
[Service]
Type=oneshot
ExecStart=/etc/sgr/renew-sgr.sh
UNIT
cat > /etc/systemd/system/sgr-certbot.timer <<'UNIT'
[Unit]
Description=Renew SGR certificate twice daily
[Timer]
OnCalendar=*-*-* 00,12:00:00
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now sgr-certbot.timer
phase=viewer
password=$(openssl rand -hex 32)
printf 'MYSQL_USER=sgr_viewer\nMYSQL_PASSWORD=%s\n' "$password" > /etc/sgr/phpmyadmin-reader.env
chmod 600 /etc/sgr/phpmyadmin-reader.env
# SQL is passed on stdin, never as a process argument; root password stays in DB container.
printf "CREATE USER 'sgr_viewer'@'%%' IDENTIFIED BY '%s'; GRANT SELECT, SHOW VIEW ON sgr.* TO 'sgr_viewer'@'%%';\n" "$password" | docker exec -i sgr-db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -uroot'
unset password
phase=phpmyadmin
docker run -d --name sgr-phpmyadmin --restart unless-stopped --network sgr-private \
    -p 127.0.0.1:8080:80 -e PMA_HOST=sgr-db -e PMA_PORT=3306 phpmyadmin:5.2-apache >/dev/null
check_phpmyadmin
printf 'Finalización local terminada; faltan pruebas públicas y del lector.\n'
