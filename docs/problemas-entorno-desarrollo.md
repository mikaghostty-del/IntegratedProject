# Problemas del entorno de desarrollo (bitácora para arreglar)

Registro de los problemas reales que aparecieron trabajando el feature de organizaciones
comunitarias (noviembre 2026), con la causa y la consecuencia concreta. Sirve para dos cosas:
arreglar el entorno y no repetir el diseño que los provoca.

Cada entrada dice **qué pasó**, **por qué** y **qué hacer**.

## 1. Un CSV de datos de 2.710 líneas agota el presupuesto de review

**Qué pasó.** El primer review nativo del feature se detuvo con `lens_context_budget_exceeded`:
no se creó autoridad. El candidato tenía 16 archivos y 3.382 líneas, de las cuales 2.710 eran
`data/organizaciones-comunitarias.csv`.

**Por qué.** El presupuesto de contexto de los lentes se mide sobre el diff cambiado; un archivo
de datos pesa igual que código, sin aportar nada revisable.

**Qué hacer.** Los datos derivados de planillas no se versionan en Git: se regeneran con un script
versionado que imprime el `sha256` del archivo (ver `scripts/generar_csv_organizaciones.py`), y el
CSV queda en `.gitignore`. Regla general para el proyecto: **si un archivo se puede regenerar
desde una fuente externa, no entra al repositorio**; si hay que versionar datos, que sean pequeños
y estables.

## 2. El reviewer se queda sin texto y no emite veredicto

**Qué pasó.** Con el candidato ya reducido a 807 líneas, el relay del host devolvió
`reviewer-empty-output` para el lente `review-reliability`:

```
modelo: nan/deepseek-v4-flash
stopReason: length
input 23.641 · output 47.029 (todo razonamiento) · texto 0 caracteres
442 s · 0 reviewers preparados, 0 enviados
```

**Por qué.** Los modelos "flash" con razonamiento habilitado gastan el presupuesto de salida
pensando y cortan antes de escribir el artefacto JSON. Con 807 líneas y tres lentes el material
invita a razonar de más.

**Qué hacer.** Los modelos disponibles hoy son `deepseek-v4-flash` y `glm5.3-flash`; no hay margen
por "modelo más grande". Entonces: **revisar por slices** de uno o dos commits (200–300 líneas),
bajar el nivel de razonamiento de la sesión cuando haga falta, y si un reviewer muere por longitud
no reintentar el mismo tamaño: achicar el corte. Para la app, el aprendizaje es que **las
herramientas que consumen LLM necesitan presupuesto explícito y troceado**, no una sola pasada
sobre todo el cambio.

## 3. El proveedor `nan` no se puede refrescar desde el CLI

**Qué pasó.** El relay de reviewers falló con `Your authentication token has expired`. Al
investigar: `pi auth check --provider nan` responde `not_ready` con motivo `provider_not_found`,
aunque `~/.gentle-shell/agent/auth.json` sí tiene una entrada `nan` de tipo `api_key`.

**Por qué.** `nan` es un proveedor custom: el chequeo del CLI no lo conoce, así que no puede
refrescar nada. El único camino es reautenticar por la interfaz.

**Qué hacer.** Cuando pase: `/logout nan` y después `/login nan`, o `/model` para pasar a un
proveedor con credencial válida (el que está por OAuth, `openai-codex`, sí lo refresca
`pi auth check`). No perder tiempo probando banderas de `pi auth`: no aplican a proveedores custom.

## 4. Un fixture de tests exige un directorio que no está en Git

**Qué pasó.** La suite completa falló con 9 errores en un checkout limpio:
`FileNotFoundError ... 'SGR-main\\.venv\\tmpgcpoim4x'`.

**Por qué.** `agenda/tests/test_complementos.py` crea su directorio temporal con
`TemporaryDirectory(dir=<repo>/.venv)`, y `.venv/` está en `.gitignore`. En un clon nuevo no existe.

**Qué hacer.** El fixture debería crear el directorio si falta (`mkdir(parents=True, exist_ok=True)`)
o usar el directorio temporal del sistema. Mientras tanto: `mkdir -p .venv` después de clonar. Para
la app: **ningún test debe depender de rutas ignoradas por Git**.

## 5. La suite completa se lee mal si se canaliza con `tail`

**Qué pasó.** Una corrida reportó `exit=0` con 9 errores, porque el comando era
`python manage.py test | tail -6`: el código de salida que se veía era el de `tail` y el resumen
`Ran N tests / OK` quedaba fuera de las últimas líneas.

**Qué hacer.** Redirigir a un archivo y leer el resumen:

```
python manage.py test --verbosity 1 > .venv/suite.log 2>&1; echo "exit=$?"
grep -E "^(Ran|OK|FAILED)" .venv/suite.log
```

