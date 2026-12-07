# Segunda unidad: Ítems y Metas con ítems inactivos

> Evidencia histórica del worktree de origen. La [verificación de integración](../integracion-base-actualizada.md)
> distingue lo comprobado sobre la base actualizada.

**Unidad verificada: pruebas focalizadas, navegador y suite completa con UTF-8 aprobados (720 pruebas).**
No se cambió el esquema, las migraciones, los permisos ni la fórmula de cumplimiento.
Las comprobaciones usaron bases efímeras, nunca la base compartida o EC2.

## Corrección

La pantalla de Metas entregaba al formulario solo las metas de ítems activos. Aunque el formulario
ya contemplaba ponderadores fijos de ítems inactivos, no recibía esas metas y calculaba una suma incompleta.

La vista ahora obtiene todos los ítems de la delegación/cargo, entrega todas sus metas del período
y mantiene editables solo los activos. No se modificaron los servicios compartidos ni el cálculo.

| Caso | Resultado esperado y observado |
| --- | --- |
| Ítem activo 80 % + ítem inactivo 20 % | Permite guardar un nuevo objetivo del activo; conserva la meta inactiva. |
| 90 % activo + 20 % inactivo | Rechaza el total 110 %, sin guardar cambios. |
| 70 % activo + 20 % inactivo | Rechaza el total 90 %, sin guardar cambios. |
| 100 % activo + 20 % inactivo | Rechaza el total 120 %, sin guardar cambios. |

Desactivar no borra la meta ni redistribuye automáticamente su peso. El ítem inactivo aparece
como información histórica y sin controles editables. Ver [regla de negocio](../../metas-items-inactivos.md).

## Pruebas automatizadas

- RED: dos métodos nuevos, cinco fallos esperados antes del cambio; el guardado válido devolvía
  400 para Delegado y Administrador y los errores informaban sumas incompletas.
- GREEN: los dos métodos nuevos aprobaron tras la corrección.
- Regresión focalizada: **27 pruebas de Ítems y Metas aprobadas**, repetidas por el coordinador
  en **0,995 s**; `manage.py check` sin problemas, salida 0.
- Se comprueban redirección y mensaje de éxito, persistencia del objetivo activo, meta inactiva
  sin cambios ni entradas editables, rechazo 400 con el mensaje exacto y conservación de
  ítems, metas, actividades, evidencias y cupos en los casos cubiertos.
- Las pruebas existentes cubren CRUD de Ítems, filtros, permisos, alcance por delegación,
  guardado de metas activas y lectura de períodos cerrados.

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:DJANGO_DB_NAME = ':memory:'
$env:DJANGO_DEBUG = '1'
$env:DJANGO_MAIL_MODE = 'console'
python manage.py check
python manage.py test indicadores.tests.test_items_metas --verbosity 1
```

La suite completa terminó con el mismo entorno y
`python manage.py check && python manage.py test --verbosity 1`:
**720 pruebas aprobadas en 258,097 s, salida 0**, y comprobación del sistema sin problemas.
Incluye los cambios de ambas unidades y los métodos que antes fallaban por codificación Windows.
Este resultado acredita la ejecución local en SQLite efímero, no el despliegue ni MySQL.

## Navegador real y capturas

Servidor temporal de un solo hilo y sin recarga, SQLite en memoria y usuarios/datos ficticios.
Se utilizó una cuenta de Delegado. Las altas, ediciones y cambios de estado ocurrieron únicamente
en esa base temporal. El servidor y el espacio del navegador se cerraron al terminar.

1. Crear **Atención territorial**, asociada al cargo de prueba.
2. Buscarla por nombre combinando cargo y estado activo.
3. Renombrarla a **Atención territorial revisada**.
4. Desactivarla con confirmación y encontrarla filtrando inactivos.
5. Reactivarla con confirmación y comprobar que la fila vuelve a mostrar Activo.
6. En Metas, guardar objetivo 25 con peso activo 80 % y meta inactiva fija 20 %.
7. Enviar peso activo 100 % y observar el rechazo por suma 120 %.
8. Volver a consultar: siguen guardados peso 80 %, objetivo 25 y la meta inactiva 20 %/5.

- [Ítem desactivado y búsqueda por estado](items-inactivos.png).
- [Guardado válido de metas con ítem inactivo](metas-inactivas-guardado.png).
- [Rechazo de suma 120 %](metas-inactivas-rechazo.png).

Las tres capturas se inspeccionaron. Son evidencia de escritorio y datos ficticios, no de AWS.
En el rechazo, una espera inicial del navegador agotó 10 s porque el selector exacto omitía
el prefijo **No se guardó:**. La inspección mostró el error correcto; se ajustó la comprobación
sin reenviar el POST y se verificó la persistencia mediante una consulta posterior.

## Límites

- No se implementaron CRUD individual de Metas, retiros de períodos ni los módulos futuros.
- La evaluación nativa no pudo determinar el candidato por archivos sin seguimiento; no
  produjo aprobación ni se inició una transacción de revisión.
- No se probó este cambio en MySQL/EC2, SMTP ni móvil. No hubo despliegue ni publicación.

Ver [alcance de Evaluación 3](../seleccion-funcional.md).
