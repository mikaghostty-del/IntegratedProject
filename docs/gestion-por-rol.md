# Gestión de cuentas por rol

Coordinación administra delegaciones y cuentas de Delegado. Cada Delegado administra únicamente funcionarios de su propia delegación activa. Las bajas desactivan: no borran cuentas ni sus referencias históricas.

## Acceso y operaciones

| Rol | Navegación | Alcance | Operaciones |
| --- | --- | --- | --- |
| Administrador | Usuarios, Delegaciones, Cargos | Administración existente | Crear, listar, buscar, editar, activar y desactivar catálogos; rutas y protecciones existentes |
| Coordinador | Delegaciones | Todas las delegaciones | Crear, listar, buscar, editar nombre, activar y desactivar; nunca borrar |
| Coordinador | Delegados | Solo cuentas con rol Delegado, de cualquier delegación | Crear, listar, editar, activar y desactivar |
| Delegado | Funcionarios | Solo rol Funcionario de su delegación persistida y activa | Crear, listar, editar, activar y desactivar |
| Delegado | Asignaciones (Indicadores) | Funcionarios activos de su delegación activa | Ver y ajustar la cantidad exigida y la ponderación individual del período abierto |
| Administrador | Asignaciones (Indicadores) | La delegación activa que elija | Lo mismo, en cualquier delegación activa |
| Funcionario y Coordinador | Sin Asignaciones | Ninguno | Sin acceso: 403 |
| Funcionario | Sin gestión de cuentas | Ninguno | Sin acceso |

## Búsqueda de catálogos

En Delegaciones se busca por nombre; en Cargos, por nombre o descripción. La búsqueda ignora mayúsculas y espacios al inicio y al final. El estado permite ver activos, inactivos o todos; se combina con el texto mediante **Filtrar**. **Limpiar** vuelve al listado completo, que incluye inactivos. La tabla distingue una búsqueda sin coincidencias de un catálogo sin registros.

El total de funcionarios de cada delegación cuenta únicamente usuarios asignados con rol Funcionario, tanto activos como inactivos; no incluye otros roles. Activar y desactivar no elimina registros ni modifica esas asignaciones.

## Uso cotidiano

1. Abra **Delegados** o **Funcionarios** desde la navegación de su rol.
2. Busque por correo, nombres o apellidos. La lista incluye cuentas inactivas y páginas de 20 resultados.
3. Use **Crear cuenta** o **Editar**. Guarde para volver al listado.
4. Use **Desactivar** y confirme cuando una persona deje de operar. **Activar** permite reincorporarla sin perder su historial; sus sesiones antiguas no se recuperan.

Los formularios permiten correo, nombres, apellidos, cargo y contraseña. Coordinación puede además elegir la delegación de un Delegado. El rol está fijado por la ruta y no es editable. En Funcionarios la delegación la determina el servidor: no existe transferencia desde este flujo. El estado cambia exclusivamente mediante los botones y solicitudes POST con CSRF, no mediante GET ni controles en el formulario de edición.

La contraseña es obligatoria al crear y se valida con las reglas del sistema. En edición, dejar ambos campos vacíos conserva exactamente la contraseña actual; completarlos cambia la contraseña y revoca las sesiones anteriores. Nunca se muestran contraseñas guardadas.

## Asignaciones individuales

**Asignaciones individuales** (dentro de `indicadores:metas`, con `funcionario` y `periodo`) administra una persona por vez: el Delegado en su delegación activa y el Administrador en la delegación que elija. Muestra la cantidad exigida y la ponderación individual de cada ítem activo del cargo, mantiene fijos los pesos de los ítems inactivos y exige que el conjunto sume 100 %. El período abierto se elige como en **Ítems y Metas**; un período cerrado queda en solo lectura y rechaza guardados y copias. **Copiar plantilla del período** es aditivo e idempotente: crea solo las personas sin asignaciones propias y no sobrescribe ajustes. El detalle de reglas y de la API está en [asignaciones-individuales.md](asignaciones-individuales.md).

## Apariencia y acciones del listado

Funcionarios y Delegados comparten una presentación acotada a `.gestion-cuentas`, con estilos propios versionados que consumen los tokens crema, marfil y granate del tema claro y respetan los del oscuro. La búsqueda agrupa campo y acciones; la tabla conserva todas las columnas con desplazamiento horizontal propio en móvil, insignias Activa/Inactiva y paginación con el filtro vigente.

