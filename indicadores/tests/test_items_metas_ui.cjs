const test = require('node:test');
const assert = require('node:assert/strict');
const { remember, restore } = require('../static/indicadores/items-metas.js');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const script = readFileSync(join(__dirname, '../static/indicadores/items-metas.js'), 'utf8');

// Explicit event and replacement fixtures for the controller, not a DOM parser.
function boundary() {
  const handlers = {}, dialogHandlers = {}, calls = [], queue = [];
  const document = { activeElement: null };
  const focus = element => { document.activeElement = element; };
  function opener() { return { dataset: { openPanel: '/edit/1' }, isConnected: true, focus() { focus(this); } }; }
  let button = opener();
  let confirmed = true;
  const state = { dataset: { stateUrl: '/deactivate/1', stateAction: 'desactivar', itemName: 'Uno' }, disabled: false };
  let inputs = [{ name: 'peso_1', value: '', focus() { focus(this); } }, { name: 'objetivo_1', value: '0', focus() { focus(this); } }];
  const workspace = {
    querySelectorAll: selector => selector === '[data-open-panel]' ? [button] : inputs,
    querySelector: () => ({ value: 'csrf' }),
    set innerHTML(value) {
      button.isConnected = false;
      button = opener();
      inputs = value === 'inactivo' ? [] : [{ name: 'peso_1', value: '10', focus() { focus(this); } }, { name: 'objetivo_1', value: '20', focus() { focus(this); } }];
      this.html = value;
    },
  };
  const dialog = {
    open: false,
    addEventListener: (name, fn) => { dialogHandlers[name] = fn; },
    showModal() { this.open = true; },
    close() { this.open = false; dialogHandlers.close(); },
  };
  const nameInput = { focus() { focus(this); } };
  const content = { innerHTML: '', querySelector: () => nameInput };
  const status = { textContent: '' };
  const page = {
    querySelector: selector => ({ '[data-workspace]': workspace, '[data-status]': status, '[data-panel]': dialog, '[data-panel-content]': content })[selector],
    addEventListener: (name, fn) => { handlers[name] = fn; },
  };
  document.querySelector = () => page;
  const location = { href: '/metas?cargo=1&periodo=2' };
  vm.runInNewContext(script, { document, location, FormData: class {}, fetch: (url, options) => { calls.push({ url, options }); return queue.shift(); }, confirm: () => confirmed });
  const click = element => handlers.click({ target: { closest: selector => selector === '[data-open-panel]' && element === button ? element : selector === '[data-cancel-panel]' && element === 'cancel' ? {} : selector === '[data-state-url]' && element === state ? state : null } });
  const form = { action: '/edit/1', querySelector: () => ({ disabled: false }), closest: selector => selector === '[data-item-form]' ? form : null };
  return { queue, calls, document, location, dialog, dialogHandlers, workspace, status, content, click, form, state, confirm: value => { confirmed = value; }, inputs: () => inputs, button: () => button,
    submit: () => dialogHandlers.submit({ target: form, preventDefault() {} }) };
}
const response = (status, text = '') => ({ ok: status >= 200 && status < 300, status, text: async () => text, json: async () => ({ ok: true }) });
function deferred() { let resolve; const promise = new Promise(r => { resolve = r; }); return { promise, resolve }; }

test('al guardar se enfoca el abridor reemplazado y conserva borradores vacío y cero', async () => {
  const view = boundary();
  view.queue.push(Promise.resolve(response(200, 'panel')));
  await view.click(view.button());
  const old = view.button();
  view.queue.push(Promise.resolve(response(200)), Promise.resolve(response(200, 'tabla')));
  await view.submit();
  assert.equal(view.dialog.open, false);
  assert.equal(old.isConnected, false);
  assert.equal(view.document.activeElement, view.button());
  assert.deepEqual(view.inputs().map(field => field.value), ['', '0']);
});

test('cancelar y Escape cierran sin perder los borradores y devuelven foco', async () => {
  const view = boundary();
  for (const escape of [false, true]) {
    view.queue.push(Promise.resolve(response(200, 'panel')));
    await view.click(view.button());
    if (escape) {
      let prevented = false;
      view.dialogHandlers.cancel({ preventDefault() { prevented = true; } });
      assert.equal(prevented, false);
      view.dialog.close();
    } else await view.click('cancel');
    assert.equal(view.dialog.open, false);
    assert.equal(view.document.activeElement, view.button());
    assert.deepEqual(view.inputs().map(field => field.value), ['', '0']);
  }
});

test('una actualización pendiente conserva la edición viva sin guardar metas', async () => {
  const view = boundary();
  view.queue.push(Promise.resolve(response(200, 'panel')));
  await view.click(view.button());
  const wait = deferred();
  view.queue.push(Promise.resolve(response(200)), wait.promise);
  const operation = view.submit();
  await new Promise(resolve => setImmediate(resolve));
  view.inputs()[0].value = '73';
  wait.resolve(response(200, 'tabla'));
  await operation;
  assert.equal(view.inputs()[0].value, '73');
  assert.equal(view.location.href, '/metas?cargo=1&periodo=2');
  assert.deepEqual(view.calls.map(call => [call.url, call.options.method || 'GET']), [['/edit/1', 'GET'], ['/edit/1', 'POST'], ['/metas?cargo=1&periodo=2', 'GET']]);
});

