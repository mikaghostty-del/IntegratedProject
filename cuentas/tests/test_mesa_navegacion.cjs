const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const vm = require('node:vm');

let activeElement = null;

function make(value = '', extra = {}) {
  const elemento = {
    value, hidden: false, textContent: '', attrs: {}, children: [], parentNode: null,
    intentosFoco: 0,
    classList: { add() {}, remove() {}, toggle() {} },
    addEventListener(name, fn) { this[name] = fn; },
    setAttribute(name, val) { this.attrs[name] = val; },
    removeAttribute(name) { delete this.attrs[name]; },
    appendChild(child) {
      const previo = child.parentNode;
      if (previo && previo.children) {
        const indice = previo.children.indexOf(child);
        if (indice >= 0) previo.children.splice(indice, 1);
      }
      child.parentNode = this;
      this.children.push(child);
      return child;
    },
    focus() {
      // El navegador descarta el foco de un nodo que todavía no es visible.
      this.intentosFoco += 1;
      if (this.enfocable && !this.enfocable()) return;
      activeElement = this;
    },
    ...extra,
  };
  return elemento;
}

function setup(storage, options = {}) {
  activeElement = null;
  const listeners = {};
  const clases = new Set();
  /* El cajón se abre de inmediato con la clase, pero su visibility la
     resuelve el navegador en el cuadro siguiente: los cuadros pendientes se
     ejecutan con `flush()`, igual que el primer recálculo de estilo. */
  const cuadros = [];
  let cajonVisible = false;
  const elementos = { 'navigation-mode': make('sidebar'), 'navigation-toggle': make(),
    'top-navigation': make(), 'delegado-sidebar': make(),
    'navigation-preference': make(), 'delegado-menu-btn': make(),
    'delegado-menu-cerrar': make('', { enfocable: () => cajonVisible }),
    'delegado-menu-capa': make(),
    'delegado-cuenta-movil': make() };
  const me = make();
  const perfil = make('', { tagName: 'A' });
  const salir = make('', { tagName: 'FORM' });
  me.appendChild(perfil);
  me.appendChild(salir);
  const body = { dataset: {}, classList: {
    add: nombre => clases.add(nombre),
    remove: nombre => clases.delete(nombre),
    toggle: (nombre, estado) => { if (estado) clases.add(nombre); else clases.delete(nombre); } } };
  const documento = { body, documentElement: { classList: { add() {} } },
    get activeElement() { return activeElement; },
    getElementById: id => elementos[id],
    querySelector: selector => {
      if (selector.endsWith('form')) return salir;
      if (selector.endsWith('.perfil')) return perfil;
      if (selector.endsWith('.me')) return me;
      return null;
    },
    addEventListener: (name, fn) => { listeners[name] = fn; } };
  const media = options.legacyMedia
    ? { matches: Boolean(options.mobile), listeners: [],
      addListener(fn) { this.listeners.push(fn); } }
    : { matches: Boolean(options.mobile),
      addEventListener(name, fn) { this[name] = fn; } };
  const window = { matchMedia: () => media,
    getComputedStyle: () => ({ visibility: cajonVisible ? 'visible' : 'hidden' }),
    requestAnimationFrame: fn => { cuadros.push(fn); return cuadros.length; } };
  vm.runInNewContext(readFileSync('agenda/static/agenda/delegado.js', 'utf8'),
    { document: documento, window, localStorage: storage });
  listeners.DOMContentLoaded();
  function flush(pasos = 3) {
    for (let i = 0; i < pasos; i += 1) {
      cajonVisible = clases.has('delegado-menu-abierto');
      cuadros.splice(0).forEach(fn => fn(i * 16));
    }
  }
  return { body, elements: elementos, clases, listeners, media, me, perfil, salir, flush };
}

function almacenamiento(valor) {
  return { getItem() { return valor; }, setItem() {} };
}

test('selector, rail y preferencias son presentación y toleran almacenamiento bloqueado', () => {
  const s = setup({ getItem() { throw Error(); }, setItem() { throw Error(); } });
  const mode = s.elements['navigation-mode'], toggle = s.elements['navigation-toggle'];
  assert.equal(s.body.dataset.navigation, 'sidebar');
  assert.equal(s.elements['top-navigation'].hidden, true);
  toggle.click();
  assert.equal(toggle.attrs['aria-expanded'], 'false');
  mode.value = 'both'; mode.change();
  assert.equal(s.elements['top-navigation'].hidden, false);
  assert.equal(s.body.dataset.navigation, 'both');
  mode.value = 'navbar'; mode.change();
  assert.equal(s.body.dataset.navigation, 'navbar');
  assert.equal(toggle.hidden, true);
});

test('recupera únicamente preferencias válidas', () => {
  const s = setup({ getItem() { return 'navbar'; }, setItem() {} });
  assert.equal(s.body.dataset.navigation, 'navbar');
  const bad = setup({ getItem() { return 'invalid'; }, setItem() {} });
  assert.equal(bad.body.dataset.navigation, 'sidebar');
});

test('menú móvil: aria-expanded honesto y foco devuelto al disparador', () => {
  const s = setup(almacenamiento(null), { mobile: true });
  const boton = s.elements['delegado-menu-btn'];
  assert.equal(boton.attrs['aria-expanded'], 'false');
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  boton.click();
  assert.equal(boton.attrs['aria-expanded'], 'true');
  assert.equal(s.clases.has('delegado-menu-abierto'), true);
  // El foco llega al cierre cuando el cajón ya es enfocable (cuadro siguiente).
  s.flush();
  assert.equal(activeElement, s.elements['delegado-menu-cerrar']);
  boton.click();
  assert.equal(boton.attrs['aria-expanded'], 'false');
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(activeElement, boton);
});

