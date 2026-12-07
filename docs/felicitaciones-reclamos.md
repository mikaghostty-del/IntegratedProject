# Felicitaciones y reclamos

El Delegado registra felicitaciones y reclamos de su delegación activa, indicando tipo, fecha, asunto, descripción, procedencia y el **funcionario** al que se asigna el registro. La delegación, el autor y la fecha de registro se asignan en el servidor. El funcionario debe ser un Funcionario activo de la delegación activa del Delegado; la asignación es explícita registro por registro, sin asignación automática ni masiva.

El registro no modifica actividades, evidencias, solicitudes ni cupos. El puntaje individual por funcionario se calcula al leer las páginas de cumplimiento sobre su propio resultado y nunca reescribe las asignaciones ni el resultado de otras personas.

## Felicitación y reclamo

- **Felicitación**: exige **respaldo formal** adjunto en PDF, JPG o PNG de hasta 5 MB (misma convención que las evidencias de actividades). El archivo se valida por contenido (firma del formato y, en imágenes, que Pillow la reconozca) y se guarda en almacenamiento privado con una clave sin datos personales (`felicitaciones/<identificador>.<extensión>`).
- **Reclamo**: registra **mala atención del funcionario**. No lleva respaldo adjunto y no lo envía la persona reclamante: lo registra el Delegado. Los puntos fijos del reclamo se derivan después, no los envía el cliente.

El respaldo se entrega solo por la vista autorizada `organizacion:felicitacion_reclamo_respaldo`, que exige sesión y aplica el mismo alcance de consulta del registro. Nunca se publica una URL de `MEDIA` ni se imprime la ruta almacenada en las páginas.

## Ítems fijos de felicitaciones y reclamos por período

Las dos metas son **ítems fijos por funcionario** —uno de felicitaciones y otro de reclamos— que usan el **mismo período** del sistema (`indicadores.Periodo`) que el resto de los ítems. Se fijan en la página `Ítems y Metas` para el funcionario y el período elegidos, en `indicadores.MetaReconocimientos`:

- **mínimo de felicitaciones** (1 o más, opcional);
- **máximo de reclamos deseados** (`0` es un valor válido, opcional).

Son metas de **cantidad**, no de puntaje: **sin ponderación propia**, sirven de referencia informativa y la regla de puntaje se aplica por registro con independencia de si la meta se alcanza. Guardar de nuevo la meta del mismo funcionario y período actualiza la misma fila; dejar ambos objetivos vacíos la elimina. Las pantallas de cumplimiento muestran la comparación explícita («0 de 2 felicitaciones (bajo el mínimo)», «1 de 0 reclamos (máximo excedido)») con los registros del **período seleccionado**.

Los conteos cuentan solo registros asignados que además cumplen la regla del puntaje: las felicitaciones exigen respaldo formal y los reclamos se cuentan tal como se registran. También se acotan a la **delegación vigente** del funcionario; tras un traslado, la meta sigue al funcionario pero no se muestran los conteos de su delegación anterior. Los registros históricos sin funcionario no suman a ningún conteo.

Las antiguas pantallas `Metas trimestrales` y `Fijar meta trimestral` y su tabla de configuración se retiraron: la migración `organizacion.0013_retiro_metas_trimestrales` elimina **solo** esa configuración heredada, sin tocar los registros, sus respaldos, los permisos, el ajuste +10/−30 ni las alertas. Sus rutas responden 404, sin redirecciones heredadas.

## Resultado individual en las pantallas de cumplimiento

La base de cada funcionario es su propio resultado: sus asignaciones del período y sus propias evidencias aprobadas, calculado por `agenda/cumplimiento.py`. No es una base compartida del cargo, así que dos compañeros del mismo cargo pueden partir de porcentajes distintos, y quien no tiene asignación propia aporta 0 % sin perder sus registros guardados. Sobre ese resultado propio, cada funcionario recibe su ajuste personal:

- cada **felicitación** asignada con respaldo formal suma **10 puntos**;
- cada **reclamo** asignado resta **30 puntos**;
- el resultado individual se acota a **[0, 120]**.

Las pantallas muestran las cifras con etiquetas explícitas para que la diferencia se entienda: «Base propia del funcionario», «Ajuste individual» y «Resultado individual (límite 0–120)», más el detalle de felicitaciones y reclamos del período. Aparece en `Mi cumplimiento`, en el detalle de funcionario del Delegado, en cada tarjeta del tablero del equipo y en la fila nominal del resumen de delegación (Coordinador y Administrador). En esa última tabla la columna «Cumplimiento del cargo» también muestra el resultado propio de cada persona y la columna «Resultado individual» agrega su base y su ajuste personales. Las tarjetas de cargo y de delegación son promedios de los resultados individuales, y los ponderadores de los ítems no cambian.