test('confirmar estado conserva borrador ausente al reactivar; cancelar no muta', async () => {
  const view = boundary();
  view.inputs()[0].value = '27';
  view.confirm(false);
  await view.click(view.state);
  assert.equal(view.calls.length, 0);
  assert.equal(view.inputs()[0].value, '27');
  view.confirm(true);
  view.queue.push(Promise.resolve(response(200)), Promise.resolve(response(200, 'inactivo')));
  await view.click(view.state);
  assert.equal(view.workspace.html, 'inactivo');
  assert.equal(view.inputs().length, 0);
  view.state.dataset.stateUrl = '/activate/1';
  view.state.dataset.stateAction = 'activar';
  view.queue.push(Promise.resolve(response(200)), Promise.resolve(response(200, 'activo')));
  await view.click(view.state);
  assert.deepEqual(view.inputs().map(field => field.value), ['27', '0']);
  assert.deepEqual(view.calls.map(call => call.url), ['/deactivate/1', '/metas?cargo=1&periodo=2', '/activate/1', '/metas?cargo=1&periodo=2']);
});

test('un envío pendiente impide cancelar o enviar dos veces', async () => {
  const view = boundary();
  view.queue.push(Promise.resolve(response(200, 'panel')));
  await view.click(view.button());
  const wait = deferred();
  view.queue.push(wait.promise, Promise.resolve(response(200, 'tabla')));
  const first = view.submit();
  await view.submit();
  await view.click('cancel');
  let prevented = false;
  view.dialogHandlers.cancel({ preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.equal(view.dialog.open, true);
  assert.equal(view.calls.filter(call => call.options.method === 'POST').length, 1);
  wait.resolve(response(200));
  await first;
});

test('error de validación mantiene panel y borradores; fallo GET conserva página', async () => {
  const view = boundary();
  view.queue.push(Promise.resolve(response(500)));
  await view.click(view.button());
  assert.equal(view.dialog.open, false);
  assert.equal(view.status.textContent, 'No se pudo abrir el panel. Intenta nuevamente.');
  assert.deepEqual(view.inputs().map(field => field.value), ['', '0']);
  view.queue.push(Promise.resolve(response(200, 'panel')));
  await view.click(view.button());
  view.queue.push(Promise.resolve(response(400, 'errores')));
  await view.submit();
  assert.equal(view.dialog.open, true);
  assert.equal(view.content.innerHTML, 'errores');
  assert.deepEqual(view.inputs().map(field => field.value), ['', '0']);
});

for (const refreshFails of [false, true]) {
  test(`resultado ${refreshFails ? 'guardado sin refresco' : 'desconocido'} bloquea reintentos`, async () => {
    const view = boundary();
    view.queue.push(Promise.resolve(response(200, 'panel')));
    await view.click(view.button());
    if (refreshFails) view.queue.push(Promise.resolve(response(200)), Promise.resolve(response(500)));
    else view.queue.push(Promise.reject(new Error('network')));
    await view.submit();
    assert.equal(view.status.textContent, refreshFails
      ? 'El ítem se guardó, pero no se pudo actualizar la tabla. Conserva tus metas y verifica antes de recargar.'
      : 'No se pudo confirmar el resultado. Verifica el catálogo y recarga antes de intentar otra operación; conserva tus valores de metas.');
    await view.submit();
    await view.click(view.button());
    assert.equal(view.calls.filter(call => call.options.method === 'POST').length, 1);
    assert.deepEqual(view.inputs().map(field => field.value), ['', '0']);
  });
}

test('conserva el valor vivo al terminar la espera y restaura solo campos de metas', () => {
  const drafts = Object.create(null);
  const fields = [{ name: 'peso_1', value: '50' }, { name: 'objetivo_1', value: '2' }, { name: 'cargo', value: '1' }];
  fields[0].value = '80'; // escritura durante la espera de actualización
  remember(fields, drafts);
  const next = [{ name: 'peso_1', value: '60' }, { name: 'objetivo_1', value: '4' }, { name: 'cargo', value: '9' }];
  restore(next, drafts);
  assert.deepEqual(next.map(f => f.value), ['80', '2', '9']);
});

test('un borrador inactivo se conserva al desaparecer y vuelve al reactivar', () => {
  const drafts = Object.create(null);
  remember([{ name: 'peso_2', value: '27' }], drafts);
  remember([{ name: 'peso_1', value: '73' }], drafts);
  const reactivated = [{ name: 'peso_2', value: '20' }];
  restore(reactivated, drafts);
  assert.equal(reactivated[0].value, '27');
  const anotherContext = Object.create(null);
  const other = [{ name: 'peso_2', value: '20' }];
  restore(other, anotherContext);
  assert.equal(other[0].value, '20');
});
