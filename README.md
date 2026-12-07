# Sistema de Gestión de Resultados (SGR)

SGR es una aplicación Django para registrar actividades municipales, revisar sus evidencias y seguir el cumplimiento por delegación. Esta demo es local y usa datos ficticios; no es un entorno de producción.

**Presentación de Proyecto Integrado:** [demo en AWS (comprobar acceso antes de presentar)](https://184.192.160.87/login/) · [guion, checklist y evidencia de correo](docs/evaluacion-3/demo-proyecto-integrado.md). Si AWS no está disponible, usa la demo local. El informe final de la asignatura se entrega por separado.

## Demo local en un clon limpio (PowerShell)

Requiere Python 3.12 o superior compatible con `requirements.txt`. Ejecuta desde la raíz del clon, en una terminal nueva, y detente si algún comando falla. El ejemplo usa una base SQLite exclusiva de la demo y nunca modifica la base compartida.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DB_NAME = Join-Path (Get-Location).Path 'db_proyecto_integrado_demo.sqlite3'
if (Test-Path -LiteralPath $env:DJANGO_DB_NAME) { throw 'Seleccione una base nueva.' }
$env:DJANGO_SECRET_KEY = (.\.venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
$env:DJANGO_DEBUG = '1'
$env:DJANGO_ALLOWED_HOSTS = 'localhost,127.0.0.1'
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py crear_usuarios_demo --por-cargo 1
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

Abre <http://127.0.0.1:8000/login/>. El comando de carga muestra cuentas ficticias por rol y genera una contraseña para la base de demo. Úsala solo localmente y no la agregues al repositorio.

## Volver a iniciar

Por defecto se usa una sola `db_agenda.sqlite3` poblada en la raíz del clon principal, también desde sus worktrees. Las credenciales locales se guardan únicamente en `CREDENCIALES_LOCALES.md` ignorado en esa misma raíz; no están en la documentación versionada. Ver [base local](docs/base-local.md).

Para usar esa base, quitar cualquier override anterior y conservar la clave de sesión configurada. No ejecutar otra vez el bloque de creación.

```powershell
Remove-Item Env:DJANGO_DB_NAME -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

No ejecutar preparación de datos ni migraciones sobre una base compartida sin coordinarlo. Git no distribuye SQLite ni cuentas.

## Verificar cambios

En otra terminal, separada del servidor:

```powershell
$env:DJANGO_DB_NAME = ':memory:'
$env:DJANGO_DEBUG = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test --verbosity 1
```

Las pruebas usan una base efímera. No usar `--keepdb` para este recorrido.
En Windows, iniciar el intérprete con `PYTHONUTF8=1` evita que las pruebas decodifiquen
mensajes de subprocesos UTF-8 como texto de la página de códigos local. `PYTHONIOENCODING`
por sí sola no configura esa decodificación.

## Configuración importante

- No se cargan archivos `.env` automáticamente; usar variables del proceso.
- `DJANGO_DB_NAME` prevalece sobre la base única `db_agenda.sqlite3` del clon principal. Sin Git se usa la raíz del proyecto. No usar la antigua `db.sqlite3`.
- Sin `DJANGO_SECRET_KEY`, desarrollo genera una clave temporal: reiniciar invalida sesiones.
- El correo sale por consola por defecto. SMTP requiere configuración privada; ver la guía.
- No subir bases, contraseñas, fotos privadas, claves ni `.venv/` a Git.

## Documentación del equipo

- [Guía del equipo](docs/guia-equipo.md) · [copia Word](docs/guia-equipo.docx).
- [Requisitos de octubre](docs/requerimientos-octubre-2026.md) · [Beneficios para infancias](docs/beneficios-festividades.md).
- [Arquitectura 4+1](docs/evaluacion-2/arquitectura.md) · [plan de pruebas](docs/evaluacion-2/plan-pruebas.md).
