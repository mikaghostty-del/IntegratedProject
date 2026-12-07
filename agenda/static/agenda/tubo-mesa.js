/* Mejora progresiva: clona únicamente los campos autorizados por el servidor. */
(() => {
  'use strict';
  const panel = document.getElementById('tubo-ficha');
  if (!panel) return;
  const contenido = panel.querySelector('.tubo-ficha-contenido');
  const cerrar = document.getElementById('tubo-ficha-cerrar');
  const botones = Array.from(document.querySelectorAll('.agenda-tubo .tubo-select'));
  if (!contenido || !cerrar || !botones.length) return;
  /* Solo se amplía el área de clic del botón nativo: los descendientes
     interactivos de la fila conservan su comportamiento propio. */
  const interactivos = 'a, button, input, select, textarea, label, summary, details, form, [role="button"], [contenteditable="true"]';
  const filasConClic = new Set();
  /* El panel se vuelve enfocable sin agregar un control visible ni cambiar el
     marcado servido: así el foco del teclado puede entrar al resumen. */
  if (typeof panel.hasAttribute === 'function' && !panel.hasAttribute('tabindex')
    && typeof panel.setAttribute === 'function') {
    panel.setAttribute('tabindex', '-1');
  }
  /* Vista apilada: el mismo corte que la cuadrícula de tubo.css. */
  const APILADA = '(max-width: 1150px)';
  const HOLGURA = 12;
  let seleccion = null;

  /* La cabecera superior es fija solo para algunos roles: si no existe o no se
     puede medir, el resumen se alinea al borde superior del viewport. */
  function altoCabeceraFija() {
    if (typeof document.querySelector !== 'function') return 0;
    const cabecera = document.querySelector('.delegado-header');
    if (!cabecera || typeof cabecera.getBoundingClientRect !== 'function') return 0;
    const caja = cabecera.getBoundingClientRect();
    if (!caja || !Number.isFinite(caja.bottom) || caja.bottom <= 0) return 0;
    return Math.round(caja.bottom);
  }

  function vistaApilada() {
    if (typeof window.matchMedia !== 'function') return false;
    const consulta = window.matchMedia(APILADA);
    return Boolean(consulta && consulta.matches);
  }

  /* El panel compartido es enfocable (se lo marca arriba); si no se pudo
     marcar, el foco llega por su control de cierre. */
  function enfocarResumen() {
    const objetivo = typeof panel.hasAttribute === 'function' && panel.hasAttribute('tabindex') ? panel : cerrar;
    if (typeof objetivo.focus !== 'function') return;
    objetivo.focus({ preventScroll: true });
  }

  /* En la vista apilada el resumen queda debajo del listado: al abrirlo o
     cambiarlo se lleva su encabezado y sus primeras acciones justo bajo la
     cabecera fija real. En escritorio no se mueve la página ni el foco. */
  function revelarResumen(desdeTeclado) {
    if (!vistaApilada()) return;
    const alto = Number(window.innerHeight) || 0;
    if (!alto || typeof panel.getBoundingClientRect !== 'function') return;
    const caja = panel.getBoundingClientRect();
    if (!caja || !Number.isFinite(caja.top)) return;
    const limite = altoCabeceraFija() + HOLGURA;
    const fuera = caja.top < limite || caja.top > alto / 2;
    /* Desplazamiento inmediato ("auto"): no anima ni ignora preferencias de movimiento. */
    if (fuera && typeof window.scrollBy === 'function') {
      window.scrollBy({ top: Math.round(caja.top - limite), left: 0, behavior: 'auto' });
    }
    if (desdeTeclado) enfocarResumen();
  }

  function ocultar() {
    const anterior = seleccion;
    panel.hidden = true;
    seleccion = null;
    botones.forEach((boton) => {
      boton.setAttribute('aria-pressed', 'false');
      const fila = boton.closest('tr');
      if (fila) fila.classList.toggle('tubo-seleccionada', false);
    });
    if (anterior) anterior.focus();
  }

  function seleccionar(boton, desdeTeclado) {
    if (seleccion === boton) { ocultar(); return; }
    const ficha = document.getElementById(boton.dataset.ficha);
    if (!(ficha instanceof HTMLTemplateElement)) return;
    contenido.replaceChildren(ficha.content.cloneNode(true));
    seleccion = boton;
    panel.hidden = false;
    /* El panel puede conservar el desplazamiento de la ficha anterior. */
    panel.scrollTop = 0;
    botones.forEach((opcion) => {
      const activa = opcion === boton;
      opcion.setAttribute('aria-pressed', String(activa));
      const fila = opcion.closest('tr');
      if (fila) fila.classList.toggle('tubo-seleccionada', activa);
    });
    revelarResumen(Boolean(desdeTeclado));
  }

  function hayTextoElegido() {
    const eleccion = window.getSelection ? window.getSelection() : null;
    return Boolean(eleccion && String(eleccion).trim());
  }

  cerrar.addEventListener('click', ocultar);
  const escape = (evento) => {
    if (evento.key === 'Escape' && seleccion) { evento.preventDefault(); ocultar(); }
  };
  panel.addEventListener('keydown', escape);
  botones.forEach((boton) => {
    /* Un clic sin detalle llega del teclado (Enter/Espacio): el foco acompaña. */
    boton.addEventListener('click', (evento) => seleccionar(boton, Boolean(evento) && evento.detail === 0));
    boton.addEventListener('keydown', escape);
    boton.hidden = false;
    const titulo = boton.parentElement.querySelector('.tubo-titulo-sin-js');
    if (titulo) titulo.hidden = true;
    const fila = boton.closest('tr');
    if (!fila || filasConClic.has(fila) || !fila.closest('.seguimiento')) return;
    filasConClic.add(fila);
    fila.addEventListener('click', (evento) => {
      const destino = evento.target;
      if (destino && destino.closest && destino.closest(interactivos)) return;
      if (hayTextoElegido()) return;
      seleccionar(boton, false);
    });
  });
})();