test('abrir el cajón no intenta enfocar mientras el cajón sigue invisible', () => {
  const s = setup(almacenamiento(null), { mobile: true });
  const boton = s.elements['delegado-menu-btn'];
  const cerrar = s.elements['delegado-menu-cerrar'];
  boton.focus();
  boton.click();
  assert.equal(boton.attrs['aria-expanded'], 'true');
  assert.equal(s.clases.has('delegado-menu-abierto'), true);
  // Enfocar un cajón con visibility:hidden lo descarta el navegador.
  assert.equal(cerrar.intentosFoco, 0);
  assert.equal(activeElement, boton);
  s.flush();
  assert.equal(cerrar.intentosFoco, 1);
  assert.equal(activeElement, cerrar);
  assert.equal(boton.attrs['aria-expanded'], 'true');
});

test('cerrar o cambiar de punto de corte cancela el foco diferido', () => {
  const porEscape = setup(almacenamiento(null), { mobile: true });
  const boton = porEscape.elements['delegado-menu-btn'];
  const cerrar = porEscape.elements['delegado-menu-cerrar'];
  boton.focus();
  boton.click();
  porEscape.listeners.keydown({ key: 'Escape', preventDefault() {} });
  assert.equal(activeElement, boton);
  porEscape.flush();
  assert.equal(cerrar.intentosFoco, 0);
  assert.equal(activeElement, boton);
  assert.equal(boton.attrs['aria-expanded'], 'false');

  const porCorte = setup(almacenamiento(null), { mobile: true });
  const botonCorte = porCorte.elements['delegado-menu-btn'];
  botonCorte.focus();
  botonCorte.click();
  porCorte.media.matches = false;
  porCorte.media.change();
  porCorte.flush();
  assert.equal(porCorte.clases.has('delegado-menu-abierto'), false);
  assert.equal(porCorte.elements['delegado-menu-cerrar'].intentosFoco, 0);
  assert.equal(activeElement, botonCorte);
});

test('el foco diferido no roba el foco que el usuario ya movió', () => {
  const s = setup(almacenamiento(null), { mobile: true });
  const boton = s.elements['delegado-menu-btn'];
  boton.focus();
  boton.click();
  s.perfil.focus();
  s.flush();
  assert.equal(activeElement, s.perfil);
  assert.equal(s.elements['delegado-menu-cerrar'].intentosFoco, 0);
});

test('Escape cierra el menú y devuelve el foco al disparador', () => {
  const s = setup(almacenamiento(null), { mobile: true });
  const boton = s.elements['delegado-menu-btn'];
  boton.click();
  let evitado = false;
  s.listeners.keydown({ key: 'Escape', preventDefault() { evitado = true; } });
  assert.equal(evitado, true);
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(boton.attrs['aria-expanded'], 'false');
  assert.equal(activeElement, boton);
  // Escape con el menú cerrado no roba el foco ni rompe la página.
  s.listeners.keydown({ key: 'Escape', preventDefault() {} });
  assert.equal(activeElement, boton);
});

test('capa y destinos del cajón cierran el menú', () => {
  const s = setup(almacenamiento(null), { mobile: true });
  const boton = s.elements['delegado-menu-btn'];
  boton.click();
  const enlace = { closest: selector => (selector === 'a' ? enlace : null) };
  s.elements['delegado-sidebar'].click({ target: enlace });
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(boton.attrs['aria-expanded'], 'false');
  boton.click();
  s.elements['delegado-menu-capa'].click();
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(activeElement, boton);
});

test('sólo en móvil perfil y salida pasan al cajón y vuelven al escritorio', () => {
  const s = setup(almacenamiento(null), { mobile: false });
  assert.equal(s.perfil.parentNode, s.me);
  assert.equal(s.salir.parentNode, s.me);
  s.media.matches = true;
  s.media.change();
  assert.equal(s.perfil.parentNode, s.elements['delegado-cuenta-movil']);
  assert.equal(s.salir.parentNode, s.elements['delegado-cuenta-movil']);
  s.elements['delegado-menu-btn'].click();
  assert.equal(s.clases.has('delegado-menu-abierto'), true);
  s.media.matches = false;
  s.media.change();
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(s.perfil.parentNode, s.me);
  assert.equal(s.salir.parentNode, s.me);
});

test('en escritorio el disparador móvil no abre el cajón', () => {
  const s = setup(almacenamiento('rail'), { mobile: false });
  assert.equal(s.body.dataset.navigation, 'rail');
  s.elements['delegado-menu-btn'].click();
  s.elements['delegado-menu-capa'].click();
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(s.elements['delegado-menu-btn'].attrs['aria-expanded'], 'false');
});

test('MediaQueryList legacy con addListener reubica la cuenta al cambiar de tamaño', () => {
  const s = setup(almacenamiento(null), { mobile: false, legacyMedia: true });
  assert.equal(s.perfil.parentNode, s.me);
  assert.equal(s.media.listeners.length, 1);
  s.media.matches = true;
  s.media.listeners[0]();
  assert.equal(s.perfil.parentNode, s.elements['delegado-cuenta-movil']);
  assert.equal(s.salir.parentNode, s.elements['delegado-cuenta-movil']);
  s.elements['delegado-menu-btn'].click();
  s.media.matches = false;
  s.media.listeners[0]();
  assert.equal(s.clases.has('delegado-menu-abierto'), false);
  assert.equal(s.perfil.parentNode, s.me);
  assert.equal(s.salir.parentNode, s.me);
});
