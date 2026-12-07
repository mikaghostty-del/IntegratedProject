# Matriz de cumplimiento — veinte dimensiones

Lectura conjunta con el [informe](informe.md), el [plan](plan-pruebas.md) y la [arquitectura](arquitectura.md). Se transcriben los nombres de dimensiones de la pauta Excel recibida (filas A4–A35). No se asignan niveles ni puntajes: los máximos por actividad son 40, 30, 20, 20 y 20 (130 total).

**Observado** identifica evidencia concreta del alcance indicado, no conformidad total; **parcial** indica evidencia con brechas; **pendiente** indica que falta la demostración requerida. P# refiere al informe original inspeccionado, no a páginas ni a evidencia de ejecución.

| ID | Actividad / dimensión exacta | Evidencia: ruta o párrafo | Estado | Brecha o alcance |
|---|---|---|---|---|
| D01 | 1 — Estructura y templates del sistema | [Navegación](../../organizacion/tests/test_navegacion.py); informe, actividad 1 | parcial | Navegación por rol comprobada por HTTP; destinos `#` y prueba visual pendientes |
| D02 | 1 — Implementación de CRUD | [CRUD Cuentas](../../cuentas/tests/test_crud_usuarios.py), [Organización](../../organizacion/tests/test_integracion.py), [Indicadores](../../indicadores/tests/test_gestion.py) | parcial | No todos los maestros/metas acreditan CRUD completo; confirmar baja lógica frente a eliminar; sin demo en navegador |
| D03 | 1 — Validaciones y manejo de errores | [Plan](plan-pruebas.md), CP-IND-002 y CP-ORG-002 | parcial | Rechazos y atomicidad en casos concretos; no garantía de todos los datos |
| D04 | 1 — Calidad técnica y organización | [Contratos](../../cuentas/tests/test_contratos.py), [selectores](../../agenda/selectores.py) | parcial | Separación y reutilización observables; sin auditoría integral de mantenibilidad |
| D05 | 2 — Estructura del plan de pruebas | [Plan](plan-pruebas.md), diez fichas; original P868–P1010 | parcial | Plantilla original docente no disponible; conformidad exacta sin confirmar |
| D06 | 2 — Definición de casos de prueba | [Plan](plan-pruebas.md), fichas y criterios de aceptación | observado | Precondiciones, datos, pasos, expectativas y criterio por método; flujos originales no sustituyen fichas |
| D07 | 2 — Cobertura de pruebas unitarias | [JSON histórico](resultados-pruebas.json); informe, actividad 2 | parcial | 442 histórico; 449 instantánea comunicada. Mezcla de pruebas puras/ORM/HTTP, sin porcentaje ni prueba MySQL |
| D08 | 2 — Responsables y ejecución | Informe, tabla por ficha; original P596/P607/P617 y P803 | parcial | Propuesta nominal pendiente de confirmación; ejecutor automatizado agente, no estudiantes |
| D09 | 3 — Configuración de AWS | [Registro](../../odd/tasks/evaluacion-2-aws-tubo.md), L7–L8; [guía](../../deploy/aws/README.md) | parcial | Inventario y SSH observados; configuración preparada, instalación pendiente |
| D10 | 3 — Funcionamiento del sistema desplegado | Original P1084; informe, actividad 3 | pendiente | No se ha desplegado ni demostrado funcionamiento AWS |
| D11 | 3 — Evidencias del despliegue | [Registro](../../odd/tasks/evaluacion-2-aws-tubo.md), L19–L23; informe, actividad 3 | parcial | Solo host/SSH y preparación local; faltan build, DB, TLS, acceso y CRUD externos |
| D12 | 3 — Justificación técnica | Informe, actividad 3; [arquitectura](arquitectura.md) | observado | Una EC2 académica, aislamiento Python y DB privada justificados; capacidad y ejecución aún por comprobar |
| D13 | 4 — Diagrama de Componentes y/o Paquetes | [Arquitectura](arquitectura.md), componentes; original image11 | parcial | Esquema actualizado de dependencias; sin renderizado verificado ni validación completa del equipo |
| D14 | 4 — Diagrama de Despliegue | [Arquitectura](arquitectura.md), local y preparado; original image12 | parcial | Distingue local y destino; no refleja un despliegue AWS ya ejecutado |
| D15 | 4 — Aplicación del paradigma 4+1 | [Arquitectura](arquitectura.md), tabla de cinco vistas | parcial | Mapeo explícito; escenarios AWS y compromisos futuros sin ejecutar |
| D16 | 4 — Coherencia con el sistema | [Selectores](../../agenda/selectores.py), [Nginx](../../deploy/aws/nginx.conf.example); arquitectura | parcial | Local y preparación diferenciados; no afirmar coincidencia total con AWS; clases originales incompletas |
| D17 | 5 — Estándares de construcción | Informe, actividad 5; [contratos](../../cuentas/tests/test_contratos.py) | parcial | Convenciones concretas documentadas; sin certificación ni revisión exhaustiva de estilo |
| D18 | 5 — Estándares de seguridad | [Acceso](../../cuentas/tests/test_acceso.py), [archivos](../../actividades/tests/test_vistas.py), CP-AGE-002 | parcial | Controles locales probados; TLS/red remotos y nueva regla del Tubo pendientes |
| D19 | 5 — Documentación de estándares | Informe, actividad 5, tabla de aplicación/evidencia/límites | parcial | Documentación trazable de controles identificados; no inventario exhaustivo certificado |
| D20 | 5 — Aplicación práctica | [Configuración y pruebas EC2](../../cuentas/tests/test_config_ec2.py), CP-IND-002; informe, actividad 5 | parcial | Aplicación local y preparación verificables; preflight bajo corrección separada y evidencia remota pendiente |

## Decisiones pendientes para cierre

El equipo y docente deben confirmar fecha vigente, formato original de pruebas, responsables por caso y aceptación de baja lógica frente a eliminación. La demostración AWS requiere administrador humano y evidencia funcional real. La ampliación autorizada del Tubo sigue separada de esta corrección documental. Esta matriz no amplía el alcance a los 38 RF del informe ni transforma sus fechas de planificación en hitos cumplidos.
