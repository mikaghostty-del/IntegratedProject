# Informe técnico — Evaluación 2: Sistema de Gestión de Resultados

## Portada

| Campo | Identificación |
|---|---|
| Asignatura / sección | Ingeniería de Software / TI3043 |
| Docente | Francisco Gabriel Caiceo León |
| Integrantes | Joaquín Pizarro · Matías Codoceo · Matías Contreras · Alejandro Aracena |
| Fecha histórica del informe recibido | 19/10/2026; no acredita la fecha vigente de entrega |
| Fecha de entrega de esta evaluación | Pendiente de confirmación con el docente |

El SGR apoya la definición de metas por cargo, el registro de actividades con evidencia y la consulta de cumplimiento en delegaciones municipales. Esta revisión conserva la planificación del informe original y reorganiza su presentación según las cinco actividades evaluadas. **Existen pruebas locales y preparación de infraestructura; AWS y la ampliación del Tubo siguen pendientes.** No se acredita cumplimiento integral ni se asigna una calificación.

## Índice manual

1. [Actividad 1: Templates y CRUD](#actividad-1-templates-y-crud)
2. [Actividad 2: Plan de pruebas](#actividad-2-plan-de-pruebas)
3. [Actividad 3: Despliegue en AWS](#actividad-3-despliegue-en-aws)
4. [Actividad 4: Paradigma 4+1](#actividad-4-paradigma-41)
5. [Actividad 5: Estándares de desarrollo y seguridad](#actividad-5-estándares-de-desarrollo-y-seguridad)
6. [Glosario](#glosario)
7. [Referencias](#referencias)

### Fuentes y alcance

La [matriz de cumplimiento](matriz-cumplimiento.md) identifica las veinte dimensiones de la pauta, sin convertirlas en puntajes. Las referencias P# corresponden a párrafos del informe Word recibido, no a páginas. Las copias de inspección locales no forman parte de la entrega; los originales Word y Excel permanecen intactos.

Se reutilizan portada (P1–P12), propósito y organización modular (P43–P54), Scrum y cronograma (P508–P630), glosario y referencias (P1085–P1136). Las tres actividades de planificación originales (P18–P56) no equivalen a las cinco actividades de esta evaluación. Los 38 requisitos funcionales originales constituyen contexto del producto, no autorización para implementarlos todos. La evaluación excluye transaccionales; la solicitud adicional sobre Tubo se registra como trabajo separado.

## Actividad 1: Templates y CRUD

El proyecto se divide en Cuentas, Organización, Indicadores, Actividades y Agenda. Las plantillas por aplicación y la navegación por rol permiten separar presentación y reglas del servidor. Las pruebas HTTP comprueban respuestas y permisos, pero no sustituyen una demostración de interfaz en navegador.

| Área | Evidencia existente | Límite frente a la pauta |
|---|---|---|
| Cuentas | [Pruebas de CRUD](../../cuentas/tests/test_crud_usuarios.py): altas, consulta, edición, eliminación y autorización | Sin demostración CRUD en navegador/AWS |
| Delegaciones y cargos | [Integración Organización](../../organizacion/tests/test_integracion.py), fichas CP-ORG-001/002 | La interfaz usa baja lógica y reactivación; debe confirmarse si satisface «eliminar» en la pauta |
| Ítems, períodos y metas | [Gestión de indicadores](../../indicadores/tests/test_gestion.py), CP-IND-001/002: pautas y redistribución | No acredita CRUD maestro completo de metas ni eliminación de todos los catálogos |
| Navegación | [Pruebas de navegación](../../organizacion/tests/test_navegacion.py) | Persisten destinos `#`, incluidos Cargos y metas y Auditoría; no se consideran pantallas terminadas |
| Validaciones | CP-IND-002 comprueba rechazo atómico; CP-ORG-002 rechaza nombre vacío | Cada garantía se limita a las tablas y variantes comparadas por su prueba |

No se declara que todos los CRUD estén completos. El informe original exige unicidad de delegación en P100, mientras CP-ORG-002 documenta duplicados permitidos: esa diferencia requiere acuerdo de requisitos, no una afirmación de conformidad.

### Planificación reutilizada y límite del Tubo

Se conserva como **plan original**, no como acta de ejecución, la organización Scrum: Product Owner docente/cliente, Scrum Master rotativo y equipo de cuatro integrantes; cinco sprints de tres semanas (P508–P630). El plan distribuye identidad y catálogos, actividades, agenda y cierre. No se inventan fechas de finalización ni se confirma que sus ceremonias o integraciones hayan ocurrido. La definición de terminado original incluye navegador y revisión de otro integrante (P561–P567), todavía no acreditados para esta entrega. No se publica ni se integra esta rama en main; se prevén cambios posteriores de un compañero.

El Tubo actual es una consulta de actividades marcadas para agenda. [Agenda](../../agenda/views.py) acepta lectura GET; [sus selectores](../../agenda/selectores.py) limitan al Funcionario a actividades propias, al Delegado a su delegación y a roles globales a agregados. Sus estados son de evidencia, no transiciones operativas de compromisos.

La regla autorizada futura permite al funcionario ver todo el Tubo de su delegación y actualizar compromisos propios o asignados. Esa ampliación, sus transiciones y sus pruebas de denegación no se presentan como implementadas. Tampoco amplía automáticamente permisos sobre fotografías privadas.

## Actividad 2: Plan de pruebas

El [plan existente](plan-pruebas.md) contiene diez fichas, dos por aplicación, con precondiciones, datos, pasos y resultados esperados, además de matrices por método. Se incorpora por referencia para evitar duplicación. Los casos de uso originales P868–P1010 aportan flujos de negocio, pero no constituyen por sí solos un plan ejecutable.

El criterio de aprobación por ficha exige que el método identificado termine sin fallos y satisfaga todas sus aserciones, incluidos códigos, mensajes y ausencia de cambios cuando la ficha los especifica. No se extrapola ausencia de cambios a pruebas que solo comprueban una respuesta. Se distinguen pruebas puras, modelo/ORM e integración HTTP; no se dispone de porcentaje de cobertura medido ni de validación MySQL.

| Registro | Resultado y alcance |
|---|---|
| Histórico 20/10/2026 | [JSON por método](resultados-pruebas.json): 442 métodos aprobados; se conserva sin modificar |
| Configuración EC2 corregida | 445 pruebas, salida 0, 202,114 s; contraseña exacta revisada independientemente |
| Preparación bootstrap, instantánea comunicada por el coordinador | Job-36: 449 pruebas, salida 0, 177,993 s; incluye cuatro pruebas CLI |
| Restricción | La instantánea de 449 precede a una corrección separada del preflight: el verificador detectó que errores de inspección podían dejar continuar. No valida esa corrección ni autoriza despliegue |

Estas ejecuciones corresponden al agente automatizado, no a los estudiantes. No se ejecutó nuevamente la suite para redactar este informe. Los resultados proceden de la coordinación y del [registro de trabajo](../../odd/tasks/evaluacion-2-aws-tubo.md); el JSON no contiene la instantánea de 449.

### Responsables y condiciones

La siguiente asignación por ficha es una **propuesta pendiente de confirmación del equipo**, derivada de los propietarios de módulos del plan original P596, P607 y P617. No atribuye ejecución humana pasada. La participación general en pruebas de P803 no identifica responsables por caso.

| Fichas | Responsable humano propuesto | Rol de prueba / condiciones |
|---|---|---|
| CP-LOGIN-001 y CP-CUENTAS-002 | Alejandro Aracena | Revisión de identidad; cliente anónimo y roles de fixture según ficha |
| CP-ORG-001 y CP-ORG-002 | Joaquín Pizarro | Revisión de catálogos; administrador, otros roles e inactivo de fixture |
| CP-IND-001 y CP-IND-002 | Joaquín Pizarro | Revisión de pautas; delegado, cargo y período ficticios |
| CP-ACT-001 y CP-ACT-002 | Matías Codoceo | Revisión de validación; objetos simulados y funcionario/ítems ficticios |
| CP-AGE-001 | Joaquín Pizarro | Revisión del cálculo; funciones puras sin BD |
| CP-AGE-002 | Matías Contreras | Revisión de Agenda; matriz de cuatro roles con BD efímera |

Las condiciones locales y comandos reproducibles se encuentran en el plan: entorno virtual compatible, SQLite en memoria y archivos temporales de fixtures, sin base compartida. Las demás filas de matrices conservan responsable humano pendiente. El formato docente original de pruebas no está disponible para cotejo: la conformidad exacta con su plantilla queda **sin confirmar**, aunque el plan anterior la mencione.

## Actividad 3: Despliegue en AWS

Se observó únicamente inventario y acceso SSH de lectura: instancia nueva t3.small en us-east-1, Amazon Linux 2023, Python 3.9 del host, aproximadamente 2 GB de RAM y 6,4 GB libres. Esa evidencia no demuestra instalación ni acceso a la aplicación. Se mantiene el estado pendiente declarado en P1084 del informe original.

La [guía EC2](../../deploy/aws/README.md) prepara Docker con Python 3.13 y Gunicorn, MySQL 8.4 privado en la **misma EC2**, volumen persistente y Nginx del host para TLS y estáticos. Python del host no se sustituye. El aislamiento permite preparar una versión compatible con Django (Django Software Foundation, s. f.-a, s. f.-b); la capacidad disponible debe comprobarse durante el build. Una sola máquina simplifica el laboratorio, pero concentra fallas y no ofrece alta disponibilidad.

No se han realizado instalación, build AWS, migración MySQL ni despliegue TLS. El administrador debe crearse interactivamente por una persona autorizada. El certificado autofirmado previsto es académico y no públicamente confiable. SQLite local permanece sin cambios y no se copia al servidor.

Para acreditar la actividad faltan registros no sensibles de configuración/versiones, build y conexión real del usuario MySQL, migración en base nueva, TLS verificado, acceso externo, login, permisos, CRUD y persistencia tras reinicio. Las capturas deberán identificar fecha, responsable y resultado sin contraseñas, cookies ni datos personales. No existen pruebas funcionales AWS ni demostración CRUD en navegador en esta instantánea.

## Actividad 4: Paradigma 4+1

El [anexo de arquitectura](arquitectura.md) relaciona explícitamente vistas lógica, desarrollo, procesos, física y escenarios (+1), con diagramas Mermaid de componentes, entorno local y despliegue preparado. No se presenta una propuesta como instalación realizada.

Se conserva la descomposición modular útil de image11 del informe original. Se corrige la ubicación del cálculo en Agenda y se explicitan las lecturas de Actividades e Indicadores. Image12 mostraba un servidor de BD separado y «producción» prevista; no representa la decisión actual de una sola EC2. El nuevo diagrama distingue esa propuesta de la configuración local SQLite vigente. Image10, de clases, carece de agenda/compromisos; su actualización queda planificada, sin inventar clases implementadas ni tratarla como dimensión obligatoria adicional de la pauta.

## Actividad 5: Estándares de desarrollo y seguridad

Se documentan convenciones y controles comprobables, no una certificación ISO, auditoría integral OWASP ni seguridad de producción.

| Convención o control aplicado | Aplicación y evidencia | Límite |
|---|---|---|
| Organización Django por aplicaciones | Modelos, vistas y plantillas por dominio; [vistas de Agenda](../../agenda/views.py) delegan consultas a selectores | No implica uniformidad absoluta de todo el código |
| Reutilización de contratos y servicios | [Pruebas de contratos](../../cuentas/tests/test_contratos.py) verifican objetos compartidos y separación de capas | Evidencia acotada a Cuentas |
| Nomenclatura y rutas trazables | Métodos de prueba descriptivos y etiquetas ejecutables en el plan; vistas y rutas por aplicación | No se ha ejecutado auditoría exhaustiva de estilo |
| Autorización en servidor | CP-CUENTAS-002 y CP-AGE-002: roles persistidos y rechazo HTTP | El menú no sustituye autorización; ampliación del Tubo pendiente |
| Protección CSRF y sesión | [Pruebas de acceso](../../cuentas/tests/test_acceso.py) y CRUD: tokens, rotación y denegaciones | No prueba seguridad integral del despliegue |
| Validación y atomicidad | CP-IND-002: HTTP 400 y seis tablas sin cambios; CP-ACT-001 valida extensión | La extensión por sí sola no demuestra contenido seguro |
| Archivos privados | [Pruebas de archivo](../../actividades/tests/test_vistas.py): dueño/delegado autorizados; demás denegados | AWS todavía sin prueba; nunca servir media mediante alias público |
| Configuración separada por entorno | [Configuración EC2](../../config/settings_ec2.py) y [pruebas](../../cuentas/tests/test_config_ec2.py): parámetros obligatorios y contraseña sin recorte | Importación/pruebas locales no prueban controlador ni servidor MySQL |
| Red y TLS preparados | [Plantilla Nginx](../../deploy/aws/nginx.conf.example): proxy loopback, static separado, `/media/` 404; MySQL sin publicación de 3306 | Configuración propuesta, no control remoto observado |

El resultado es una entrega documental trazable con brechas explícitas. El cierre requiere confirmar fecha, plantilla y responsables, resolver alcance de baja lógica/CRUD maestro y reunir evidencia real AWS. La solicitud adicional del Tubo conserva su estado pendiente; no se declara «cumple» global.

## Glosario

Adaptación del glosario original P1085–P1125, sin convertir sus reglas propuestas en garantías implementadas.

| Término | Definición |
|---|---|
| Actividad | Registro del trabajo de un funcionario con fecha, descripción y eventual evidencia |
| Cargo / rol | Puesto asociado a ítems / autoridad de acceso al sistema; no son equivalentes |
| Delegación | Unidad territorial que agrupa funcionarios |
| Ítem / meta | Tipo de actividad medible / objetivo y peso asociados a un período |
| Cumplimiento ponderado | Combinación del avance respecto del objetivo y del peso de cada ítem |
| Evidencia | Archivo que respalda una actividad y se somete a validación |
| Tubo | Consulta de actividades marcadas para agenda; ampliación a compromisos pendiente |
| CRUD | Crear, consultar, modificar y eliminar; la equivalencia de baja lógica debe confirmarse |
| Backlog / sprint | Trabajo priorizado / iteración; el plan original propone tres semanas |
| 4+1 | Vistas lógica, desarrollo, procesos y física, relacionadas mediante escenarios |
| TLS autofirmado | Cifrado con certificado cuya confianza debe verificarse expresamente; no acredita confianza pública |

## Referencias

Amazon Web Services. (s. f.). *Installing Docker*. AWS Serverless Application Model Developer Guide. https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/install-docker.html

Django Software Foundation. (s. f.-a). *Databases: MySQL notes*. Django documentation (6.1). https://docs.djangoproject.com/en/6.1/ref/databases/#mysql-notes

Django Software Foundation. (s. f.-b). *FAQ: Installation*. Django documentation (6.1). https://docs.djangoproject.com/en/6.1/faq/install/

Pizarro, J., Codoceo, M., Contreras, M., & Aracena, A. (2026). *Informe técnico de planificación y diseño de producto software: Sistema de Gestión de Resultados (SGR)* [Informe académico no publicado]. Ingeniería de Software, TI3043.

La referencia académica identifica el documento recibido; no supone publicación ni validación de sus afirmaciones. Las fuentes oficiales corresponden a las ya utilizadas por la guía de despliegue, sin consulta de red adicional durante esta revisión.
