# Beneficios: flujo objetivo para la Evaluación 3

**Alcance:** habilitar delegaciones y funcionarios, registrar inscripciones y cerrar la carga para revisar el trabajo en Actividades. **Validar y entregar beneficios son tareas del Funcionario fuera del SGR**. Por lo tanto, las entregas pendientes no bloquean el cierre de inscripciones. **Administrador, Coordinador y Delegado conservan el alta directa** dentro de su alcance: esas inscripciones cuentan para el registro y el cupo, pero no generan actividades de Funcionario.

Este documento describe el **flujo aprobado para diseñar**, no el estado de la demo ni el esquema desplegado. Reemplaza para este alcance las reglas incompatibles de [los requisitos anteriores](../requerimientos-beneficios-festividades.md), en particular RN-17, REQ-18 y la asignación de cierre de la sección 10. No implica borrar registros históricos.

## Épica propuesta: gestionar inscripciones a beneficios y acreditar el trabajo

**Objetivo:** que cada delegación pueda administrar sus inscripciones y que el trabajo de los funcionarios se pueda revisar y acreditar desde Actividades, sin registrar la entrega del beneficio en el SGR.

El módulo **Beneficios** es una parte del sistema; la **épica** es la unidad de planificación que agrupa estas siete historias de usuario. Se puede organizar en dos bloques: configuración e inscripción (HU-01 a HU-04) y cierre, evidencia y puntaje (HU-05 a HU-07).

## Activación en un entorno de pruebas

El flujo queda desactivado por defecto. Para ensayarlo, usá una base y un almacenamiento aislados, aplicá las migraciones nuevas (`beneficios` 0008–0010 y `actividades` 0011) y ejecutá con `BENEFICIOS_FLUJO_DELEGACION=1`. No habilites el flujo en una base sin migrar. Las migraciones no asignan cobertura, no cierran asignaciones antiguas y no recalculan puntajes históricos.

## Requerimientos, historias y casos de uso

| Requisito | Historia de usuario | Caso de uso |
|---|---|---|
| **BEN-01** | **HU-01.** Como Administrador o Coordinador, quiero crear un beneficio para una delegación o para todas, para definir su cobertura. | **CU-01** Crear beneficio |
| **BEN-02** | **HU-02.** Como Delegado, quiero crear un beneficio para mi delegación, para organizar sus inscripciones. | **CU-01** Crear beneficio |
| **BEN-03** | **HU-03.** Como Delegado, quiero habilitar por cargo, por funcionario o por ambos, para definir quién puede inscribir en mi delegación. | **CU-02** Habilitar inscripción |
| **BEN-04** | **HU-04.** Como Funcionario, quiero seleccionar un beneficio vigente para el que estoy habilitado e inscribir directamente, sin elegir una asignación de cierre. Como Administrador, Coordinador o Delegado, quiero mantener el alta directa dentro de mi alcance, para inscribir sin depender de la habilitación. | **CU-03** Inscribir menor |
| **BEN-05** | **HU-05.** Como Delegado, quiero cerrar las inscripciones de mi delegación para detener las altas y generar las actividades de los Funcionarios que inscribieron, eligiendo un ítem compatible por cargo participante. | **CU-04** Cerrar inscripciones |
| **BEN-06** | **HU-06.** Como Funcionario, quiero que mi actividad tenga una constancia automática y poder adjuntar evidencia adicional si hace falta. | **CU-04** Cerrar inscripciones (genera la constancia) y **CU-05** Adjuntar evidencia |
| **BEN-07** | **HU-07.** Como Delegado, quiero revisar la actividad y decidir si puntúa para acreditar el trabajo en la meta individual correspondiente. | **CU-06** Revisar actividad y decidir puntaje |

## Criterios de aceptación

