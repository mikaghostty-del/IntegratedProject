# Grupos y permisos por perfil

## Alcance

Integración aditiva de grupos fijos de Django con los cuatro perfiles aprobados. No amplía las operaciones de ningún rol ni reemplaza las restricciones por delegación, propietario o estado. El Administrador asigna el rol desde Usuarios; el grupo se sincroniza al guardar el perfil. No se admite asignar grupos o permisos directos desde campos forjados.

- Los permisos del grupo canónico son una barrera HTTP adicional sobre las interfaces del producto.
- Los servicios Python conservan sus controles de dominio anteriores; no se afirma que el middleware se ejecute fuera de HTTP.
- Las banderas técnicas, los permisos directos y otros grupos no conceden capacidades adicionales del producto.
- No se modificó la administración técnica preexistente de Django.
- La migración `cuentas.0004_grupos_perfil` prepara permisos y membresías sin cambiar los datos de identidad ni eliminar grupos ajenos. No se aplicó a la base activa.

## Evidencia funcional

1. Escritor: 13 pruebas focalizadas y 88 de regresión aprobadas; comparación de 128 casos HTTP contra `d336c8128179859a8a3d43b52acb253eba3b1626`, sin diferencias tras normalizar CSRF, el panel nuevo intencional y espacios entre etiquetas.
2. Verificación independiente: 104 pruebas/probes aprobadas; 118 comparaciones de estados HTTP con la base coincidentes. Conservación de 404 fuera de ámbito y 405 para métodos incorrectos, rechazo de privilegios ajenos y reversión atómica ante fallo posterior a la modificación de grupos.
3. El padre incorporó dos probes como regresiones durables. 15 pruebas de grupos/migración aprobadas; junto con el fixture comunitario corregido, 16 pruebas aprobadas.
4. Navegador real sobre SQLite en memoria y servidor aislado `127.0.0.1:8891`: login Administrador; consulta de un Coordinador con permiso revocado, correctamente ausente en el panel efectivo y presente solo en la referencia prevista; cambio de rol a Administrador y vuelta a Coordinador mediante formulario; grupo y capacidades sincronizados; login Coordinador y acceso denegado a Delegados sin su permiso. Ningún dato de la base activa se utilizó o modificó.
5. Móvil: ancho de documento y viewport de 390 px, sin desbordamiento horizontal. Captura inspeccionada: [grupo efectivo](grupos-perfil-movil.png). Espacio de navegador finalizado y servidor aislado detenido.

## Suite y entorno

- Primera suite del padre: 886 pruebas, salida 1. Un fixture comunitario cambiaba el rol mediante `QuerySet.update`, omitiendo la nueva sincronización. Se reprodujo su fallo; se cambió únicamente la preparación para usar `Usuario.save(update_fields=['rol'])`, conservando las aserciones originales y el actor de sesión obsoleto.
- Los otros 17 fallos de subcasos eran el aviso de Git Bash por `/tmp` inexistente, añadido a stderr exacto de cuatro pruebas del bootstrap. No se filtró el aviso ni se debilitaron las pruebas. El usuario autorizó crear exclusivamente la carpeta temporal a la que apuntaba `/tmp`; el aviso desapareció.
- Repetición de la suite completa tras ambas correcciones: **888 pruebas aprobadas en 253,759 s, salida 0**; `manage.py check` limpio y `makemigrations --check --dry-run` sin cambios.
- La evaluación nativa inicial no pudo clasificar el candidato por archivos nuevos sin declarar. Tras normalizar y guardar el corte local `fadff92`, ASSESS sobre `d336c81..fadff92` devolvió riesgo nativo medio y `reviewDue=false` (`under_budget`). La elevación por seguridad mantuvo la verificación independiente, ya aprobada. No correspondió iniciar revisión nativa; no se afirma aprobación ni consumo de autoridad nativa.

Ver [uso y límites](../../grupos-permisos.md) y [seguimiento ODD](../../../odd/tasks/eva3-delivery.md).
