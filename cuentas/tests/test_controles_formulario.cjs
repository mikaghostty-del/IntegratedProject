const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');

const RUTA_SCRIPT = path.join(__dirname, '../../agenda/static/agenda/controles-formulario.js');

function crearNodo(tag) {
  return {
    tag,
    hijos: [],
    atributos: {},
    className: '',
    textContent: '',
    type: undefined,
    contenido: '',
    padre: null,
    get innerHTML() { return this.contenido; },
    set innerHTML(valor) { this.contenido = valor; },
    get parentNode() { return this.padre; },
    set parentNode(nodo) { this.padre = nodo; },
    setAttribute(nombre, valor) { this.atributos[nombre] = valor; },
    addEventListener(evento, manejador) { this[`on${evento}`] = manejador; },
    click() { this.onclick(); },
    appendChild(hijo) {
      if (hijo) {
        if (hijo.padre) hijo.padre.hijos.splice(hijo.padre.hijos.indexOf(hijo), 1);
        hijo.padre = this;
        this.hijos.push(hijo);
      }
      return hijo;
    },
    insertBefore(nuevo, referencia) {
      if (nuevo.padre) nuevo.padre.hijos.splice(nuevo.padre.hijos.indexOf(nuevo), 1);
      nuevo.padre = this;
      const posicion = this.hijos.indexOf(referencia);
      this.hijos.splice(posicion < 0 ? this.hijos.length : posicion, 0, nuevo);
      return nuevo;
    },
    after(hermano) {
      const padre = this.padre;
      if (!padre) return;
      padre.insertBefore(hermano, padre.hijos[padre.hijos.indexOf(this) + 1] || null);
    },
  };
}

function ejecutar(campos, opciones) {
  const script = fs.readFileSync(RUTA_SCRIPT, 'utf8');
  vm.runInNewContext(script, { document: {
    querySelectorAll: selector => selector === 'input[type="password"]' ? campos : opciones,
    createElement: tag => crearNodo(tag),
  } });
}

// Reproduce un campo de contraseña de Django con su ayuda posterior.
function preparar(id, etiqueta) {
  const formulario = crearNodo('div');
  const campo = crearNodo('input');
  campo.id = id;
  campo.type = 'password';
  campo.value = 'valor de prueba';
  campo.labels = etiqueta ? [{ textContent: etiqueta }] : [];
  const ayuda = crearNodo('p');
  formulario.appendChild(campo);
  formulario.appendChild(ayuda);
  return { formulario, campo, ayuda };
}

test('acopla un boton de icono compacto al costado del campo, oculto por defecto', () => {
  const { formulario, campo } = preparar('primero');
  ejecutar([campo], []);

  const envoltorio = formulario.hijos[0];
  const boton = envoltorio.hijos?.[1];
  assert.equal(envoltorio.tag, 'span');
  assert.equal(envoltorio.className, 'sgr-campo-clave');
  assert.equal(campo.padre, envoltorio, 'el campo queda dentro del contenedor flex');
  assert.equal(formulario.hijos.length, 2, 'el contenedor reemplaza al campo');
  assert.equal(boton?.tag, 'button');
  assert.equal(boton.className, 'sgr-visibilidad-clave');
  assert.equal(boton.type, 'button');
  assert.equal(boton.textContent, '', 'el boton solo muestra un simbolo, sin texto');
  assert.match(boton.contenido, /<svg[^>]*data-icono="ojo"/);
  assert.match(boton.contenido, /aria-hidden="true"/);
  assert.match(boton.contenido, /focusable="false"/);
  assert.equal(campo.type, 'password', 'arranca oculto');
  assert.equal(boton.atributos['aria-controls'], 'primero');
  assert.equal(boton.atributos['aria-label'], 'Mostrar contraseña');
});

test('alterna icono y etiqueta accesible de cada campo de forma independiente', () => {
  const uno = preparar('uno', 'Contraseña: ');
  const dos = preparar('dos');
  ejecutar([uno.campo, dos.campo], []);

  const botonUno = uno.formulario.hijos[0].hijos[1];
  const botonDos = dos.formulario.hijos[0].hijos[1];
  assert.equal(botonUno.atributos['aria-label'], 'Mostrar contraseña: Contraseña');

  botonUno.click();
  assert.equal(uno.campo.type, 'text');
  assert.match(botonUno.contenido, /<svg[^>]*data-icono="ojo-tachado"/);
  assert.equal(botonUno.atributos['aria-label'], 'Ocultar contraseña: Contraseña');
  assert.equal(botonDos.atributos['aria-label'], 'Mostrar contraseña');
  assert.equal(dos.campo.type, 'password', 'no revela el otro campo');
  assert.equal(uno.campo.value, 'valor de prueba');

  botonUno.click();
  assert.equal(uno.campo.type, 'password');
  assert.match(botonUno.contenido, /<svg[^>]*data-icono="ojo"/);
  assert.equal(botonUno.atributos['aria-label'], 'Mostrar contraseña: Contraseña');
});

test('conserva el valor del campo y los hermanos fuera del contenedor del icono', () => {
  const { formulario, campo, ayuda } = preparar('tercero');
  ejecutar([campo], []);

  const envoltorio = formulario.hijos[0];
  assert.equal(formulario.hijos.length, 2);
  assert.equal(ayuda.padre, formulario, 'la ayuda no se mete en el contenedor flex');
  assert.equal(envoltorio.hijos[0], campo);
  envoltorio.hijos[1].click();
  assert.equal(campo.value, 'valor de prueba');
  assert.equal(campo.id, 'tercero');
});

test('traduce solo el marcador vacío de Django, sin modificar su valor', () => {
  const vacia = { value: '', textContent: ' - Select an option - ' };
  const localizada = { value: '', textContent: 'Todas' };
  const real = { value: '1', textContent: '- Select an option -' };
  ejecutar([], [vacia, localizada, real]);
  assert.deepEqual(vacia, { value: '', textContent: 'Selecciona una opción' });
  assert.equal(localizada.textContent, 'Todas');
  assert.equal(real.textContent, '- Select an option -');
});