- **CA-01 (HU-01/HU-02).** Administrador y Coordinador pueden elegir una delegación o todas. Para un Delegado, la cobertura es su propia delegación; el SGR rechaza un intento de crear para otra o para todas.
- **CA-02 (HU-03).** Habilitar un cargo habilita a sus funcionarios activos de esa delegación. Habilitar a una persona la autoriza individualmente. Si se usan ambos criterios, basta con cumplir uno; coincidir por dos vías no duplica la autorización. El Delegado no habilita personas de otra delegación ni para beneficios que no aplican a la suya.
- **CA-03 (HU-04).** El Funcionario elige un beneficio vigente habilitado. Administrador y Coordinador conservan el alta directa en cualquier delegación con cobertura y el Delegado solo en la suya, sin depender de la habilitación y sin elegir una asignación de cierre. Esa alta directa ocupa cupo y pasa por el control de duplicados igual que la del Funcionario. El SGR comprueba permiso, ventana, cupo y duplicado al guardar. Rechaza un alta fuera de alcance o plazo sin crear una inscripción y registra la cuenta que inscribió para el cierre.
- **CA-04 (HU-05).** El fin de la ventana impide altas, pero **no** crea actividades. El cierre manual bloquea altas solo para el beneficio en la delegación del Delegado; no consulta entregas ni exige que hayan finalizado. Tras el cierre, las demás delegaciones no cambian de estado.
- **CA-05 (HU-05).** Si dos de tres habilitados inscribieron, el cierre crea dos actividades, una por Funcionario autor, aunque hayan inscrito varios menores cada uno. Las inscripciones registradas por Administrador, Coordinador o Delegado quedan en el registro y en el cupo, pero no generan actividad porque su autor no es un Funcionario. Si ningún Funcionario inscribió, el cierre no crea actividades. Repetir el cierre no duplica actividades.
- **CA-06 (HU-06).** Cada actividad generada incluye una constancia resumida sin datos identificatorios de menores. El Funcionario puede adjuntar evidencia adicional mediante Actividades; no tener ese adjunto no impide la revisión de la constancia.
- **CA-07 (HU-07).** Ni el cierre ni aprobar la evidencia suman por sí solos. La decisión «Puntúa», con evidencia aprobada y una meta individual compatible, puede sumar una unidad al Funcionario autor de las inscripciones. Una inscripción de Administrador, Coordinador o Delegado no deriva actividad, así que tampoco puede sumar por esa vía. La actividad no acredita entregas, no da puntos por cada menor y no altera las reglas normales de Actividades.

## Diagramas UML de casos de uso

| Vista | Archivo SVG | Casos de uso |
|---|---|---|
| General | [01 · Beneficios: vista general](diagramas/beneficios/01-vista-general.svg) | CU-01 a CU-06 |
| Configuración e inscripción | [02 · Configuración e inscripción](diagramas/beneficios/02-configuracion-inscripcion.svg) | CU-01 a CU-03 |
| Cierre, evidencia y puntaje | [03 · Cierre, evidencia y puntaje](diagramas/beneficios/03-cierre-revision.svg) | CU-04 a CU-06 |

![Vista general de casos de uso de Beneficios](diagramas/beneficios/01-vista-general.svg)

El límite contiene Beneficios y el módulo existente de Actividades; la generación de la actividad y su constancia son resultados de CU-04, no actores externos. CU-03 lo comparten los cuatro actores: el Funcionario por habilitación y, por alta directa, Administrador y Coordinador en cualquier delegación con cobertura y Delegado en la propia. Las dos vistas de detalle reutilizan los IDs de la vista general.

### Fuente PlantUML de la vista general

```plantuml
@startuml
left to right direction
actor Administrador as Admin
actor Coordinador as Coord
actor Delegado as Deleg
actor Funcionario as Func
rectangle SGR {
  package Beneficios {
    usecase "CU-01 Crear beneficio" as CU01
    usecase "CU-02 Habilitar inscripción" as CU02
    usecase "CU-03 Inscribir menor" as CU03
    usecase "CU-04 Cerrar inscripciones" as CU04
  }
  package Actividades {
    usecase "CU-05 Adjuntar evidencia" as CU05
    usecase "CU-06 Revisar actividad\ny decidir puntaje" as CU06
  }
}
Admin -- CU01
Admin -- CU03
Coord -- CU01
Coord -- CU03
Deleg -- CU01
Deleg -- CU02
Deleg -- CU03
Deleg -- CU04
Deleg -- CU06
Func -- CU03
Func -- CU05
note right of CU04
  Una actividad con constancia por cada
  Funcionario que inscribió en la delegación.
  No verifica entregas.
end note
@enduml
```

