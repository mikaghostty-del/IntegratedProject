# Metas de ítems inactivos

Desactivar un ítem no borra su meta ni su ponderador histórico. En un período abierto, la meta del ítem inactivo se muestra sin campos editables.

Los ponderadores editables de ítems activos más los ponderadores fijos de ítems inactivos deben sumar exactamente 100 %. Por ejemplo, 80 % activo + 20 % inactivo es válido; 100 % activo + 20 % inactivo no lo es.

Esta corrección no requiere cambios de esquema, importaciones ni reinicios destructivos.

Para ejecutar las pruebas de Ítems y Metas en PowerShell, con UTF-8 para el proceso:

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'; $env:PYTHONDONTWRITEBYTECODE='1'; $env:DJANGO_DB_NAME=':memory:'; $env:DJANGO_DEBUG='1'; $env:DJANGO_MAIL_MODE='console'
python manage.py test indicadores.tests.test_items_metas --verbosity 1
```