## 6. Mover el árbol durante un review en vuelo lo invalida

**Qué pasó.** Commiteé documentación de tracking mientras un review estaba abierto; el target
cambió (`sha256:765f0e…` → `sha256:18326b…`) y native abrió otra transacción.

**Por qué.** El review congela el árbol del candidato; cualquier commit posterior produce otro
target.

**Qué hacer.** Cerrar el review (o no abrirlo) antes de commitear documentación. Y no mezclar en un
mismo corte código pendiente de review con apuntes de bitácora.

## 7. Los bindings del review no se transcriben a mano

**Qué pasó.** Un reenvío de binding fue rechazado por JSON malformado: al recopiarlas, las
comillas escapadas de un token se rompieron. No se envió nada, pero costó un intento.

**Qué hacer.** Copiar el binding exacto desde un `STATUS` fresco y, cuando la herramienta lo
permita, pasarlo como objeto JSON en vez de cadena escapada. Nunca reconstruirlo de memoria.

## 8. La base compartida no se migra por iniciativa propia

**Qué pasó.** El feature agrega `organizacion/0007_socios_detalle_comunitaria` y una importación de
2.682 registros. Nada de eso se aplicó a la base compartida: solo se probó en bases aisladas
(`DJANGO_DB_NAME=:memory:` y `.venv/t5.sqlite3`).

**Por qué.** El README pide coordinación antes de migrar la base compartida entre worktrees.

**Qué hacer.** Verificación con base aislada siempre; la migración y la importación reales son un
paso de despliegue con respaldo previo. Para la app: **el importador debe ser idempotente y
reportar cada rechazo** (ya lo es: `data/rechazos-organizaciones.csv` con `fila,organizacion,columna,motivo`).

## 10. La transacción de review tiene presupuesto de tiempo agregado

**Qué pasó.** El review del slice del importador (420 líneas, dos lentes) corrió sus dos reviewers
—devolvieron resultado de 3.923 y 4.975 bytes— y al pedir el refutador obligatorio la operación
murió con `operation_timeout`: «The negotiated review operation exceeded its aggregate time budget»,
`retry_safe: false`, `mutation_outcome: none`. No hubo veredicto ni corrección.

**Por qué.** Cada transacción tiene un tope de tiempo total; dos corridas de modelo con prompts de
~40 KB lo consumen antes de la etapa de refutación.

**Qué hacer.** Cortes más chicos (200 líneas o menos) y una lente por corte cuando el material es
denso; si una transacción se agota, no reintentar el mismo captura: empezar una transacción nueva
para ese slice con menos alcance. Para la app aplica igual: **operaciones con varios pasos de LLM
necesitan presupuesto por paso y un punto de reanudación**, no una sola transacción larga.

## 11. Revisar por slices también tiene trampas

**Qué pasó.** Tres cortes se aprobaron sin drama (campo `socios_detalle`, catálogo paginado, ficha con
URL propia). En el corte del importador aparecieron tres hallazgos: dos reales y uno falso.

- **Falso positivo (R3-001).** El reviewer afirmó que `clave_nombre` queda vacía porque el comando
  nunca la asigna. Es falso: `OrganizacionComunitaria.clean_fields()` la calcula antes de validar, y
  el comando la obtiene por esa vía. El error se explica porque el slice solo incluye archivos del
  importador: `organizacion/models.py` quedó fuera del corte y el reviewer no pudo ver el override.
  **Consecuencia:** un corte demasiado fino fabrica hallazgos sobre código que no puede leer; el
  arreglo es incluir en el corte el archivo base que define el comportamiento que se usa.
- **Reales (R3-002 y R4).** El parser de fechas aceptaba como «sin dato» cualquier texto sin dígitos
  (`PENDIENTE` habría pasado en blanco), y la creación no atrapaba `IntegrityError`: con dos corridas
  simultáneas la que perdía la restricción única revertía todo y se quedaba sin reporte. Corregidos:
  solo los marcadores conocidos quedan en blanco, y cada fila se crea en su propio savepoint
  reportando el choque como `ya existe`. Pruebas: 9 del importador en verde y la importación real
  sigue dando 2.682 creadas y 27 rechazos.
- **La evidencia del slice.** La corrección se declaró con `correctionLines=54` y quedó pendiente la
  validación dirigida: la fachada rechazó el binding del validador con «collectBinding is missing or
  stale for current STATUS» aun con STATUS fresco, así que el lineage quedó en `correction_required`.
  **Qué hacer:** reportar el defecto de la fachada y no reintentar a ciegas; el corte corregido se
  vuelve a revisar en una transacción nueva cuando el validador funcione.

**Bonus: borrar datos también rompe el presupuesto.** El corte que saca el CSV de Git incluye 2.712
líneas eliminadas, así que excede el presupuesto igual que cuando estaba agregado. Si hay que sacar
datos del repositorio, conviene hacerlo en un corte propio y aceptar que ese corte no se puede
revisar con lentes; lo que se revisa es el código que los consume.