## Secuencia objetivo: cerrar y revisar

```mermaid
sequenceDiagram
    actor D as Delegado
    participant B as Beneficios
    participant A as Actividades
    actor F as Funcionario
    D->>B: Confirmar cierre y elegir un ítem por cargo participante
    B->>B: Verificar alcance y cerrar altas para esa delegación
    loop Por cada Funcionario autor de al menos una inscripción
        B->>A: Generar una actividad con constancia agregada
    end
    B-->>D: Informar cierre registrado
    opt El funcionario adjunta evidencia adicional
        F->>A: Adjuntar evidencia a su actividad
    end
    D->>A: Revisar actividad y evidencia
    D->>A: Decidir si puntúa
    A-->>D: Registrar decisión según la meta individual y el flujo vigente
```

La secuencia muestra el resultado exitoso. Un cierre ya registrado no vuelve a generar actividades. Las altas directas de Administrador, Coordinador o Delegado no producen una vuelta del bucle. No hay un paso de entrega ni de validación del menor en el SGR.

## Modelo de datos conceptual para el DER

Los nombres representan conceptos, **no tablas nuevas obligatorias**. La cobertura vincula un beneficio con las delegaciones alcanzadas; el cierre pertenece a ese par. Las habilitaciones por cargo y por persona son distintas del autor real de cada inscripción: ese autor es una **CUENTA** con cualquiera de los roles permitidos, y solo cuando actúa como Funcionario el cierre deriva una actividad. Se reutilizan las relaciones existentes de Actividades con evidencia y metas individuales.

```mermaid
erDiagram
    BENEFICIO ||--|{ COBERTURA_DELEGACION : aplica_en
    DELEGACION ||--o{ COBERTURA_DELEGACION : recibe
    COBERTURA_DELEGACION ||--o{ HABILITACION_CARGO : autoriza
    CARGO ||--o{ HABILITACION_CARGO : habilita
    COBERTURA_DELEGACION ||--o{ HABILITACION_FUNCIONARIO : autoriza
    FUNCIONARIO ||--o{ HABILITACION_FUNCIONARIO : recibe
    COBERTURA_DELEGACION ||--o{ INSCRIPCION : agrupa
    CUENTA ||--o{ INSCRIPCION : registra
    CUENTA ||--o| FUNCIONARIO : actua_como
    COBERTURA_DELEGACION ||--o| CIERRE_INSCRIPCIONES : finaliza
    CIERRE_INSCRIPCIONES o|--o{ ACTIVIDAD : genera
    FUNCIONARIO ||--o{ ACTIVIDAD : es_titular_de
```

Unicidad del flujo objetivo: como máximo un cierre por beneficio y delegación, y como máximo una actividad derivada por Funcionario autor en ese cierre; las altas directas de Administrador, Coordinador o Delegado cuentan para el cupo y el duplicado, pero no derivan actividad. Una actividad normal no requiere un cierre de Beneficios.

## Qué actualizar en los diagramas generales

| Diagrama existente | Cambio para la Evaluación 3 |
|---|---|
| Alcance del SGR | Mostrar Beneficios conectado a Actividades, sin validación ni entrega de menores dentro del sistema. |
| Secuencias | Incorporar la secuencia de cierre y revisión como vista adicional; no reemplaza la secuencia de recuperación de cuenta. |
| DER | Usar el modelo conceptual para planificar. Mantener el DER físico como evidencia del esquema implementado hasta que exista la implementación del flujo objetivo. |
| Topología AWS | Sin cambios: esta definición no agrega infraestructura ni servicios. |
