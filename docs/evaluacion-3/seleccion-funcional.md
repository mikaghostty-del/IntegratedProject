# Selección funcional para la Evaluación 3

**Estado: pantalla unificada de Ítems y Metas verificada localmente con 798 pruebas Python, 10 tests JavaScript, navegador funcional y revisión independiente dentro del alcance.**
Ver [uso de la pantalla](../items-metas-unificados.md) y [evidencia de cierre](evidencias/panel-items-metas.md).
El resto de mantenedores y transacciones continúa pendiente; esto no acredita EC2 ni la entrega completa.
Las 720 pruebas y recorridos anteriores corresponden al worktree de origen. Ver
[integración sobre la base actualizada](integracion-base-actualizada.md) para los resultados y límites de esta copia.
El resto de mantenedores y transacciones sigue pendiente.
El equipo consta de cuatro estudiantes. Esta selección adapta la rúbrica al negocio del SGR:
los entregables son obligatorios y las cantidades objetivo son **8 mantenedores y 4 transacciones operacionales**.
Las autorizaciones posteriores cubren las unidades de Delegaciones/Cargos e Ítems/Metas,
no la implementación automática de todos los módulos propuestos.
La revisión de la base real y las decisiones de los módulos nuevos siguen pendientes.

## Criterio de selección

Un mantenedor administra datos de referencia del negocio durante su ciclo de vida. Como regla
habitual se prefiere desactivar y reactivar antes que eliminar, preservando referencias e historial;
una eliminación física requiere justificación y revisión de sus efectos. Las operaciones concretas,
permisos y restricciones se confirmarán en el diseño. Una transacción operacional representa un
flujo de negocio identificable; no equivale necesariamente a una transacción atómica de base de datos.

## Mantenedores propuestos

| ID | Selección y situación | Pendiente o límite |
| --- | --- | --- |
| M1 | **Usuarios**: CRUD y búsqueda; el rol asigna su grupo fijo de Django. | Matriz aprobada conservada, permisos efectivos visibles y barrera HTTP adicional. 888 pruebas globales y verificación independiente aprobadas; requiere aplicar `cuentas.0004_grupos_perfil` antes de activar en otra base. [Evidencia](evidencias/grupos-permisos.md). |
| M2 | **Delegaciones**: crear, buscar por nombre, filtrar por estado, listar, editar, desactivar y reactivar. | Primera unidad: búsqueda/filtros y total de funcionarios corregido; evidencia local enlazada debajo. |
| M3 | **Cargos**: crear, buscar por nombre o descripción, filtrar por estado, listar, editar, desactivar y reactivar. | Primera unidad: búsqueda/filtros verificados; evidencia local enlazada debajo. |
| M4 | **Ítems**: crear, listar, editar, buscar por nombre, filtrar por cargo y estado, desactivar y reactivar. | Pantalla unificada con Metas: altas, nombres y estados sin abandonar el contexto; rutas anteriores conservadas. Interacción verificada. |
| M5 | **Períodos**: crear, listar, buscar por nombre, filtrar abierto/cerrado, corregir nombre y abrir/cerrar. | Fechas de registros existentes no editables; retiro pospuesto. [Alcance y evidencia local](evidencias/periodos.md): 17 pruebas focalizadas, 805 globales y navegador aprobados. |
| M6 | **Metas por ítem y período**: existen metas y ponderaciones agrupadas, ahora en la pantalla unificada. | Pesos inactivos fijos, borradores conservados y guardado conjunto del 100 % verificados. No se añadieron operaciones individuales de eliminación de metas. |
| M7 | **Organizaciones comunitarias**: catálogo común con ficha opcional y tipos; Administrador/Coordinador globales, Delegado/Funcionario gestionan las propias. | Ampliación verificada: 835 globales, 50 focalizadas, 49 independientes; manual 1–4 aprobada por el usuario y lectura móvil corregida/comprobada en navegador. [Evidencia actual y capturas](evidencias/organizaciones-ficha-permisos.md). Cortes locales guardados: bd52ac4 (ficha/permisos) y 8e6eec0 (móvil/capturas). Sin importación, selección en gestiones, migración real ni aprobación nativa. |
| M8 | **Reglas de alertas**: candidato propuesto en reemplazo del CRUD libre de grupos. | **PROVISIONAL**: requiere confirmación de arquitectura y producto; no se afirma aprobación individual expresa. |

