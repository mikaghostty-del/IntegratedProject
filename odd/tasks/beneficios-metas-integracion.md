# Integración de Beneficios y metas individuales
Rama local `feat/beneficios-metas-integracion`, merge base de trabajo `f03e17d`.
No publicar ni tocar `main`, la rama anterior o bases existentes.

## Specs
S1. «vamos con 1. y 2. el main ya tiene item y metas individuales»
S2. «a cada actividad de los funcionarios, revisa la otra rama que hizo lo de metas individuales»
S3. «Rama nueva de integración (recomendado)»
S4. «si ajusta el test y levanta una demo en ego lite para q yo revise»

## Tasks
T1 [S1–S3] done | worker | Integrar el avance personal de la actividad de cierre al flujo regular | commit: 38ddaaa
T2 [S1–S3] blocked | independent verifier | El preparador rechazó el worktree; faltan 0→1, alcance y exclusiones verificados de forma independiente. Suite integrada job 23 ya lanzada | commit: pending
T3 [S1–S3] done | parent | Demo operativa en 8012 con base y medios aislados; ingreso Delegado y formulario de cierre comprobados por HTTP | commit: none

## Log
L1. «vamos con 1. y 2. el main ya tiene item y metas individuales» retoma la acreditación de una unidad personal y la demostración aislada asignar → inscribir → cerrar → revisar. La opción «Rama nueva de integración (recomendado)» autorizó combinar `ea24a49` y `a78f3ed` solo en una tercera rama, donde quedó `f03e17d` sin conflictos. RDD para el destino: off (clone_local).
L2. Reusar metas individuales y revisión habitual; el cierre genera una sola actividad y no acredita automáticamente. Solo la actividad vinculada a un cierre real puede omitir contacto/teléfono sin fingir datos del menor. La asignación individual compatible, el período, la evidencia aprobada, la decisión explícita de puntuar y las demás guardas siguen mandando. No cambiar el resto de Actividades ni recalcular puntos históricos manualmente. El merge incorpora el requisito normal de meta personal; fixtures históricos deben ajustarse a ese contrato, no añadir un atajo para todos los beneficios. La demo usa datos sintéticos y base/archivos separados.
L3. T1: RED de la revisión (409), GREEN de 665 pruebas de Actividades/Beneficios. El padre corrigió el texto contextual de la revisión en la plantilla real. Las fallas de entorno por falta de `.venv` fueron reproducidas también en la base; job 23 ejecuta la suite en memoria con ese directorio presente.
L4. Verificador mwn17mpw-c-54je no ejecutó pruebas: su preparador exige un repositorio Git ordinario y rechazó el worktree enlazado. No es un resultado de producto ni prueba del candidato. Para resolver el preparador hace falta una copia Git ordinaria y un selector exacto del candidato; no cambiar el switch RDD ni sustituir con un snapshot sin metadatos.
L5. Demo job 24 en http://127.0.0.1:8012/beneficios/cierres/ con DB, medios y cookies propios, fecha dinámica y meta personal de objetivo 1 para el ítem Beneficio Navidad. Sonda HTTP comprobó autenticación real con CSRF y HTTP 200 en la pantalla de cierres, con los selectores festividad/cargo/funcionario/ítem. La demo queda sin asignaciones ni inscripciones precreadas para recorrer el flujo. No se ejecutó el recorrido completo sobre esta demo.
L6. Suite general job 23: 1663 pruebas, 1 error y 1 omitida, exit 1. El error es `cuentas.tests.test_migracion_grupos.BackfillGruposTests.test_migracion_preserva_cuentas_y_grupos_ajenos`: el plan de Django mezcla reversiones de Cuentas con migraciones hacia adelante de Organización y Beneficios. El mismo test en `main` local `ea24a49` pasó (job 25); no se clasifica como heredado de main. No se tocó Cuentas. Checks ejecutados por separado: sin cambios de esquema, `manage.py check` limpio y `git diff --check` limpio. El job 26 prueba el recorrido por HTTP con CSRF, usando otra copia de la DB y medios aislados; la demo abierta no se modifica.
L7. Job 26 exit 0: recorrido HTTP con CSRF asignar → inscribir → cerrar → aprobar → decidir. Avance personal 0 al cerrar y 0 al aprobar evidencia; 1 tras la decisión explícita. Repetir cierre no agregó actividad ni avance. Esto es evidencia funcional del padre, no un veredicto independiente. En ese momento quedaban pendientes el test de migración de Cuentas y el preparador del verificador.
L8. «si ajusta el test y levanta una demo en ego lite para q yo revise». Alcance autorizado: solo el test de Cuentas. Corregí el objetivo del retroceso para no incluir hojas de otras apps dependientes de migraciones posteriores de Cuentas. Conservé todas las aserciones y la restauración a las hojas en `finally`. Las dos pruebas de migración de grupos pasan (exit 0); suite general relanzada en job 27. RDD efectivo en este worktree: off (clone_local). Ego Lite abrió la demo de 8012 como Delegado en el espacio 63 y conservó la pestaña para revisión.
L9. Job 27: 1663 pruebas, 1 omitida, 0 errores, exit 0. Sin cambios de esquema; `manage.py check` y `git diff --check` pasaron. El resultado no sustituye la verificación independiente: su preparador no admite el worktree y no ejecutó pruebas. Cambios locales sin publicar.

L10. «hace los commits». Guardado local: `d7e990b` corrige solo la prueba de migración, `38ddaaa` guarda la lógica de puntaje y sus pruebas. Tramo `f03e17d..38ddaaa`. La comprobación independiente de puntaje sigue pendiente; el commit no equivale a aprobación ni publicación.
