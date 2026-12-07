# Ajustes en el listado y alta de Beneficios
Rama `feat/beneficios-metas-integracion`; preservar las modificaciones previas sin commit.
Sin publicación ni datos reales.

## Specs
S1: «quiero que corrijas el banner tiene una franga blancas dejala ajustada al texto no todo el banner»
S2: «en el panel lateral hay que dejar la opcion que el delgado pueda quitar el anulado, en los estados quitar lo del puntaje, dejalo hasta entregado.»
S3: «hace que el sea clickeable las filas para ver detalles y ocultar detalles ajusta el scroll horizontall.»
S4: «modifica el formulario de inscripcion hacelo igual a este [Image#1] y modifica el campo de registro de correo al del funcionario que realiza la inscripcion automaticamente.»
S5: «Volver al estado anterior (recomendado)»

## Tasks
T1 [S1,S3] done | worker paralelo | banner, tabla y panel; navegador pendiente en T4 | commit: c31b95e
T2 [S4] done | worker paralelo | formulario de tres secciones y correo de la cuenta | commit: d949e2c
T3 [S2,S5] done | permisos, restauración por auditoría y tres hitos verificados | commit: 5918716
T4 [S1–S5] done | 409 pruebas, 47 verificaciones independientes y Ego Lite; MySQL simultáneo no probado | commit: c31b95e / d949e2c / 5918716
T5 [S1–S5] done | commits locales separados por solicitud expresa; verificación previa del puntaje sigue bloqueada | commit: c31b95e / d949e2c / 5918716

## Log
L1. «quiero que corrijas el banner tiene una franga blancas dejala ajustada al texto no todo el banner, en el panel lateral hay que dejar la opcion que el delgado pueda quitar el anulado, en los estados quitar lo del puntaje, dejalo hasta entregado. hace que el sea clickeable las filas para ver detalles y ocultar detalles ajusta el scroll horizontall.
modifica el formulario de inscripcion hacelo igual a este [Image#1] y modifica el campo de registro de correo al del funcionario que realiza la inscripcion automaticamente.»
L2. «Volver al estado anterior (recomendado)»: restaurar Inscrita o Validada según auditoría; sin historial confiable, Inscrita. Solo Delegado de su delegación. Bloquear si la asignación de cierre ya fue cerrada; anular no libera cupo. Preservar anonimización por retención. No modificar el puntaje individual de cierres.
L3. Imagen: tarjeta con encabezado y ocultar formulario, tres bloques numerados: festividad/agrupación/teléfono; RUT/nombre/género/rango; folio/tramo RSH. Botones Registrar inscripción y Cancelar. Mantener colores/tema del SGR y campos condicionales de cierre y delegación. Correo del actor resuelto exclusivamente en servidor. Sin archivos compartidos entre los dos primeros writers. T3 tocará vistas/estados después. El trabajo anterior de puntaje aún está sin commit y con verificador bloqueado; no reincorporar ni publicar junto a este cambio.
L4. T1: 61 pruebas Django y sintaxis JS pasaron; se agregó el recorrido de clic/scroll para la comprobación de navegador. T2: RED observado y 92 pruebas enfocadas en verde, con correo del actor incluso si el cliente envía otro. T3 sigue con superficies separadas.
L5. El writer de T3 alcanzó a escribir implementación, pruebas y documentación, pero agotó el tiempo antes de emitir resultado; no se relanzó. El padre lanzó comprobación integral de Beneficios en job 30 sobre SQLite en memoria.
L6. Job 30 exit 0, 409 pruebas, sin cambios de migración y chequeos de Django y JS limpios. Verificador independiente mwnmorav-h-xj26: 45 pruebas enfocadas y 2 sondas pasaron; la ruta Python inexistente no ejecutó pruebas inicialmente y se corrigió a Python de sistema. Concurrencia simultánea MySQL no observada; se verificó alcance, POST/CSRF, auditoría y orden de bloqueo con pruebas.
L7. Ego Lite job 32 exit 0: ancho de franja 242 px frente a banner de 1092 px, fila abre y cierra, tres hitos, a 390 px el documento mide 390 px, formulario de tres bloques sin input de correo. Vista del formulario retenida en espacio 64, demo 8013 aislada. No se mezclan estos cambios con el commit pendiente de integración del puntaje ni se publican.
L8. «hace los commits». Tramo de ajustes `38ddaaa..5918716`, separado por comportamiento. Sin publicación; la revisión del puntaje sigue abierta.
L9. «falta la creacion del beneficio este debe ser creado por admin, coordinador y delegado.» Alta de festividad en Beneficios: ruta `festividades/nueva/` (`festividad_crear`), vista `alta_festividad` bajo `ROLES_QUE_CREAN`, `FormularioFestividad` sobre las reglas existentes del modelo, plantilla `festividad_form.html` y enlace «+ Nueva festividad» condicionado a `puede_crear`. Pruebas en `beneficios/tests/test_alta_festividad.py`. Verificación independiente mwnyee83-l-2qyg: 104 pruebas exit 0, `check` y `makemigrations --check` limpios; sondas propias confirmaron 200/302 para los tres roles, 403 para Funcionario por GET y POST, rechazos sin crear (ventana, evento, duplicado, cupo 0/negativo) y enlace por rol. Avisos preexistentes: el duplicado distingue mayúsculas y cupo vacío significa sin tope; ambos documentados y aceptados. Sin commit ni publicación.
