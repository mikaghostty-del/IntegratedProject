"""Contrato público del módulo opt-in; no requiere controlador ni servidor MySQL."""
import json
import os
import subprocess
import sys

from django.test import SimpleTestCase


class ConfiguracionEC2Tests(SimpleTestCase):
    entorno = {
        'DJANGO_DEBUG': '0',
        'DJANGO_SECRET_KEY': 'solo-prueba-' * 6,
        'DJANGO_ALLOWED_HOSTS': 'sgr.example.org',
        'DJANGO_CSRF_TRUSTED_ORIGINS': 'https://sgr.example.org',
        'MYSQL_DATABASE': 'sgr', 'MYSQL_USER': 'sgr',
        'MYSQL_PASSWORD': 'solo-prueba', 'MYSQL_HOST': 'mysql',
        'MYSQL_PORT': '3306',
    }
    programa = '''
import importlib, json
from django.core.exceptions import ImproperlyConfigured
try:
    s = importlib.import_module('config.settings_ec2')
except ImproperlyConfigured as error:
    print(str(error), file=__import__('sys').stderr)
    raise SystemExit(2)
print(json.dumps({k: getattr(s, k) for k in (
    'DEBUG', 'SECRET_KEY', 'ALLOWED_HOSTS', 'CSRF_TRUSTED_ORIGINS',
    'DATABASES', 'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',
    'SECURE_PROXY_SSL_HEADER', 'SECURE_SSL_REDIRECT')}, sort_keys=True))
'''

    def ejecutar(self, cambios):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('DJANGO_', 'MYSQL_'))}
        env.update(self.entorno)
        for key, value in cambios.items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return subprocess.run([sys.executable, '-c', self.programa], env=env,
                              capture_output=True, text=True, timeout=10)

    def test_configuracion_valida_y_seguridad(self):
        resultado = self.ejecutar({})
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        datos = json.loads(resultado.stdout)
        self.assertEqual(datos, {
            'DEBUG': False, 'SECRET_KEY': self.entorno['DJANGO_SECRET_KEY'],
            'ALLOWED_HOSTS': ['sgr.example.org'],
            'CSRF_TRUSTED_ORIGINS': ['https://sgr.example.org'],
            'DATABASES': {'default': {
                'ENGINE': 'django.db.backends.mysql', 'NAME': 'sgr', 'USER': 'sgr',
                'PASSWORD': 'solo-prueba', 'HOST': 'mysql', 'PORT': '3306',
                'OPTIONS': {'charset': 'utf8mb4', 'init_command': "SET sql_mode='STRICT_TRANS_TABLES'"},
            }},
            'SESSION_COOKIE_SECURE': True, 'CSRF_COOKIE_SECURE': True,
            'SECURE_PROXY_SSL_HEADER': ['HTTP_X_FORWARDED_PROTO', 'https'],
            'SECURE_SSL_REDIRECT': True,
        })

    def test_conserva_password_mysql_sin_normalizar(self):
        password = ' fixture password '
        resultado = self.ejecutar({'MYSQL_PASSWORD': password})
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        self.assertEqual(
            json.loads(resultado.stdout)['DATABASES']['default']['PASSWORD'],
            password,
        )
        resultado = self.ejecutar({'MYSQL_PASSWORD': ''})
        self.assertEqual(
            (resultado.returncode, resultado.stdout, resultado.stderr),
            (2, '', 'EC2: valor inválido o ausente para MYSQL_PASSWORD.\n'),
        )

    def test_rechaza_entorno_incompleto_o_inseguro(self):
        casos = [(key, None) for key in self.entorno]
        casos += [(key, ' ') for key in self.entorno]
        casos += [
            ('DJANGO_DEBUG', '1'), ('DJANGO_DEBUG', 'false'),
            ('DJANGO_SECRET_KEY', 'corta'),
            ('DJANGO_ALLOWED_HOSTS', '*'),
            ('DJANGO_ALLOWED_HOSTS', 'https://sgr.example.org'),
            ('DJANGO_ALLOWED_HOSTS', 'sgr.example.org/path'),
            ('DJANGO_CSRF_TRUSTED_ORIGINS', 'http://sgr.example.org'),
            ('DJANGO_CSRF_TRUSTED_ORIGINS', 'https://*.example.org'),
            ('DJANGO_CSRF_TRUSTED_ORIGINS', 'https://sgr.example.org/path'),
            ('DJANGO_CSRF_TRUSTED_ORIGINS', 'https://otro.example.org'),
            ('MYSQL_DATABASE', 'sgr/db'), ('MYSQL_USER', 'root'),
            ('MYSQL_HOST', 'http://mysql'), ('MYSQL_PORT', '0'),
            ('MYSQL_PORT', '65536'), ('MYSQL_PORT', 'abc'),
        ]
        # Un proceso por lote mantiene la prueba rápida también en Windows.
        programa = '''
import contextlib, io, json, os, sys
casos = json.loads(sys.argv[1])
entorno = dict(os.environ)
resultados = []
for key, value in casos:
    os.environ.clear()
    os.environ.update(entorno)
    if value is None:
        os.environ.pop(key, None)
    else:
        os.environ[key] = value
    salida, errores = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
        try:
            exec(sys.argv[2])
            codigo = 0
        except SystemExit as exc:
            codigo = exc.code
    resultados.append([codigo, salida.getvalue(), errores.getvalue()])
print(json.dumps(resultados))
'''
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(('DJANGO_', 'MYSQL_'))}
        env.update(self.entorno)
        resultado = subprocess.run(
            [sys.executable, '-c', programa, json.dumps(casos), self.programa],
            env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual((resultado.returncode, resultado.stderr), (0, ''))
        for (key, value), observado in zip(casos, json.loads(resultado.stdout), strict=True):
            with self.subTest(key=key, value=value):
                self.assertEqual(observado, [2, '', f'EC2: valor inválido o ausente para {key}.\n'])