M8 parte de los criterios hoy definidos en código para solicitudes: vencida, por vencer desde hoy
hasta siete días, en plazo y realizada sin alerta. Se propone estudiar reglas configurables; las
alertas generadas son resultados, no un catálogo de alertas editadas manualmente. Referencia:
[seguimiento](../../agenda/seguimiento.py) y [Tubo](../tubo-seguimiento.md).

Los grupos y permisos de Django son un requisito transversal. Se implementaron grupos fijos por
perfil, sincronizados al guardar el rol, sin asignación libre de grupos o permisos individuales en
los formularios. Los permisos se comprueban junto con los controles previos de rol y alcance;
no conceden acceso a otras delegaciones ni elevan autoridad por banderas técnicas. No se necesita
un CRUD libre y completo de grupos para alcanzar ocho mantenedores. Ver [uso y límites](../grupos-permisos.md).

## Transacciones operacionales propuestas

| ID | Flujo y situación | Alcance y pendientes |
| --- | --- | --- |
| T1 | **Registro y validación de actividades**: existen registro, evidencia, revisión y decisión de elegibilidad. | Intervienen funcionario, ítem, actividad, evidencia y revisor; conservar las reglas de puntuación y permisos. |
| T2 | **Gestión de solicitudes futuras**: existen creación, responsable, avances, foto, revisión y conversión a actividad. | La conversión no consume nuevamente cupo por la misma gestión. |
| T3 | **Registro de ausencias**: R6 pendiente. | Ajuste de metas solo manual; resolver P3 sobre ausencia individual y meta compartida por cargo antes del diseño. |
| T4 | **Registro de felicitaciones y reclamos**: R7 en implementación local. | Dos tipos por delegación, sin efecto en puntaje; respaldo adjunto diferido. [Alcance](../felicitaciones-reclamos.md). |

T1 y T2 son dos vías de entrada que pueden converger en una actividad; revisión, foto y asignación
no se cuentan como transacciones independientes. Agrupar guardados atómicos tampoco crea por sí
mismo una transacción operacional académica. La selección no implica que las cuatro estén entregadas.
Ver [requisitos R6, R7, R10 y P3](../requerimientos-octubre-2026.md),
[cupo diario](../cupo-diario.md) y [elegibilidad](../elegibilidad-puntaje.md).

## Antes de implementar

- [ ] Mapear aplicaciones, servicios, plantillas y límites del dominio; usar como punto de partida
      la [estructura documentada](../estructura-aplicaciones.md), sin darla por auditoría actual.
- [ ] Revisar modelos, relaciones, restricciones, migraciones y protecciones de claves foráneas.
- [ ] Analizar efectos de desactivación y preservación de metas e historial.
- [ ] Revisar roles, grupos, permisos y alcance por delegación o propietario.
- [ ] Resolver P3: alcance del ajuste por ausencia individual frente a metas compartidas por cargo.
- [ ] Diseñar organizaciones comunitarias y evaluar las reglas de alertas propuestas.
- [ ] Revisar la propuesta con el usuario y obtener autorización antes de implementar.

Esta ficha no realiza esa auditoría de estructura ni de base de datos. No se inspeccionó ni modificó
una base real para esta documentación. Como referencias de navegación, no como revisión completa:
[cuentas](../../cuentas/models.py), [organización](../../organizacion/models.py),
[indicadores](../../indicadores/models.py) y [actividades](../../actividades/models.py).

## Entregables y evidencia pendiente

Lista de trabajo adaptada de la rúbrica del PDF; no afirma que se haya reunido evidencia:

