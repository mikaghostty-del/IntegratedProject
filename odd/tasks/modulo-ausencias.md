# Ajuste de metas por ausencias
Rama: `feature/modulo-ausencias`. Referencia: PI-15 (#15).

## Specs
- S1. «ahora revisemos feature/modulo-ausencias y completemos lo que falta».
- S2. «las ausencias informadas por el delegado deben
  ajustar las metas del semáforo.»
- S3. «Por días hábiles (recomendado)»: redondear hacia arriba la meta original × días disponibles / días hábiles del trimestre. Lunes a viernes, sin descontar festivos sin calendario oficial. Solo la intersección con el trimestre.
- S4. «Mantengamos el sistema sismple evitemos la sobreingenieria»

## Tasks
- T1 | S1 | Compatibilizar el registro de ausencias con `main` y preservar migraciones | fusión local cerrada en `9acf6c7`; regresión preexistente de Organización separada
- T2 | S4 | Implementar autorización explícita con alcance de delegación | descartado: se reutiliza el registro del delegado sin aprobación adicional
- T3 | S2–S3 | Aplicar prorrateo individual al semáforo y verificar los criterios de PI-15 | `3521658`, verificado en SQLite
- T5 | S2, S4 | Habilitar Registro de ausencias en la vista individual manteniendo persona y trimestre | verificado; corte local de navegación, filtros y pruebas
- T4 | S1 | Corregir y verificar la validación de ausencias existente | completado en `df0874c`

## Log
- L1. «ahora revisemos feature/modulo-ausencias y completemos lo que falta».
- L2. Selecciones: «Ajuste automático según el issue #15», «Por días hábiles (recomendado)», «Aprobación explícita (recomendado)».
- L3. Simulación con `main` 50eab07 y rama ed5c38f: conflictos en cuatro archivos; `main` local no se modificó.
- L4. El explorador y el escritor no iniciaron por cuota; no se aplicó ninguna resolución.
- L5. Línea base en SQLite aislada (`python manage.py test cuentas.tests.test_ausencias --noinput`): salida 1; las 10 pruebas fallaron en `setUp` porque el validador rechaza la contraseña ficticia de los datos de prueba por ser demasiado común. No se llegó a comprobar el comportamiento de ausencias.
- L6. Se ajustaron únicamente los datos de prueba: contraseña ficticia compatible con la validación y método correcto de creación del superusuario. `git diff --check` sin errores. La ejecución posterior mostró cuatro pruebas aprobadas antes de agotar 25 segundos; la suite no quedó validada.
- L7. «sigue». Ejecución completa: 8 de 10 pruebas pasaron. La validación de la selección ya rechazaba funcionarios fuera del catálogo; la prueba esperaba otro mensaje. El motivo «Otro» mostraba dos errores por validarse tanto en el formulario como en el modelo.
- L8. Se conservó el filtro del catálogo y la validación del modelo, y se eliminó el mensaje duplicado. Job-14 se detuvo en `git diff --check` por una línea vacía nueva al final del formulario; se corrigió y se inició la validación aislada en job-15.
- L9. Job-15 terminó con salida 0: diez pruebas de ausencias aprobadas en SQLite aislada, `git diff --check` sin errores.
- L10. Corte local de validación: `ed5c38f..df0874c`; no incluye autorización ni prorrateo. La rama acumulada desde `origin/main` supera el tamaño orientativo de revisión; decidir la forma de entrega antes de publicar.
- L11. «resolvamos los 4 conflictos». Merge preparado solo en la rama de ausencias. Se conservaron catálogo, paginación y menús de `main`, y se añadieron los enlaces de Ausencias y las restricciones de edición de la rama. Sin entradas sin resolver en el índice. `cuentas.0008` une las dos hojas sin renombrarlas ni añadir operaciones.
- L12. Revisión independiente estructural sin hallazgos en los cuatro archivos; su ayudante de aislamiento no admite worktrees y no ejecutó las pruebas. Job-16 se detuvo por espacios heredados de ambos historiales en el chequeo global; el chequeo de los cuatro archivos resueltos pasó. Job-17 pasó el chequeo acotado, el chequeo de cambios de modelo y la instalación en SQLite vacía. El ensayo de múltiples conexiones falló en `organizacion.0008`; se cambió a un proceso aislado y conexión `default` por historial.
- L13. Job-18 confirmó ambas rutas hacia `cuentas.0008` en SQLite aislada. La suite combinada ejecutó 307 pruebas con 24 errores en el importador y la migración de Organización, por `NOT NULL` en `contrasena_temporal`. Job-19 reprodujo los mismos 24 errores en `main` 50eab07 sin la fusión (salida 1). La fusión quedó preparada, sin commit y sin cambios en `main`.
- L14. «sigue 1.» Se cerró la fusión local en `9acf6c7` (padres `df0874c` y `50eab07`). El árbol confirmado coincide con el índice preparado; los cambios del diálogo de eliminación y sus pruebas quedaron fuera del commit. `main` sigue en `50eab07`. El corte corresponde únicamente a la integración de ambos historiales, sin autorización ni prorrateo; no se publicó.
- L15. El usuario aclaró: «solo sale esto en el requerimiento:las ausencias informadas por el delegado deben
  ajustar las metas del semáforo.
  Mantengamos el sistema sismple evitemos la sobreingenieria». Sustituye la decisión anterior de aprobación explícita. Usar los registros del delegado directamente, sin estados adicionales ni migración de autorización. Mantener la fórmula S3 y la meta base.
- L16. «sigue con la implementacion». T3 comparte cálculo entre perfil y agregados, limita el rango al trimestre y conserva la base. Job-28: dos pruebas nuevas fallaron en el árbol anterior por ausencia de ajuste; 49 pruebas aprobadas con el cambio. Verificación independiente reprodujo ajuste solo en la persona afectada y preservación de la plantilla y las metas almacenadas.
- L17. Corte del prorrateo: `9acf6c7..3521658`. T5 añade el enlace y filtros sin cambiar permisos, con revisión estructural independiente sin bloqueantes. Job-29 observó tres fallos esperados en la línea base y 22 pruebas aprobadas con el candidato (SQLite aislada). Los cambios previos del diálogo y su prueba quedan fuera de este corte.
