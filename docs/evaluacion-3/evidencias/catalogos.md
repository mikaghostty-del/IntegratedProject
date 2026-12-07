# Primera unidad: búsqueda de Delegaciones y Cargos

> Evidencia histórica del worktree de origen. La [verificación de integración](../integracion-base-actualizada.md)
> distingue lo comprobado sobre la base actualizada.

**Unidad verificada localmente. Tras diagnosticar cuatro fallos iniciales de codificación, la ejecución global posterior con UTF-8 aprobó las 720 pruebas del proyecto.**
No se desplegó en EC2 ni se modificó la base compartida. Estas capturas muestran datos ficticios,
no información municipal ni evidencia de funcionamiento en AWS.

## Funcionalidad

| Pantalla | Comportamiento |
| --- | --- |
| Delegaciones | Buscar por nombre, filtrar activas/inactivas o todas y combinar ambos criterios. |
| Cargos | Buscar por nombre o descripción, filtrar activos/inactivos o todos y combinar ambos criterios. |
| Ambas | Conservar criterios tras filtrar, limpiar filtros y distinguir falta de coincidencias de catálogo vacío. |
| Total de funcionarios | Contar asignados con rol Funcionario, activos e inactivos; excluir otros roles. |

Se conservan rutas, permisos y acciones de crear, editar, desactivar y reactivar. No se agregó
eliminación física, ni se cambiaron modelos, migraciones o dependencias.

## Pruebas automatizadas

Entorno de proceso: `DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1`, `DJANGO_MAIL_MODE=console`,
`PYTHONIOENCODING=utf-8` y `PYTHONDONTWRITEBYTECODE=1`.

1. RED: las seis pruebas nuevas fallaron antes del cambio; reprodujeron, entre otros casos,
   la celda vacía del contador en vez del total esperado de dos funcionarios.
2. GREEN: las seis pruebas nuevas aprobaron después del cambio.
3. Conjunto focalizado: **17 pruebas aprobadas**, repetidas por el coordinador en **1,208 s**;
   `manage.py check` sin problemas, salida final 0.

```sh
python manage.py check
python manage.py test organizacion.tests.test_busqueda_catalogos organizacion.tests.test_integracion organizacion.tests.test_gestion_coordinador organizacion.tests.test_navegacion --verbosity 1
```

Las pruebas cubren búsquedas, estados, combinaciones, listado original, controles, conteo,
mensajes y ausencia de cambios en catálogos/usuarios al consultar; las pruebas existentes
cubren permisos y bajas lógicas. La base utilizada es efímera, no la compartida.

**Suite completa:** `python manage.py check && python manage.py test --verbosity 1` ejecutó
**718 pruebas en 266,673 s**, con salida **1** y **4 fallos**. Todos fueron comparaciones de
mensajes con tildes en dos métodos existentes: uno de `cuentas.tests.test_config_ec2` y tres
subcasos de `config.test_local_database`. El texto UTF-8 aparecía decodificado con la página
de códigos de Windows (por ejemplo, `inválido` como `invÃ¡lido`).

**Corrección del entorno de ejecución:** se habilitó `PYTHONUTF8=1` además de
`PYTHONIOENCODING=utf-8`, sin modificar las pruebas ni la configuración de la aplicación.
La repetición limitada a los dos métodos afectados y las seis pruebas nuevas aprobó:
**8 pruebas en 2,452 s, salida 0**.

```sh
PYTHONUTF8=1 PYTHONIOENCODING=utf-8 DJANGO_DB_NAME=:memory: DJANGO_DEBUG=1 DJANGO_MAIL_MODE=console python manage.py test cuentas.tests.test_config_ec2.ConfiguracionEC2Tests.test_conserva_password_mysql_sin_normalizar config.test_local_database.LocalDatabaseTests.test_empty_and_legacy_rejected organizacion.tests.test_busqueda_catalogos --verbosity 1
```

Al cerrar inicialmente esta unidad no se había repetido la suite completa. Posteriormente,
tras la corrección de Metas y sus dos regresiones nuevas, la ejecución con `PYTHONUTF8=1`
terminó con **720 pruebas aprobadas en 258,097 s, salida 0** y `manage.py check` sin problemas.
Incluye las pruebas de Organización y los métodos afectados por la codificación. Se conserva
arriba el resultado inicial fallido como evidencia histórica; no se lo presenta como aprobado.
Ver [resultado de la segunda unidad](items-metas.md). El README documenta el modo UTF-8.

## Navegador real

Servidor local temporal sin hilos ni recarga, con SQLite en memoria y datos creados solo para
esta comprobación. Se cerraron el espacio del navegador y el servidor al terminar.

| Comprobación | Resultado observado |
| --- | --- |
| Delegaciones: `  nOrTe  ` y estado activo | Una fila Norte; entrada normalizada, estado conservado y total 2 (un funcionario activo y otro inactivo; un Delegado excluido). |
| Delegaciones: Limpiar | Vuelven Norte activa y Sur inactiva. |
| Delegaciones: Sur con estado activo | Mensaje de ninguna coincidencia. |
| Cargos: `  sOpOrTe  ` y estado inactivo | Una fila Tecnico, descripción Soporte, con criterios conservados. |
| Cargos: Limpiar | Vuelven Analista activo y Tecnico inactivo. |
| Cargos: `analISTA` y estado activo | Una fila Analista. |

No se realizaron altas, ediciones ni cambios de estado en el navegador. Las capturas se
inspeccionaron visualmente; corresponden a la vista de escritorio, no a una auditoría móvil.

- [Delegaciones: filtro y contador](delegaciones-filtros.png).
- [Cargos: búsqueda por descripción y estado](cargos-filtros.png).

## Límites

- La evaluación nativa automatizada no pudo determinar el candidato por archivos sin seguimiento;
  no produjo aprobación ni se inició una transacción de revisión. No sustituye las pruebas funcionales.
- EC2, SMTP real y MySQL/phpMyAdmin no se comprobaron en esta unidad. El uso de phpMyAdmin
  para consultar tablas fue informado por el usuario, no observado directamente.
- No se acredita aquí la terminación de los ocho mantenedores o las cuatro transacciones.

Ver [selección funcional](../seleccion-funcional.md) y [guía de gestión](../../gestion-por-rol.md).