- [ ] Aplicación operacional con el alcance acordado y validado.
- [ ] Código fuente actualizado, README, `.gitignore` e historial de commits en GitHub;
      no se publica nada en esta etapa.
- [ ] Informe técnico PDF o Word: objetivo, problema, funcionalidades, roles, permisos,
      autenticación, diagrama entidad-relación, capturas de tablas e interfaz, EC2, GitHub,
      y prompts, respuestas y aplicación de inteligencia artificial.
- [ ] Evidencia de EC2 en funcionamiento y prueba real de correo de restablecimiento.

Como antecedente de una ejecución anterior, **99 pruebas focalizadas pasaron en 7,512 s**:
abarcaron autenticación, permisos, restablecimiento, inicio, usuarios, organización e integración
de actividades. No representan la suite completa ni prueba específica de ítems, navegador,
SMTP o AWS. No se ejecutaron pruebas funcionales para esta ficha documental.

## Primera unidad: Delegaciones y Cargos

- Búsqueda y estado combinados, conservación de filtros y acción **Limpiar**.
- Total de funcionarios por delegación corregido: incluye activos e inactivos y excluye otros roles.
- 17 pruebas focalizadas aprobadas; `manage.py check` sin problemas. RED y GREEN observados.
- Suite completa: 718 pruebas, cuatro fallos de codificación Windows en dos métodos existentes.
  La repetición de esos métodos y las seis pruebas nuevas con `PYTHONUTF8=1` aprobó (8 pruebas).
  La ejecución global posterior de la segunda unidad aprobó las 720 pruebas con UTF-8,
  incluidos los cambios de esta unidad y los métodos inicialmente afectados.
- Navegador real sobre datos ficticios en SQLite en memoria, sin modificar la base compartida.
- Capturas y límites de verificación en [evidencia de catálogos](evidencias/catalogos.md).
- Sin cambios de modelos, migraciones, permisos, despliegue o dependencias.
- El usuario informa que usa phpMyAdmin en EC2 para consultar tablas; no se verificó ni modificó ese entorno.

## Segunda unidad: Ítems y Metas

- Verificado el mantenedor de Ítems: alta, búsqueda, edición, desactivación y reactivación en navegador aislado.
- Corregida la vista de Metas para incluir pesos históricos de ítems inactivos en la suma del 100 %.
- 27 pruebas del módulo aprobadas y `manage.py check` sin problemas; RED y GREEN observados.
- Suite completa con UTF-8: **720 pruebas aprobadas en 258,097 s, salida 0** sobre SQLite efímero.
- Navegador: guardado 80 % activo + 20 % inactivo y rechazo 100 % + 20 % sin alterar lo guardado.
- Evidencias y resultado de suite en [segunda unidad](evidencias/items-metas.md).
- Sin cambios de esquema, servicios compartidos, permisos ni fórmula; no se desarrollaron operaciones nuevas de Metas.
- Autorización de continuidad del usuario: «dale sigue».

## Registro breve de decisión

Solicitud actual, textual:

> bien quiero q documentes la selecion de los mantenedores y transaccion, para despues aplicar su implementacion, ya que igual quiero revisar bien la estructura del proyecto y base de datos.

Decisiones del usuario, textuales:

> el elminar dejemoslo como desactivar a menos q la logica del negocio lo requiera, la pauta es una refencia no es exacta al proyecto q tenemos, explicame lo de completar delegaciones, cargos e items.

> lo que si debemos cumplir son los entregables, lo ideal es tener el numero de mantenedores y transacciones, definamos los mantenedores

Autorización posterior, textual:

> en el EC2 estamos usando phpmyadmin igual para ver las tablas. dale comienza con ODD la primera parte

La primera unidad se interpretó y anunció como completar Delegaciones y Cargos. El diagnóstico
estático de arquitectura ya se presentó; no se inspeccionó la base real. M8 continúa provisional.
No se autorizó publicar, desplegar ni modificar EC2 o datos compartidos.
