#!/usr/bin/env bash
# One-shot publication of the existing local phpMyAdmin; no database changes.
set +x
set -Eeuo pipefail
arg_error() { printf 'error: %s\n' "$1" >&2; exit 2; }
fail() { printf 'error: %s; recursos conservados, no repetir a ciegas\n' "$1" >&2; exit 1; }
help_text() {
    printf 'Usage: publish_phpmyadmin.sh [--plan] PUBLIC_IPV4\n       publish_phpmyadmin.sh --render-config PUBLIC_IPV4\n       publish_phpmyadmin.sh --help\n'
}
render_nginx() {
    cat <<'NGINX'
    location = /phpmyadmin {
        auth_basic "SGR phpMyAdmin";
        auth_basic_user_file /etc/nginx/sgr-phpmyadmin.htpasswd;
        proxy_pass http://127.0.0.1:8080/;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Authorization "";
        proxy_cookie_path ~^/$ /phpmyadmin/;
    }
    location ^~ /phpmyadmin/ {
        auth_basic "SGR phpMyAdmin";
        auth_basic_user_file /etc/nginx/sgr-phpmyadmin.htpasswd;
        proxy_pass http://127.0.0.1:8080/;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Authorization "";
        proxy_cookie_path ~^/$ /phpmyadmin/;
    }
NGINX
}
render_php() {
    cat <<'PHP'
<?php
$cfg['Servers'][$i]['auth_type'] = 'cookie';
$cfg['Servers'][$i]['AllowRoot'] = false;
$cfg['Servers'][$i]['AllowNoPassword'] = false;
$cfg['AllowArbitraryServer'] = false;
$cfg['Servers'][$i]['AllowDeny']['order'] = 'explicit';
$cfg['Servers'][$i]['AllowDeny']['rules'] = ['allow sgr_viewer from all'];
PHP
}
if [[ $# == 1 && $1 == --help ]]; then help_text; exit 0; fi
mode=apply
if [[ ${1:-} == --plan ]]; then mode=plan; shift
elif [[ ${1:-} == --render-config ]]; then mode=render; shift; fi
[[ $# == 1 && $1 != --help ]] || arg_error 'expected PUBLIC_IPV4 (see --help)'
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
if [[ $mode == plan ]]; then printf 'Plan: https://%s/phpmyadmin/ (no changes).\n' "$ip"; exit 0; fi
if [[ $mode == render ]]; then render_nginx; render_php; exit 0; fi
[[ $(id -u) == 0 ]] || fail 'requiere root'
for cmd in docker nginx systemctl openssl curl awk grep getent; do command -v "$cmd" >/dev/null || fail "falta $cmd"; done
conf=/etc/nginx/conf.d/sgr.conf
backup=/etc/sgr/phpmyadmin-nginx.previous
candidate=/etc/sgr/phpmyadmin-nginx.candidate
wrapper=/etc/sgr/phpmyadmin-nginx-test.conf
locations=/etc/sgr/phpmyadmin-locations.conf
policy=/etc/sgr/phpmyadmin-public.php
panel=/etc/sgr/phpmyadmin-panel.env
auth=/etc/nginx/sgr-phpmyadmin.htpasswd
state=/etc/sgr/phpmyadmin-public.state
old=sgr-phpmyadmin-public-backup
[[ -d /etc/sgr && -f /etc/sgr/app.env && -f /etc/sgr/phpmyadmin-reader.env && -f $conf ]] || fail 'recursos existentes ausentes'
grep -Fxq "DJANGO_ALLOWED_HOSTS=$ip" /etc/sgr/app.env || fail 'IP no coincide con bootstrap'
getent group nginx >/dev/null || fail 'grupo nginx ausente'
for path in "$backup" "$candidate" "$wrapper" "$locations" "$policy" "$panel" "$auth" "$state"; do
    [[ ! -e $path && ! -L $path ]] || fail "recurso existente: $path"
done
[[ -z $(docker ps -aq --filter "name=^/$old$") ]] || fail 'contenedor de respaldo existente'
[[ $(docker inspect --format '{{.State.Running}}' sgr-phpmyadmin) == true ]] || fail 'phpMyAdmin no activo'
[[ $(docker inspect --format '{{.State.Running}}' sgr-db) == true ]] || fail 'base no activa'
[[ $(docker network inspect sgr-private --format '{{.Name}}') == sgr-private ]] || fail 'red privada ausente'
[[ $(docker inspect --format '{{if index .NetworkSettings.Networks "sgr-private"}}yes{{end}}' sgr-phpmyadmin) == yes ]] || fail 'phpMyAdmin fuera de red privada'
[[ $(docker port sgr-phpmyadmin) == '80/tcp -> 127.0.0.1:8080' ]] || fail 'puerto phpMyAdmin inesperado'
[[ -z $(docker port sgr-db) ]] || fail 'base publicada'
image=$(docker inspect --format '{{.Image}}' sgr-phpmyadmin)
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]] || fail 'imagen inesperada'
# Match the known HTTPS server and its existing application location exactly once.
[[ $(grep -c 'listen 443 ssl;' "$conf") == 1 && $(grep -c 'location / {' "$conf") == 2 ]] || fail 'configuración Nginx inesperada'
! grep -q 'location.*phpmyadmin' "$conf" || fail 'ruta phpMyAdmin existente'
mkdir "$state" || fail 'estado existente'
stopped=0 renamed=0 attempted=0 replaced=0
rollback() {
    local ok=1
    trap - ERR
    set +e
    if ((replaced)); then
        cp -p "$backup" "$conf" && nginx -t && systemctl reload nginx || ok=0
    fi
    if ((attempted)); then
        if [[ -n $(docker ps -aq --filter 'name=^/sgr-phpmyadmin$') ]]; then
            docker rm -f sgr-phpmyadmin >/dev/null || ok=0
        fi
    fi
    if ((renamed)); then docker rename "$old" sgr-phpmyadmin || ok=0; fi
    if ((stopped)); then docker start sgr-phpmyadmin >/dev/null || ok=0; fi
    if ((ok)); then
        printf 'error: operación falló; restauración solicitada, verificar servicios; artefactos conservados\n' >&2
    else
        printf 'error: operación falló; restauración incompleta, intervención manual requerida\n' >&2
    fi
    exit 1
}
trap rollback ERR
umask 077
cp -p "$conf" "$backup"
render_nginx > "$locations"
render_php > "$policy"
# /etc/sgr is private; the bind-mounted file must be readable by Apache in the container.
chmod 644 "$policy"
secret=$(openssl rand -hex 32)
printf 'PANEL_USER=sgr_panel\nPANEL_PASSWORD=%s\n' "$secret" > "$panel"
chmod 600 "$panel"
printf 'sgr_panel:' > "$auth"
printf '%s\n' "$secret" | openssl passwd -6 -stdin >> "$auth"
unset secret
chown root:nginx "$auth"
chmod 640 "$auth"
docker run --rm --network none -v "$policy:/tmp/sgr-policy.php:ro" "$image" php -l /tmp/sgr-policy.php >/dev/null
awk -v locations="$locations" '
    /listen 443 ssl;/ { https=1 }
    https && /location \/ \{/ && !inserted {
        while ((getline line < locations) > 0) print line
        close(locations); inserted=1
    }
    { print }
    END { if (!inserted) exit 1 }
' "$backup" > "$candidate"
printf 'events {}\nhttp { include %s; }\n' "$candidate" > "$wrapper"
nginx -t -c "$wrapper"
stopped=1
docker stop sgr-phpmyadmin >/dev/null
docker rename sgr-phpmyadmin "$old"
renamed=1
attempted=1
docker run -d --name sgr-phpmyadmin --restart unless-stopped --network sgr-private \
    -p 127.0.0.1:8080:80 -e PMA_HOST=sgr-db -e PMA_PORT=3306 \
    -e "PMA_ABSOLUTE_URI=https://$ip/phpmyadmin/" \
    -v "$policy:/etc/phpmyadmin/config.user.inc.php:ro" "$image" >/dev/null
attempts=0
until curl --fail --silent --output /dev/null --max-time 5 --noproxy '*' http://127.0.0.1:8080/; do
    attempts=$((attempts + 1))
    ((attempts < 12)) || false
    sleep 1
done
replaced=1
cp -p "$candidate" "$conf"
nginx -t
systemctl reload nginx
trap - ERR
printf 'https://%s/phpmyadmin/\nCredencial privada: %s\n' "$ip" "$panel"
