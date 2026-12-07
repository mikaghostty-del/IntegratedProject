# Componentes UI reutilizables

`agenda/ui-components.css` ofrece primitivas optativas basadas en los tokens existentes de `tema.css`. Cargarlo después de la base y antes de la composición de pantalla.

- `ui-panel`: superficie y borde de una sección.
- `ui-button` con `ui-button--primary`, `ui-button--positive` o `ui-button--text`: enlaces o botones con foco visible y área mínima de 44 px.
- `ui-field` y `ui-input`: campo con etiqueta y control; el select dentro de `ui-field` recibe la misma presentación. Asociar errores y ayudas en el HTML.
- `ui-radio-grid` y `ui-radio`: opciones nativas con selección y foco visibles.
- `ui-row`: enlace de selección; `aria-current` identifica la selección sin depender solo del color.
- `ui-status`: etiqueta textual de estado, sin significado semántico atribuido al color.
- `ui-drawer`, `ui-drawer__header` y `ui-drawer__content`: diálogo nativo lateral con contenido desplazable; proveer título accesible, cierre y alternativa sin JavaScript.
- `ui-timeline`: cronología legible que puede compartir contenido entre superficies.

Las primitivas no definen datos ni comportamiento. `revision.js` mejora enlaces con `data-drawer-trigger` para abrir el diálogo correspondiente y devolver el foco al cerrar; el enlace conserva su destino alternativo. Los mensajes siguen usando el include y `feedback.js` compartidos; las pantallas de revisión cargan además `revision.js` para traer al viewport mensajes existentes sin cambiar el foco.
