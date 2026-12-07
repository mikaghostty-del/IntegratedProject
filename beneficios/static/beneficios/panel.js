/* Panel lateral de detalle del listado de Beneficios (S1-S3).
 *
 * Mejora progresiva: cada fila conserva su enlace «Ver detalle» con la URL de
 * la ficha autorizada. Con JavaScript, el clic normal en cualquier parte de la
 * fila —o en su enlace— abre esa ficha en el panel lateral sin cambiar de
 * página ni perder filtros, página ni scroll, y un segundo clic en la misma
 * fila la cierra. El enlace sigue navegando si el clic es modificado (Ctrl,
 * Cmd, Mayús, Alt o botón secundario), si el script no carga o si la persona
 * venía seleccionando texto; y otro control dentro de la fila conserva su
 * propio clic. Al abrir o cerrar cambian los anchos: se reinicia el
 * desplazamiento horizontal obsoleto de la tabla y de la página sin tocar la
 * posición vertical ni el foco.
 *
 * Las reglas de acceso, alcance y CSRF no viven aquí: el servidor responde el
 * mismo contenido autorizado que la página de detalle, y esta capa solo decide
 * cómo mostrarlo. Un POST en vuelo bloquea cerrar, cambiar de fila y reenviar;
 * un resultado incierto no se repite nunca: se ofrece releer el estado con un
 * GET seguro. Los GET se cancelan y las respuestas viejas se descartan.
 *
 * Nada aquí deduce del código HTTP si la escritura ocurrió: con la redirección
 * seguida el estado recibido puede venir del GET posterior, y un formulario con
 * errores también llega con 200. Un aviso nunca afirma un guardado que el
 * servidor no confirmó, y la relectura del listado es neutra.
 */
