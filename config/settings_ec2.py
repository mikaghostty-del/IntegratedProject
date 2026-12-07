"""Despliegue opt-in: validar antes de importar la configuración local."""
import os
import re
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured


def requerido(nombre):
    valor = os.environ.get(nombre, '').strip()
    if not valor:
        invalido(nombre)
    return os.environ[nombre] if nombre == 'MYSQL_PASSWORD' else valor


def invalido(nombre):
    raise ImproperlyConfigured(f'EC2: valor inválido o ausente para {nombre}.')


def hostname(valor):
    return bool(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?', valor))


if requerido('DJANGO_DEBUG') != '0':
    invalido('DJANGO_DEBUG')
clave = requerido('DJANGO_SECRET_KEY')
if len(clave) < 50 or len(set(clave)) < 5 or clave.startswith('django-insecure-'):
    invalido('DJANGO_SECRET_KEY')
hosts = [host.strip() for host in requerido('DJANGO_ALLOWED_HOSTS').split(',')]
if not all(hostname(host) for host in hosts):
    invalido('DJANGO_ALLOWED_HOSTS')
origins = [origin.strip() for origin in requerido('DJANGO_CSRF_TRUSTED_ORIGINS').split(',')]
for origin in origins:
    try:
        url = urlsplit(origin)
        valido = (url.scheme == 'https' and url.hostname in hosts
                  and not url.username and not url.password and not url.path
                  and not url.query and not url.fragment and url.port in (None, 443))
    except ValueError:
        valido = False
    if not valido:
        invalido('DJANGO_CSRF_TRUSTED_ORIGINS')
mysql = {key: requerido('MYSQL_' + key) for key in
         ('DATABASE', 'USER', 'PASSWORD', 'HOST', 'PORT')}
for key in ('DATABASE', 'USER'):
    if not re.fullmatch(r'[A-Za-z0-9_]+', mysql[key]) or mysql[key].lower() == 'root':
        invalido('MYSQL_' + key)
if not hostname(mysql['HOST']):
    invalido('MYSQL_HOST')
if not mysql['PORT'].isascii() or not mysql['PORT'].isdigit() or not 1 <= int(mysql['PORT']) <= 65535:
    invalido('MYSQL_PORT')

from .settings import *  # noqa: E402,F403

DEBUG = False
SECRET_KEY = clave
ALLOWED_HOSTS = hosts
CSRF_TRUSTED_ORIGINS = origins
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.mysql',
    'NAME': mysql['DATABASE'], 'USER': mysql['USER'],
    'PASSWORD': mysql['PASSWORD'], 'HOST': mysql['HOST'], 'PORT': mysql['PORT'],
    'OPTIONS': {'charset': 'utf8mb4', 'init_command': "SET sql_mode='STRICT_TRANS_TABLES'"},
}}
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_ROOT = BASE_DIR / 'media'
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
# Solo Nginx local debe poder llegar a Gunicorn y sobrescribir esta cabecera.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
