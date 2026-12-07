const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

// DOM event boundary for the shipped script; no external browser dependencies.
const script = readFileSync(join(__dirname, '../static/agenda/tema.js'), 'utf8');
function page(theme, storageAvailable = true) {
  const handlers = {};
  const attributes = {};
  let currentTheme = theme;
  const writes = [];
  const button = { setAttribute: (key, value) => { attributes[key] = value; } };
  const document = {
    documentElement: {
      getAttribute: key => key === 'data-theme' ? currentTheme : null,
      setAttribute(key, value) {
        assert.equal(key, 'data-theme');
        currentTheme = value;
      },
    },
    querySelectorAll(selector) {
      assert.equal(selector, '[data-tema-toggle]');
      return [button];
    },
    addEventListener: (name, handler) => { handlers[name] = handler; },
  };
  vm.runInNewContext(script, {
    document,
    localStorage: {
      setItem(key, value) {
        if (!storageAvailable) throw new Error('Storage blocked');
        writes.push([key, value]);
      },
    },
  });
  return {
    attributes, writes,
    theme: () => currentTheme,
    ready: () => handlers.DOMContentLoaded(),
    click(onButton = true) {
      // Nested SVG clicks resolve to the button, like Element.closest in a browser.
      handlers.click({ target: { closest(selector) {
        assert.equal(selector, '[data-tema-toggle]');
        return onButton ? button : null;
      } } });
    },
  };
}

for (const initial of ['claro', 'oscuro']) {
  test(`initial ${initial}, toggle twice, and persist the same preference key`, () => {
    const view = page(initial);
    const opposite = initial === 'claro' ? 'oscuro' : 'claro';
    const check = theme => {
      assert.equal(view.theme(), theme);
      assert.equal(view.attributes['aria-pressed'], String(theme === 'oscuro'));
      assert.equal(view.attributes.title, `Tema ${theme}. Cambiar a ${theme === 'claro' ? 'oscuro' : 'claro'}`);
    };
    check(initial);
    view.ready();
    check(initial);
    assert.deepEqual(view.writes, []);
    view.click();
    check(opposite);
    view.click();
    check(initial);
    assert.deepEqual(view.writes, [['sgr-tema', opposite], ['sgr-tema', initial]]);
    view.click(false);
    check(initial);
    assert.equal(view.writes.length, 2);
  });
}

test('blocked storage still updates theme and accessible button state', () => {
  const view = page('claro', false);
  view.click();
  assert.equal(view.theme(), 'oscuro');
  assert.equal(view.attributes['aria-pressed'], 'true');
  assert.equal(view.attributes.title, 'Tema oscuro. Cambiar a claro');
  assert.deepEqual(view.writes, []);
});