(() => {
  const CABECERA = 'X-Beneficios-Panel';
  const MOVIMIENTO_REDUCIDO = Boolean(window.matchMedia
    && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

  const layout = document.querySelector('[data-beneficios-layout]');
  const panel = document.querySelector('[data-beneficios-panel]');
  if (!layout || !panel) return;
  const cuerpo = panel.querySelector('[data-beneficios-cuerpo]');
  const aviso = panel.querySelector('[data-beneficios-aviso]');
  const listado = document.querySelector('[data-beneficios-listado]');
  const kpis = document.querySelector('[data-beneficios-kpis]');
  const resultados = document.querySelector('[data-beneficios-resultados]');
  if (!cuerpo || !aviso || !listado) return;

  let generacion = 0;
  let controlDetalle = null;
  let abierto = false;
  let ocupado = false;
  let enlaceOrigen = null;
  let pkSeleccionado = null;
  let urlActual = '';
  let scrollGuardado = 0;

  const esClicModificado = (evento) => evento.button !== 0 || evento.metaKey
    || evento.ctrlKey || evento.shiftKey || evento.altKey;

  /* Controles que pueden vivir dentro de una fila: la fila abre la ficha, pero
     nunca se apropia del clic de otro control ni del enlace de la ficha. */
  const CONTROLES_DE_FILA = 'a, button, input, select, textarea, label, summary,'
    + ' [role="button"], [contenteditable="true"]';

  /* Un clic que termina una selección de texto no abre ni cierra la ficha. */
  const haySeleccionDeTexto = (fila) => {
    const seleccion = window.getSelection ? window.getSelection() : null;
    if (!seleccion || seleccion.isCollapsed || !seleccion.rangeCount) return false;
    try {
      return seleccion.getRangeAt(0).intersectsNode(fila);
    } catch (error) {
      return true;
    }
  };

  const documentoDe = (texto) => new DOMParser().parseFromString(texto, 'text/html');
  const importar = (nodo) => document.importNode(nodo, true);
  const hijosDe = (nodo) => Array.from(nodo.childNodes).map(importar);

  /* Una parcial es el contenido autorizado sin la página completa alrededor:
     así un 403 de sesión o un login nunca se insertan como si fueran la ficha. */
  const esParcial = (documento) => Boolean(
    documento.querySelector('[data-beneficios-detalle]')
    && !documento.querySelector('main.page'));

  const mostrarAviso = (texto, { tono = '', accion = null } = {}) => {
    aviso.replaceChildren(document.createTextNode(texto));
    if (accion) {
      const control = document.createElement(accion.href ? 'a' : 'button');
      if (accion.href) {
        control.href = accion.href;
      } else {
        control.type = 'button';
      }
      control.className = 'btn sec';
      control.textContent = accion.etiqueta;
      if (accion.alPulsar) control.addEventListener('click', accion.alPulsar);
      aviso.appendChild(document.createTextNode(' '));
      aviso.appendChild(control);
    }
    if (tono) {
      aviso.dataset.tono = tono;
    } else {
      delete aviso.dataset.tono;
    }
    aviso.hidden = !texto;
  };

  /* El detalle anterior deja de existir de inmediato: ni al cerrar ni al
     cambiar de fila queda contenido sensible en el documento. */
  const limpiarContenido = () => {
    cuerpo.replaceChildren();
    panel.removeAttribute('aria-busy');
  };

  const filaDe = (nodo) => nodo && nodo.closest('[data-beneficios-fila]');

  const pkDe = (nodo) => {
    const fila = filaDe(nodo);
    return fila ? fila.dataset.beneficiosFila : null;
  };

  /* Marca la fila elegida dentro del listado vigente. Se resuelve por el pk, no
     por el elemento, porque el HTML del listado se reemplaza al refrescar. */
  const marcarFila = () => {
    listado.querySelectorAll('[data-beneficios-fila]').forEach((fila) => {
      const elegida = Boolean(pkSeleccionado)
        && fila.dataset.beneficiosFila === String(pkSeleccionado);
      fila.classList.toggle('beneficios-fila-activa', elegida);
      if (elegida) {
        fila.setAttribute('aria-current', 'true');
      } else {
        fila.removeAttribute('aria-current');
      }
    });
    listado.querySelectorAll('[data-beneficios-enlace]').forEach((enlace) => {
      enlace.setAttribute('aria-controls', 'beneficios-detalle-panel');
      enlace.setAttribute('aria-expanded',
        String(Boolean(pkSeleccionado) && pkDe(enlace) === String(pkSeleccionado)));
    });
    const actual = pkSeleccionado
      ? listado.querySelector(`[data-beneficios-fila="${pkSeleccionado}"] [data-beneficios-enlace]`)
      : null;
    if (actual) enlaceOrigen = actual;
  };

  /* Abrir o cerrar el panel cambia los anchos del listado. El desplazamiento
     horizontal que había quedado —en la página o dentro de la tabla— deja de
     corresponder a la maqueta nueva, así que se reinicia solo ese eje: la
     posición vertical y el foco se conservan. */
  const reiniciarHorizontal = () => {
    layout.querySelectorAll('.tw').forEach((contenedor) => {
      if (contenedor.scrollLeft !== 0) contenedor.scrollLeft = 0;
    });
    if (window.scrollX !== 0) {
      window.scrollTo({ top: window.scrollY, left: 0, behavior: 'auto' });
    }
  };

  const abrirPanel = () => {
    panel.hidden = false;
    layout.dataset.panelAbierto = 'true';
    abierto = true;
    reiniciarHorizontal();
  };

  const devolverFoco = () => {
    const destino = enlaceOrigen && document.contains(enlaceOrigen)
      ? enlaceOrigen
      : listado.querySelector('[data-beneficios-enlace]');
    if (destino) destino.focus();
  };

  const cerrarPanel = (conFoco) => {
    if (ocupado) {
      mostrarAviso('Espera a que termine la acción en curso para cerrar la ficha.');
      return;
    }
    generacion += 1;
    if (controlDetalle) {
      controlDetalle.abort();
      controlDetalle = null;
    }
    limpiarContenido();
    mostrarAviso('');
    pkSeleccionado = null;
    marcarFila();
    panel.hidden = true;
    delete layout.dataset.panelAbierto;
    abierto = false;
    reiniciarHorizontal();
    window.scrollTo({ top: scrollGuardado, left: 0, behavior: 'auto' });
    if (conFoco) devolverFoco();
    enlaceOrigen = null;
    urlActual = '';
  };

  /* La generación identifica la ficha abierta: cerrar y elegir otra fila la
     incrementan. Cada respuesta —detalle o listado— se comprueba antes y
     después de toda espera, y una respuesta vieja no toca el DOM ni los
     avisos de la ficha vigente. */
  const vigente = (miGeneracion) => miGeneracion === generacion && abierto;

  /* Insertar contenido solo si la petición que lo trajo sigue vigente. */
  const insertarDetalle = (documento, miGeneracion) => {
    if (!vigente(miGeneracion)) return false;
    cuerpo.replaceChildren(...hijosDe(documento.body));
    panel.removeAttribute('aria-busy');
    mostrarAviso('');
    panel.focus({ preventScroll: true });
    panel.scrollIntoView({
      block: 'nearest',
      inline: 'nearest',
      behavior: MOVIMIENTO_REDUCIDO ? 'auto' : 'smooth',
    });
    return true;
  };

  const pedirDetalle = async (url, control) => {
    const respuesta = await fetch(url, {
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { [CABECERA]: '1' },
      signal: control.signal,
    });
    if (!respuesta.ok) throw new Error(`estado ${respuesta.status}`);
    const documento = documentoDe(await respuesta.text());
    if (!esParcial(documento)) throw new Error('respuesta inesperada');
    return documento;
  };

  /* Lista y cifras se releen con la URL actual, que conserva filtros y página:
     la acción se refleja sin recargar la pantalla ni navegar. La relectura puede
     llegar tarde —la persona cerró o eligió otra fila, o el último POST devolvió
     errores de formulario—, así que se comprueba la generación antes de pedirla,
     después de cada espera y antes de reemplazar el DOM o mostrar un aviso. El
     aviso de fallo es neutro: no afirma que algo se guardó ni que se revirtió. */
  const refrescarListado = async (miGeneracion) => {
    if (!vigente(miGeneracion)) return;
    try {
      const respuesta = await fetch(window.location.href, {
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { [CABECERA]: '1' },
      });
      if (!vigente(miGeneracion)) return;
      if (!respuesta.ok) throw new Error(`estado ${respuesta.status}`);
      const documento = documentoDe(await respuesta.text());
      if (!vigente(miGeneracion)) return;
      const nuevoListado = documento.querySelector('[data-beneficios-listado]');
      const nuevasKpis = documento.querySelector('[data-beneficios-kpis]');
      if (!nuevoListado || !nuevasKpis) throw new Error('listado inesperado');
      listado.replaceChildren(...hijosDe(nuevoListado));
      if (kpis) kpis.replaceChildren(...hijosDe(nuevasKpis));
      const nuevosResultados = documento.querySelector('[data-beneficios-resultados]');
      if (resultados && nuevosResultados) {
        resultados.replaceChildren(...hijosDe(nuevosResultados));
      }
      marcarFila();
    } catch (error) {
      if (!vigente(miGeneracion)) return;
      mostrarAviso(
        'No se pudo actualizar la lista: puede mostrar datos anteriores. '
        + 'Recarga la página para verla al día.',
        { tono: 'error' },
      );
    }
  };

  const abrirDetalle = async (enlace) => {
    const url = enlace.getAttribute('href');
    if (!url || ocupado) return;
    generacion += 1;
    const miGeneracion = generacion;
    if (controlDetalle) controlDetalle.abort();
    controlDetalle = new AbortController();
    const control = controlDetalle;

    if (!abierto) scrollGuardado = window.scrollY;
    enlaceOrigen = enlace;
    pkSeleccionado = pkDe(enlace);
    urlActual = url;
    limpiarContenido();
    abrirPanel();
    marcarFila();
    panel.setAttribute('aria-busy', 'true');
    mostrarAviso('Cargando la ficha autorizada…');

    try {
      const documento = await pedirDetalle(url, control);
      insertarDetalle(documento, miGeneracion);
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (!vigente(miGeneracion)) return;
      limpiarContenido();
      mostrarAviso(
        'No se pudo abrir la ficha autorizada en el panel. El enlace de la fila '
        + 'sigue llevando a la ficha completa.',
        { tono: 'error', accion: { etiqueta: 'Abrir la ficha completa', href: url } },
      );
    } finally {
      if (vigente(miGeneracion)) {
        controlDetalle = null;
        panel.removeAttribute('aria-busy');
      }
    }
  };

  /* GET seguro del detalle ya abierto: se usa tras un resultado incierto y
     nunca reemplaza al POST, que no se repite automáticamente. */
  const releerEstado = async () => {
    if (!urlActual || ocupado) return;
    generacion += 1;
    const miGeneracion = generacion;
    if (controlDetalle) controlDetalle.abort();
    controlDetalle = new AbortController();
    const control = controlDetalle;
    panel.setAttribute('aria-busy', 'true');
    mostrarAviso('Releyendo el estado guardado…');
    try {
      const documento = await pedirDetalle(urlActual, control);
      insertarDetalle(documento, miGeneracion);
      await refrescarListado(miGeneracion);
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (!vigente(miGeneracion)) return;
      mostrarAviso(
        'No se pudo releer la ficha. El último estado conocido puede estar '
        + 'desactualizado: abre la ficha completa para confirmarlo.',
        { tono: 'error', accion: { etiqueta: 'Abrir la ficha completa', href: urlActual } },
      );
    } finally {
      if (vigente(miGeneracion)) {
        controlDetalle = null;
        panel.removeAttribute('aria-busy');
      }
    }
  };

  const enviarFormulario = async (formulario) => {
    if (ocupado) return;
    const accion = formulario.getAttribute('action') || window.location.href;
    let destino;
    try {
      destino = new URL(accion, window.location.href);
    } catch (error) {
      return;
    }
    if (destino.origin !== window.location.origin) return;

    ocupado = true;
    panel.setAttribute('aria-busy', 'true');
    const botones = Array.from(
      formulario.querySelectorAll('button[type="submit"], input[type="submit"]'));
    botones.forEach((boton) => { boton.disabled = true; });
    mostrarAviso('Guardando la acción…');
    const miGeneracion = generacion;
    const datos = new FormData(formulario);

    try {
      const respuesta = await fetch(destino.href, {
        method: 'POST',
        body: datos,
        credentials: 'same-origin',
        headers: { [CABECERA]: '1' },
        redirect: 'follow',
      });
      if (!vigente(miGeneracion)) return;
      if (!respuesta.ok) throw new Error(`estado ${respuesta.status}`);
      const documento = documentoDe(await respuesta.text());
      if (!vigente(miGeneracion)) return;
      if (esParcial(documento)) {
        // Parcial: éxito confirmado o errores de validación reales del servidor.
        insertarDetalle(documento, miGeneracion);
      } else {
        // La respuesta no es la parcial: el resultado del POST sigue sin
        // confirmarse. Se relee el detalle con un GET seguro, sin repetirlo.
        const control = new AbortController();
        controlDetalle = control;
        const releido = await pedirDetalle(urlActual, control);
        if (!vigente(miGeneracion)) return;
        insertarDetalle(releido, miGeneracion);
        mostrarAviso(
          'Se releyó la ficha desde el servidor: revisa el estado antes de '
          + 'repetir la acción.');
      }
      await refrescarListado(miGeneracion);
    } catch (error) {
      if (error && error.name === 'AbortError') return;
      if (!vigente(miGeneracion)) return;
      // Ni un 403 ni un 200 alcanzan para afirmar si la escritura ocurrió: con
      // la redirección seguida el estado recibido puede venir del GET posterior.
      mostrarAviso(
        'No se pudo confirmar el resultado de esta acción: el servidor rechazó '
        + 'una petición de esta secuencia y la escritura pudo haberse guardado '
        + 'igual. No la repitas: vuelve a leer el estado guardado y decide con '
        + 'ese dato.',
        { tono: 'error', accion: { etiqueta: 'Volver a leer el estado', alPulsar: releerEstado } },
      );
    } finally {
      // Liberar el bloqueo del POST siempre; el estado visual del panel solo se
      // toca si nadie lo reemplazó mientras tanto.
      ocupado = false;
      botones.forEach((boton) => { boton.disabled = false; });
      if (vigente(miGeneracion)) {
        controlDetalle = null;
        panel.removeAttribute('aria-busy');
      }
    }
  };

  layout.addEventListener('click', (evento) => {
    if (!(evento.target instanceof Element)) return;
    const cerrar = evento.target.closest('[data-beneficios-cerrar]');
    if (cerrar && panel.contains(cerrar)) {
      evento.preventDefault();
      cerrarPanel(true);
      return;
    }
    // El clic modificado y el botón secundario conservan la navegación nativa.
    if (esClicModificado(evento)) return;
    const fila = filaDe(evento.target);
    if (!fila) return;
    const enlace = evento.target.closest('[data-beneficios-enlace]');
    const control = evento.target.closest(CONTROLES_DE_FILA);
    // Otro control de la fila manda: no se abre ni se cierra la ficha.
    if (control && control !== enlace) return;
    if (haySeleccionDeTexto(fila)) return;
    const pkFila = fila.dataset.beneficiosFila;
    if (abierto && pkFila && pkFila === String(pkSeleccionado)) {
      evento.preventDefault();
      cerrarPanel(true);
      return;
    }
    const destino = enlace || fila.querySelector('[data-beneficios-enlace]');
    if (!destino) return;
    evento.preventDefault();
    abrirDetalle(destino);
  });

  panel.addEventListener('submit', (evento) => {
    const formulario = evento.target;
    if (!(formulario instanceof HTMLFormElement) || !panel.contains(formulario)) return;
    if ((formulario.getAttribute('method') || 'get').toLowerCase() !== 'post') return;
    evento.preventDefault();
    enviarFormulario(formulario);
  });

  document.addEventListener('keydown', (evento) => {
    if (evento.key !== 'Escape' || !abierto) return;
    cerrarPanel(true);
  });

  marcarFila();
})();