## 12. Dato de negocio: el serial de Excel de 1900 no es lineal

**Qué pasó.** El review detectó que convertir los seriales de Excel con la base `1899-12-30` es
correcto solo desde el serial 61. Los seriales 1 a 59 quedan un día antes y el 60 es el 29/02/1900,
que no existe. Nuestros datos traen una organización constituida en 1900, así que ese registro
entraba con un día de menos.

**Por qué.** Excel arrastra ese error desde Lotus 1-2-3 y no lo corrigió por compatibilidad.

**Qué hacer.** La conversión vive en `serial_a_fecha()` dentro del comando, con la regla explícita:
seriales menores a 60 usan la base `1899-12-31`, el 60 se rechaza (fecha inexistente) y desde 61 se
usa `1899-12-30`. Las pruebas calculan el serial con la misma regla, así que un cambio de base vuelve
a fallar. Efecto en la importación real: una fila más aceptada y una fecha antigua correcta
(2.683 creadas, 26 rechazos).

**Lección para la app.** Cualquier dato que venga de planillas necesita una prueba con los casos
límite históricos, no solo con fechas modernas: el off-by-one no se ve en 2020 y sí en 1900.

## 13. La validación dirigida del review no se puede enviar por la fachada

**Qué pasó.** Corregido el slice del importador, el review pidió la validación dirigida. La fachada
la rechaza siempre con «collectBinding is missing or stale for current STATUS», con STATUS fresco y
con dos formas de binding distintas (objeto completo y objeto con el mismo formato que sí funcionó
para el refutador). El carril que funciona para reviewers y refutadores no acepta el slot
`provider_targeted_validator`.

**Consecuencia.** El lineage queda en `correction_required` para siempre: la corrección está hecha y
verificada (11 pruebas del importador, importación real re-corrida), pero no hay forma de que el
proveedor la valide desde acá.

**Qué hacer.** Es un defecto de la extensión/fachada, no del código. Hay que arreglarlo en la
herramienta (que `gentle_review_capture` acepte el slot del validador, como ya acepta reviewers y
refutador). Mientras tanto, el trabajo no se pierde: los commits correctivos están en la rama y su
evidencia está en esta bitácora. No reintentar el mismo binding: falla igual.

## 15. El validador dirigido del review sigue sin poder enviarse

**Qué pasó.** Reproducido en un segundo feature: tras corregir un hallazgo real (el menú móvil dependía
de JavaScript), el review pidió la validación dirigida y la fachada volvió a rechazarla con
«collectBinding is missing or stale for current STATUS», con STATUS fresco y con el binding recortado al
mismo formato que sí funciona para reviewers y refutador.

**Consecuencia.** El lineage queda en `correction_required` para siempre aunque la corrección esté hecha:
no hay carril desde acá para que el proveedor la valide.

**Qué hacer.** Es un defecto de la extensión, no del código revisado. El trabajo no se pierde: el commit
correctivo queda en la rama con su prueba. Mientras no se arregle, conviene aceptar que los reviews que
exigen corrección van a quedar sin veredicto final y documentarlo así en el feature.

## 14. El reviewer razona sobre Django «de manual», no sobre el que tenés instalado

**Qué pasó.** Un corte quedó bloqueado porque el reviewer afirmó que `DeleteView` nunca llama a
`form_valid` y que el POST borraría la categoría en vez de desactivarla. En Django 6.1 la clase
`BaseDeleteView` construye un formulario y **sí** llama a `form_valid` antes de llegar a
`DeletionMixin.delete`. La comprobación en vivo confirmó el comportamiento correcto: 302, el objeto
sigue existiendo y queda inactivo.

**Por qué.** El modelo razona con la versión de Django que conoce de memoria; el proyecto corre 6.1 y
la MRO cambió respecto de versiones anteriores.

**Qué hacer.** Ante un hallazgo que depende del comportamiento de una clase del framework, **verificar
contra el código instalado** (`inspect.getsource`, la MRO real) y con una prueba en vivo, antes de
tocar producción. Si el hallazgo es falso, se documenta y no se cambia código que funciona: cambiar
para satisfacer una revisión incorrecta introduce riesgo real a cambio de nada.

## 9. Resumen de decisiones de proceso que salieron de esto

- Los datos regenerables no van a Git; el generador y el checksum sí.
- Un review por unidad de trabajo pequeña, no por rama completa.
- Los modelos flash necesitan cortes chicos y presupuesto de salida explícito.
- Verificación con base aislada; migrar la compartida es un paso aparte, con respaldo.
- Antes de cerrar una tarea: suite a archivo con código de salida, `check` y
  `makemigrations --check --dry-run`.