**Editar** es una acción secundaria. **Desactivar** usa borde y fondo suave de peligro, mientras **Activar** usa verde; ambos conservan sus etiquetas y nombres accesibles que identifican la cuenta. La confirmación compartida mantiene Cancelar, POST y CSRF, con botón final rojo para desactivar y verde para activar. No hay eliminación física.

El ajuste visual pasó 14 pruebas focalizadas y 296 pruebas de Cuentas/Organización y contratos visuales; EC2 sigue explícitamente excluido. En navegador se comprobaron ambos temas a 320 y 1280 px, celdas de tabla normales, botones de 44 px, ausencia de desbordamiento de página y Cancelar/Escape/retorno del foco. Se inspeccionaron capturas locales del listado en claro y del modal de desactivación. No se realizaron cambios de estado en la demo; el zoom de 200 % no se verificó en esta pasada.

## Protecciones y catálogos

- No hay botón ni ruta de eliminación física en los nuevos flujos. Las referencias de actividades y registros históricos conservan sus identificadores.
- Los cargos y delegaciones asignables deben estar activos. Una cuenta ya vinculada a un catálogo inactivo conserva ese vínculo durante una edición no relacionada; no puede asignarse de nuevo ese catálogo a otra cuenta.
- Un Delegado cuya delegación esté inactiva no puede administrar funcionarios hasta la reactivación del catálogo.
- No se admiten cambios de rol, privilegios técnicos, grupos, permisos ni estado activo mediante campos forjados. Las altas no obtienen privilegios técnicos.
- Las rutas de Usuarios y Cargos siguen siendo exclusivas del Administrador. Los objetos fuera del ámbito devuelven 404; un rol no autorizado recibe 403 y una sesión anónima vuelve al acceso.
- Las escrituras vuelven a leer actor y objetivo dentro de la transacción serializada existente. Los cambios concurrentes durante la edición se rechazan sin sobrescribir. La desactivación usa la revocación de sesiones existente.

## Cómo comprobarlo

Desde la raíz, use un intérprete del entorno virtual y una base efímera, nunca la base de demostración:

```sh
DJANGO_DB_NAME=:memory: DJANGO_DEBUG=1 python manage.py test cuentas.tests.test_gestion_acotada cuentas.tests.test_gestion_servicios organizacion.tests.test_gestion_coordinador cuentas.tests.test_crud_usuarios cuentas.tests.test_permisos cuentas.tests.test_revocacion cuentas.tests.test_asignaciones_inactivas organizacion.tests.test_integracion organizacion.tests.test_navegacion --verbosity 1
DJANGO_DB_NAME=:memory: DJANGO_DEBUG=1 python manage.py check
```

Verifique además en navegador los enlaces por rol, las etiquetas y errores del formulario, la confirmación de baja y la reactivación desde el listado. Los tests ejercen HTTP y la API de servicios para comprobar ámbitos, datos forjados e identidades obsoletas. No se requiere migración ni credenciales en la documentación.

### Evidencia del cambio de permisos

- 108 pruebas focalizadas y `manage.py check` aprobados; el padre repitió las 108 pruebas.
- 539 pruebas de regresión aprobadas, excluyendo explícitamente `cuentas.tests.test_config_ec2` por decisión del usuario. No se afirma que la suite completa del proyecto haya pasado.
- Verificación independiente de seguridad sin bloqueos: ámbitos, CSRF, contraseñas, sesiones, historia y ausencia de cambios ante solicitudes rechazadas. Los flujos administrativos existentes produjeron el mismo resultado observable en la comparación base/candidato.
- Navegador real: listados y formularios de Coordinador/Delegado, temas claro/oscuro, ausencia de desbordamiento de página a 320 y 1280 px, foco inicial en Cancelar, Escape y retorno al botón que abrió la confirmación.
- La comprobación del Delegado confirmó que todas las filas pertenecían a su propia delegación. Los formularios no expusieron campos de autoridad protegidos.
- No se ejecutaron altas, ediciones o cambios de estado sobre las cuentas de la demo durante la prueba de navegador; los logins y sus sesiones se usaron normalmente.
- En la comprobación inicial de permisos no hubo capturas porque la ventana estaba minimizada. Para el ajuste visual posterior de Funcionarios se restauró la ventana de la tarea y se inspeccionaron el listado en claro y su modal; esto no convierte en aprobadas las capturas que faltaron en la comprobación anterior.
