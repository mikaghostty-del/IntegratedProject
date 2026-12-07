# Guion de presentación — Proyecto Integrado

**Objetivo:** mostrar cómo SGR convierte una actividad municipal realizada en un resultado que se puede revisar y seguir por delegación.

## Antes de presentar

- Comprueba el acceso HTTPS a la [EC2 nueva](https://184.192.160.87/login/) desde la red que usarás para presentar. Como respaldo, [prepara la demo local](../../README.md#demo-local-en-un-clon-limpio-powershell) en una base nueva. Usa solo cuentas y datos ficticios.
- Elige un Funcionario y un Delegado de la misma delegación. Usa perfiles de navegador separados para cada rol o cierra sesión entre pasos.
- Prepara una imagen ficticia para la evidencia. Anota la descripción y el código de la actividad para encontrar el mismo registro en cada vista.

## Recorrido

| Rol | Qué mostrar | Qué debe verse |
| --- | --- | --- |
| Funcionario | Abre `/actividades/nueva/` en la misma instancia en la que iniciaste sesión. Elige un ítem asignado, registra la fecha de hoy, adjunta la evidencia y pulsa **Guardar e ingresar al Tubo**. El botón de registro de **Mis actividades** no publica en el Tubo. | El registro aparece en la lista del Funcionario, pendiente de revisión. |
| Delegado | En **El Tubo → Realizadas**, localiza la actividad de su delegación y aprueba la evidencia. Confirma el puntaje si la aplicación lo solicita por separado. | El registro cambia de pendiente a aprobado; la revisión de evidencia y la de puntaje son pasos distintos. |
| Administrador | Abre **El Tubo → Realizadas** y muestra el total de actividades aprobadas. Para que se note el cambio, anota el total antes de empezar. | Se ve el cambio en el agregado, no una ficha individual ni la foto protegida. |

Cierra con la trazabilidad del registro entre los tres roles, no con un repaso de todos los menús.

## Checklist de presentación

- [ ] Iniciar sesión como Funcionario, Delegado y Administrador con cuentas de prueba.
- [ ] Publicar una actividad con evidencia ficticia y anotar su código.
- [ ] Aprobar la evidencia como Delegado y confirmar que el total de aprobadas aumenta para el Administrador.
- [ ] En AWS, solicitar la recuperación de contraseña de una cuenta de prueba cuya bandeja controles. Confirmar que llega el correo y que el enlace apunta a la URL HTTPS de la EC2 nueva.
- [ ] Si AWS no está disponible, usar la demo local para el flujo de actividades. El modo `console` local no entrega correo a una bandeja de entrada.

## Evidencias y entrega

- **Correo en AWS, 3 de diciembre de 2026:** la prueba en la EC2 nueva (`184.192.160.87`) confirmó la autenticación con Gmail por SMTP/TLS. Tras aplicar el cambio, el operador confirmó que funcionaba. La evidencia previa de la instancia `54.83.57.24` corresponde a otro despliegue. Si se guarda una captura del ensayo, ocultar la dirección del destinatario y el enlace de recuperación, que contiene un token.

- [Mesa de revisión del Delegado](../mesa-delegado-revision.md) y [seguimiento en el Tubo](../tubo-seguimiento.md): referencias funcionales del recorrido.
- [Captura de la integración del Delegado](evidencias/integracion-delegado.png): evidencia de referencia; no reemplaza el ensayo de la versión que se presentará.
- El informe oficial de **Proyecto Integrado** se entrega por separado como PDF. `informe.md` en esta carpeta corresponde a **Programación Back End**, no a esta presentación.
