# Unicidad del RUT compatible con MySQL

Corrección aislada sobre `4949665`, rama `fix/personas-rut-mysql`.
No modifica producción ni la base MySQL de la vista previa.

## Specs

- S1: «vamos con Unicidad del RUT compatible con MySQL».
- S2: «el rut de las personas es obligatorio, recuerda documentar el codigo en español».
- S3: «Mantenerlas separadas»: personas antiguas sin RUT no se fusionan por nombre.
- S4: «Reutilizar la persona»: un mismo RUT identifica a una persona compartida entre organizaciones.
- S5: «¿Cómo verifico que funcionó además de que no dio error?».
- S6: «si, levantalo en ego lite para revisar».

## Tasks

- T1 [S1-S4] Hecho; modelo, migración0011 preservadora, savepoints; ruta worker por contexto;227pruebasSQLiteOK; commit de este corte `fix(organizacion): enforce MySQL RUT uniqueness`, padre4949665.
- T2 [S1-S5] Hecho; MySQL8.4.13:61pruebasOK,2probesindependientes+5migraciónOK, índice/NULL/SQL/APIconcurrente confirmados; mismo commitT1.
- T3 [S1-S5] Hecho; guía española y evidencia en mismo commitT1; ruta padre; corte ~700líneas autorizado. Hash final en espejo Engram y git log.
- T4 [S6] Hecho; base demo respaldada/restauración validada;0011aplicada y conteos preservados; ficha autenticada abierta EgoLite2p1; sin producción.

## Log

L1: «vamos con Unicidad del RUT compatible con MySQL».
L2: Propuesta aceptada: unicidad ordinaria con columna nullable; antiguos vacíos a NULL; altas nuevas con RUT obligatorio. Nunca eliminar ni fusionar registros para resolver duplicados. Una colisión previa debe detener la migración antes de alterar datos; documentar ausencia de rollback DDL atómico en MySQL y necesidad de respaldo/ventana sin escrituras al desplegar.
L3: Base anterior demostró en MySQL8.4.13 que Persona.rut solo tiene índice PRIMARY: la restricción condicional no existe. Corrección con migración0011; no editar0010 ni otras migraciones publicadas. Tema de evidencia previa Engram compatibility/organizaciones-personas/mysql-rut.
L4: Alcance de comprobación: índice UNIQUE real, SQL duplicado rechazado sin cambios, varias personas preservadas con NULL, formulario rechaza RUT nuevo vacío, formatos equivalentes reutilizan persona, conflicto concurrente deja una identidad y ningún vínculo/auditoría parcial. No arreglar otras restricciones (metas/períodos/correcciones) ni tocar agenda.
L5: Worker mwfoifcv-h-xmgo implementó NULL/unique, preflight,0011 y savepoints ante IntegrityError. RED reprodujo NULLausente y TransactionManagementError en vistas; GREEN. Lectura del padre detectó hueco en RUT histórico formateado: consulta canónica lo omitía. Corrección mwfozo9p-i-vk44 congela validador en0011 y normaliza formatos válidos; rechaza duplicados equivalentes/invalidos antesDDL sin exponer RUT/nombres. RED de reutilización/formatos/invalidos, GREEN227organizacion,check/makemigrationslimpios. No cambios a0010.
L6: Base MySQLaislada en contenedor propio sgr-rut-mysql-test,puerto33079 (preview33078 intacto). job-8 exit0:MySQL8.4.13 REDantiguo0010 aceptó dos RUT SQL idénticos; preflight0011 los rechazó sin cambiar filas niNULLabilidad. TestDB test_sgr_rut_test creado/destruido:61pruebasOK11.664s. Warningpreexistente W036 CorreccionActividad permanece, no haywarningRUTcondicional nuevo.
L7: Independiente mwfpd5o1-j-s0wp en test_sgr_rut_verify creado/destruido:2probesOK1.159s +5migraciónportablesOK2.946s. ÍndiceUNIQUE real y columna nullable; SQLconcurrente1éxito/1IntegrityError/1persona;NULLmúltiplesnombresiguales separados; altavacíaHTTP200error exacto/0filas;2POSTparalelosRUTformatosequivalentes HTTP302/302,1persona/2vínculos/3auditorías;vaciarRUTexistente rechazadosincambios. Sin bloqueantes observadosT1-T2; guíaT3leída no ejecuta pasosdeproducción.
L8: Límite de contrato: UNIQUE compara RUT almacenado canónico; aplicación y0011 normalizan. SQL/importacionesmanuales deben respetar ese formato; no se agregó CHECKdeformato ni se afirma protección frente a variantesraw deliberadas fuera del contrato. RecuperaciónDDLMySQLrequiereinspección/respaldo validado, no reapplyciego;reversión conserva identidad/vínculos, no recupera puntos del formato antiguo.
L9: Diff funcional667líneas (284adiciones/15borrados rastreados +169migración+199tests),másbitácora. Mayoría sonpruebas/migración. Corte cohesivo propuesto~700líneas, por encima de guía400; sin commit hasta decisión humana sobre carga de revisión. Assessunassessableporuntracked,plan riesgoalto1 exigeverificaciónindependiente ya cumplida; noinspect/START/receipt.
L10: «si, levantalo en ego lite para revisar»: acepta el corte y autoriza vista previa corregida. Contenedor sgr-personas-preview84/puerto33078 es demostración propia, no producción. Respaldar base antes de0011, conservarla sin reseed ni cuentas nuevas; cambiar únicamente servidor propio8879 de código anterior a fix/personas-rut-mysql. No push/merge ni migraciones remotas.
L11: Servidor propiojob7 detenido. job9exit0:mysqldump privado bajo .venv/preview-rut-fix; validado mediante restauración completa en base nueva dentro del contenedor propio, conteos iguales. Registro local respaldo-validado.json conserva ruta/hash y base de validación. Solo tras validación se aplicó0011 en demo. Todos los conteos preservados salvo+1django_migrations;introspección confirmó UNIQUErut/nullable. No reseed, fusiones ni cambios aproducción.
L12: Nuevo servidor propiojob10 corre código de este worktree en127.0.0.1:8879. EgoLite2p1 autenticado muestra ficha/organizacion/comunitarias/1/ con datos anteriores conservados;finishkeep p1 para revisiónhumana. No se creó cuenta nueva ni se reinició el formulario por errores; el login de fixture se usó una vez al haberse cerrado sesión. Evaluaciónnativa del candidato posterior alcommit; no se atribuye aprobación/receipt desde pruebas.
