"""
Configuración de desarrollo para el esqueleto SGR con Django 6.1.

Referencia: https://docs.djangoproject.com/en/6.1/ref/settings/
Esta base no está preparada para desplegarse en producción.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key

from config.local_database import default_database_path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent


# Solo el valor "1" activa el modo de desarrollo; no cargar archivos .env.
DEBUG = os.environ.get('DJANGO_DEBUG', '1') == '1'
BENEFICIOS_FLUJO_DELEGACION = os.environ.get('BENEFICIOS_FLUJO_DELEGACION', '0') == '1'
SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY', '').strip()
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            'Defina DJANGO_SECRET_KEY cuando DJANGO_DEBUG no sea 1.'
        )
    # Clave efímera por proceso: no utilizar para sesiones persistentes.
    SECRET_KEY = get_random_secret_key()

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        'DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1'
    ).split(',')
    if host.strip()
]


# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'cuentas',
    'actividades',
    'agenda',
    'indicadores',
    'organizacion',
    'beneficios',
    'api_movil',
]

# API de la app móvil del Funcionario (api_movil). Orígenes separados por comas;
# sin la variable se usan los de la app Android y del desarrollo con Vite.
if os.environ.get('DJANGO_MOVIL_ORIGENES', '').strip():
    MOVIL_ORIGENES_PERMITIDOS = [
        origen.strip() for origen in os.environ['DJANGO_MOVIL_ORIGENES'].split(',') if origen.strip()
    ]
MOVIL_TOKEN_HORAS = int(os.environ.get('DJANGO_MOVIL_TOKEN_HORAS', '12'))

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'cuentas.middleware.ContrasenaTemporalMiddleware',
    'cuentas.middleware.CapacidadPerfilMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

AUTH_USER_MODEL = 'cuentas.Usuario'


# Una base local compartida entre worktrees; no abrir la base del esqueleto.
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

try:
    nombre_base = (
        os.environ['DJANGO_DB_NAME'].strip()
        if 'DJANGO_DB_NAME' in os.environ
        else str(default_database_path(BASE_DIR))
    )
except ValueError as exc:
    raise ImproperlyConfigured(str(exc)) from exc
if not nombre_base:
    raise ImproperlyConfigured('DJANGO_DB_NAME no puede estar vacío.')
if nombre_base != ':memory:':
    nombre_base = Path(nombre_base)
    if not nombre_base.is_absolute():
        nombre_base = BASE_DIR / nombre_base
    if nombre_base.resolve() == (BASE_DIR / 'db.sqlite3').resolve():
        raise ImproperlyConfigured(
            'La base db.sqlite3 anterior está protegida; use una base nueva.'
        )

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': nombre_base,
        'TEST': {'NAME': ':memory:'},
    }
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'es-cl'

TIME_ZONE = 'America/Santiago'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = 'static/'

MEDIA_ROOT = BASE_DIR / 'media'


# Retención de los datos identificatorios de Beneficios (RN-16, REQ-17).
# Meses que se conservan el folio RSH, el teléfono y el correo después del cierre
# de inscripción de la festividad. El valor lo consume `beneficios.retencion`.
try:
    BENEFICIOS_RETENCION_MESES = int(os.environ.get('BENEFICIOS_RETENCION_MESES', '12'))
except ValueError as exc:
    raise ImproperlyConfigured(
        'BENEFICIOS_RETENCION_MESES debe ser un número entero de meses.'
    ) from exc


# Consola por defecto; activar SMTP explícitamente con credenciales externas.
# MAILERS utiliza OPTIONS en Django 6.1, no los ajustes EMAIL_HOST antiguos.
modo_correo = os.environ.get('DJANGO_MAIL_MODE', 'console')
if modo_correo not in {'console', 'smtp'}:
    raise ImproperlyConfigured('DJANGO_MAIL_MODE debe ser console o smtp.')
MAILERS = {'default': {'BACKEND': 'django.core.mail.backends.console.EmailBackend'}}
DEFAULT_FROM_EMAIL = os.environ.get('DJANGO_FROM_EMAIL', 'SGR <no-reply@localhost>')
if modo_correo == 'smtp':
    usuario_smtp = os.environ.get('DJANGO_SMTP_USER', '').strip()
    clave_smtp = os.environ.get('DJANGO_SMTP_PASSWORD', '')
    if not usuario_smtp or not clave_smtp:
        raise ImproperlyConfigured('Defina DJANGO_SMTP_USER y DJANGO_SMTP_PASSWORD para SMTP.')
    DEFAULT_FROM_EMAIL = os.environ.get('DJANGO_FROM_EMAIL', usuario_smtp)
    MAILERS = {'default': {
        'BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
        'OPTIONS': {
            'host': os.environ.get('DJANGO_SMTP_HOST', 'smtp.gmail.com'),
            'port': int(os.environ.get('DJANGO_SMTP_PORT', '587')),
            'username': usuario_smtp,
            'password': clave_smtp,
            'use_tls': True,
            'timeout': 10,
        },
    }}

PASSWORD_RESET_TIMEOUT = 3600

# Quien llega sin sesión a una pantalla protegida va al acceso real (antes iba a /accounts/login/, que no existe).
LOGIN_URL = 'cuentas:login'
