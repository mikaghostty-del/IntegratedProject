# Dónde modificar templates y estilos

Conservar las pantallas en su módulo y reutilizar la base común. Esta organización no cambia rutas, permisos ni funcionalidades.

## Templates

| Ubicación | Responsabilidad |
|---|---|
| `base.html` | Estructura general, carga de recursos, navegación por rol y mensajes. |
| `includes/` | Navegación y componentes compartidos entre módulos. |
| `cuentas/` | Acceso, usuarios y páginas de inicio de cada rol. |
| `agenda/` | Perfil, tableros, resumen de delegaciones y El Tubo. |
| `agenda/partials/` | Componentes de Agenda reutilizados por otras pantallas cuando corresponde. |
| `actividades/` | Registro, asignación, evidencia, validación e historial. |
| `organizacion/` | Delegaciones y cargos. |
| `indicadores/` | Pautas, metas, ítems y períodos. |

El inicio por rol de `cuentas/` y el tablero de `agenda/` son pantallas distintas. Antes de mover o retirar un template, comprobar sus referencias en vistas, herencia, includes y pruebas; nombres parecidos no demuestran duplicación.

## Error 404

Django muestra `404.html` automáticamente para páginas no encontradas cuando `DEBUG=False`. Con `DEBUG=True` se conserva intencionalmente la página técnica de Django; no es necesario cambiar la configuración para el desarrollo local.

## Estilos y scripts

Los recursos compartidos permanecen en `agenda/static/agenda/`, sin cambiar la configuración de archivos estáticos.

1. `base.css`: reglas generales extraídas de `base.html` (tipografía, navegación, formularios, tablas, paginación, selector de tema y feedback no modal).
2. `tema.css`: única fuente de las variables de paleta, incluidos valores predeterminados y temas claro y oscuro; se carga después de `base.css`.
3. `agenda.css`: primitivas compartidas cargadas desde `agenda/base_agenda.html`, `actividades/cambios.html` y `actividades/historial_actividad.html`. No es exclusivo de Agenda. Mantener una definición canónica por componente y conservar sus reglas adaptables; los ajustes de período y perfil permanecen al principio. La sección `.linea-tiempo` pertenece únicamente al historial de una actividad.

Los estilos particulares se cargan desde sus pantallas: `landing.css` (portada), `cuenta.css` (Mi cuenta), `metas.css` (metas por cargo), `tubo.css` (El Tubo) y `cuentas/static/cuentas/gestion.css` (gestión de usuarios).

`tema.js` maneja el selector de tema y `feedback.js` los avisos y confirmaciones compartidos. `includes/_mensajes.html` presenta los mensajes dentro del flujo de la página. El script inicial del `<head>` permanece en `base.html` para establecer la preferencia antes de cargar las hojas de estilo. Conservar las versiones de caché de los recursos de tema. Las páginas pueden añadir recursos mediante `extra_head` y `extra_scripts`.

Al cambiar estilos compartidos, conservar el orden de carga y comprobar los módulos consumidores. Evitar copiar reglas globales dentro de cada template; los estilos particulares de una pantalla deben mantener un alcance específico.

## Auditoría de referencias tras integrar `fix/templates`

Los siguientes archivos no tienen referencias entrantes estáticas en las vistas, herencia, includes, configuración o tags revisados:

| Candidato | Observación |
|---|---|
| `agenda/agenda_list.html` | Prototipo de compromisos con enlaces y tabla pendientes. |
| `agenda/compromiso_detail.html`, `agenda/compromiso_form.html` | Prototipos; no hay una ruta de compromisos activa en Agenda. |
| `indicadores/item_list.html`, `indicadores/item_form.html` | Mockups; las vistas activas utilizan `items_lista.html` e `items_form.html`. |
| `includes/_hero.html` | Solo se encontró su ejemplo de uso en un comentario, no un include ejecutable. |

Se conservan: la ausencia de referencias estáticas no descarta consumidores externos o carga dinámica. Antes de retirarlos, confirmar que no deban preservarse como referencias de trabajo.

No duplicar los componentes ya compartidos: `agenda/partials/cabecera.html`, `includes/_paginador.html` (también mediante el tag `paginador`) e `includes/_confirmar_desactivar.html`. Los formularios de Actividades, Organización e Indicadores no son intercambiables: sus campos, validaciones, archivos y restricciones históricas difieren.

## Verificación

Con el entorno del proyecto configurado y `DJANGO_DB_NAME=':memory:'`, ejecutar `python manage.py test agenda.tests.test_tema` desde la raíz del proyecto. Estas pruebas comprueban variables de tema, orden de las hojas de estilo, disponibilidad del CSS global y selector de tema. No sustituyen una revisión visual en navegador.
