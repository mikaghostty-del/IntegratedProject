(() => {
  const OJO = '<svg data-icono="ojo" class="sgr-icono-clave" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M2.25 12S6 5.75 12 5.75 21.75 12 21.75 12 18 18.25 12 18.25 2.25 12 2.25 12Z"/><circle cx="12" cy="12" r="2.75"/></svg>';
  const OJO_TACHADO = '<svg data-icono="ojo-tachado" class="sgr-icono-clave" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M2.25 12S6 5.75 12 5.75 21.75 12 21.75 12 18 18.25 12 18.25 2.25 12 2.25 12Z"/><circle cx="12" cy="12" r="2.75"/><path d="M4.5 19.5 19.5 4.5"/></svg>';

  for (const campo of document.querySelectorAll('input[type="password"]')) {
    const contenedor = document.createElement('span');
    contenedor.className = 'sgr-campo-clave';

    const boton = document.createElement('button');
    boton.type = 'button';
    boton.className = 'sgr-visibilidad-clave';
    if (campo.id) boton.setAttribute('aria-controls', campo.id);

    const etiqueta = campo.labels?.[0]?.textContent.trim().replace(/:$/, '');
    const actualizar = () => {
      const oculto = campo.type === 'password';
      const accion = oculto ? 'Mostrar contraseña' : 'Ocultar contraseña';
      boton.innerHTML = oculto ? OJO : OJO_TACHADO;
      boton.setAttribute('aria-label', etiqueta ? `${accion}: ${etiqueta}` : accion);
      boton.title = accion;
    };
    boton.addEventListener('click', () => {
      campo.type = campo.type === 'password' ? 'text' : 'password';
      actualizar();
    });
    actualizar();

    campo.parentNode.insertBefore(contenedor, campo);
    contenedor.appendChild(campo);
    contenedor.appendChild(boton);
  }

  for (const opcion of document.querySelectorAll('select option[value=""]')) {
    if (opcion.value === '' && opcion.textContent.trim() === '- Select an option -') {
      opcion.textContent = 'Selecciona una opción';
    }
  }

  // Asteriscos de campos obligatorios en todo el sistema
  for (const control of document.querySelectorAll('input:required, select:required, textarea:required')) {
    if (control.type === 'hidden' || control.type === 'checkbox' || control.type === 'radio') continue;
    let label = control.closest('label');
    if (!label && control.id) {
      label = document.querySelector(`label[for="${control.id}"]`);
    }
    if (!label) continue;
    if (label.querySelector('.req') || label.textContent.includes('*')) continue;

    const ast = document.createElement('span');
    ast.className = 'req';
    ast.setAttribute('aria-hidden', 'true');
    ast.textContent = ' *';

    // Insertar el asterisco junto al texto de la etiqueta
    const texto = Array.from(label.childNodes).find(n => n.nodeType === Node.TEXT_NODE && n.textContent.trim().length > 0);
    if (texto) {
      texto.after(ast);
    } else {
      label.insertBefore(ast, label.firstChild);
    }
  }
})();