Los conteos del ajuste usan la fecha de cada registro dentro del período de reporte seleccionado y exigen que la delegación del registro coincida con la delegación informada: un funcionario trasladado no arrastra los registros de su delegación anterior. Los registros históricos sin funcionario y las felicitaciones sin respaldo formal no puntúan. Las metas solo comparan cantidades y nunca cambian la fórmula.

## Alerta de reclamos

El Delegado ve una alerta en la campana de avisos y en el listado de felicitaciones y reclamos cuando, en su delegación activa y para el **trimestre calendario actual**:

- un funcionario acumula **2 o más reclamos** en el mismo trimestre (concentración); o
- tiene reclamos en el trimestre actual y en el **inmediatamente anterior** (recurrencia, incluido Q4 → Q1).

La alerta identifica al funcionario y el motivo e indica «Informe a RRHH». No hay correo automático, no reemplaza los avisos de plazo y no amplía destinatarios: Funcionario, Coordinador y Administrador no la reciben.

## Permisos y alcance

- Delegado: registra en su delegación activa.
- Delegado y Funcionario: consultan los registros de su delegación activa.
- Administrador y Coordinador: consultan todas las delegaciones; no registran.
- Los dos ítems fijos de felicitaciones y reclamos se fijan por funcionario y período en la página `Ítems y Metas`, solo con el período abierto.
- No hay edición ni eliminación de registros, ni envío automático de correo.
- La lectura usa la capacidad `felicitaciones_lectura` y la escritura `felicitaciones_creacion`, además de la relectura de la identidad persistida y de la delegación activa.

## Registros históricos

Los registros anteriores a esta etapa se conservan tal como estaban: quedan **sin funcionario asignado** y **sin respaldo**, se muestran como «Sin funcionario asignado» y «Sin respaldo adjunto», y no se les inventa respaldo ni asignación. Tampoco suman a los conteos por funcionario porque no tienen destinatario.

## Instalación

La instalación requiere las migraciones `organizacion.0006_felicitacion_reclamo`, `organizacion.0010_felicitacion_reclamo_funcionario_metas`, `organizacion.0013_retiro_metas_trimestrales` y `cuentas.0005_permisos_felicitaciones_reclamos`; su aplicación a una base activa requiere autorización separada. `0013` es el retiro de la configuración trimestral: elimina esa tabla —y por tanto sus valores antiguos— y no modifica ninguna otra tabla.

Esta rama incorpora además la línea de personas, vigencias y RUT de la rama principal (`organizacion.0010_persona_asignaciondirectiva_registroauditoria` y `organizacion.0011_persona_rut_unico_mysql`). Las dos líneas salían de `organizacion.0009_personas_directiva`, así que el historial queda con una sola hoja gracias al nodo vacío `organizacion.0012_merge_persona_felicitaciones`, que solo declara ambas dependencias: no cambia el esquema ni los datos. Una base que ya migró cualquiera de las dos hojas aplica la otra y este nodo sin perder personas, asignaciones, RUT, registros R7, respaldos ni metas (comprobado por ambas rutas en `organizacion.tests.test_integracion_r7_main`).

## Comprobación

Con `PYTHONUTF8=1`, `PYTHONIOENCODING=utf-8`, `PYTHONDONTWRITEBYTECODE=1`, `DJANGO_DB_NAME=:memory:`, `DJANGO_DEBUG=1` y `DJANGO_MAIL_MODE=console`:

- `python manage.py test agenda.tests.test_reconocimientos_integracion`: resultado individual en Perfil, tablero y detalle, límites 0 y 120, compañero intacto, registros históricos y sin respaldo, alcance por período y delegación, traslado de funcionario y metas de referencia; también la alerta de reclamos en el listado R7.
- `python manage.py test cuentas.tests.test_alertas_reconocimientos`: campana del Delegado con concentración, recurrencia, Q4 → Q1, trimestres no consecutivos, alcance por delegación, otros roles y convivencia con los avisos de plazo.
- `python manage.py test organizacion.tests.test_felicitaciones_reclamos`: registros y respaldo formal privado, con su alcance por delegación.
- `python manage.py test organizacion.tests.test_integracion_r7_main`: una sola hoja de migraciones, actualización desde la hoja de personas/RUT y desde la hoja R7 sin pérdida de registros ni respaldos, retiro de la configuración trimestral y convivencia de las rutas de directiva con las rutas privadas de R7.
- `python manage.py test organizacion.tests.test_retiro_metas_trimestrales`: rutas trimestrales retiradas (404), modelo eliminado y migración que conserva registros, respaldos y permisos.
- `python manage.py test organizacion.tests.test_integracion_reconocimientos`: el listado ya no ofrece la pantalla trimestral y el recorrido personal conserva persona, búsqueda, página y período.

Las reglas puras y sus ejemplos están en [reglas de reconocimientos](reglas-reconocimientos.md).
