/* Borradores solo en memoria para el grupo visible en esta página. */
(function (root) {
  'use strict';
  function remember(fields, drafts) {
    for (const field of fields) {
      if (/^(peso|objetivo)_\d+$/.test(field.name)) drafts[field.name] = field.value;
    }
    return drafts;
  }
  function restore(fields, drafts) {
    for (const field of fields) {
      if (Object.prototype.hasOwnProperty.call(drafts, field.name)) field.value = drafts[field.name];
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = { remember, restore };
  if (!root.document) return;
  const page = root.document.querySelector('[data-items-metas]');
  if (!page) return;
  const workspace = page.querySelector('[data-workspace]');
  const status = page.querySelector('[data-status]');
  const dialog = page.querySelector('[data-panel]');
  const content = page.querySelector('[data-panel-content]');
  const drafts = Object.create(null);
  let opener = null;
  let busy = false;
  let uncertain = false;
  const headers = { 'X-Metas-Panel': '1' };
  const fields = () => workspace.querySelectorAll('input[name^="peso_"], input[name^="objetivo_"]');
  const csrf = () => workspace.querySelector('[name="csrfmiddlewaretoken"]').value;
  function message(text) { status.textContent = text; }
  function close() { if (dialog.open) dialog.close(); }
  dialog.addEventListener('close', () => { if (opener && opener.isConnected) opener.focus(); });
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  async function refresh() {
    const response = await fetch(location.href, { headers });
    if (!response.ok) throw new Error('refresh');
    const html = await response.text();
    // Read the live inputs after the await, not the values at request start.
    const focused = document.activeElement && document.activeElement.name;
    const focusOpener = document.activeElement === opener && opener && opener.dataset.openPanel;
    remember(fields(), drafts);
    workspace.innerHTML = html;
    restore(fields(), drafts);
    if (focused) {
      const replacement = Array.from(fields()).find(field => field.name === focused);
      if (replacement) replacement.focus();
    } else if (focusOpener) {
      const replacement = Array.from(workspace.querySelectorAll('[data-open-panel]'))
        .find(button => button.dataset.openPanel === focusOpener);
      if (replacement) replacement.focus();
    }
  }
  async function mutate(url, body) {
    const response = await fetch(url, { method: 'POST', headers: { ...headers, 'X-CSRFToken': csrf() }, body });
    if (response.status === 400) return { invalid: true, html: await response.text() };
    if (!response.ok) throw new Error('unknown');
    const result = await response.json();
    if (!result.ok) throw new Error('unknown');
    return { ok: true };
  }
  function unknown() {
    uncertain = true;
    message('No se pudo confirmar el resultado. Verifica el catálogo y recarga antes de intentar otra operación; conserva tus valores de metas.');
  }
  async function updated() {
    try { await refresh(); message('Ítem actualizado. Las metas pendientes aún no se han guardado.'); }
    catch (_) { uncertain = true; message('El ítem se guardó, pero no se pudo actualizar la tabla. Conserva tus metas y verifica antes de recargar.'); }
  }
  page.addEventListener('click', async event => {
    const cancel = event.target.closest('[data-cancel-panel]');
    if (cancel) { if (!busy) close(); return; }
    const open = event.target.closest('[data-open-panel]');
    const state = event.target.closest('[data-state-url]');
    if ((!open && !state) || busy) return;
    if (uncertain) { message('Verifica el catálogo y recarga antes de otra operación.'); return; }
    if (open) {
      opener = open; busy = true;
      try {
        const response = await fetch(open.dataset.openPanel, { headers });
        if (!response.ok) throw new Error('panel');
        content.innerHTML = await response.text();
        dialog.showModal();
        const input = content.querySelector('[name="nombre"]');
        if (input) input.focus();
      } catch (_) { message('No se pudo abrir el panel. Intenta nuevamente.'); }
      finally { busy = false; }
      return;
    }
    if (!root.confirm(`¿Deseas ${state.dataset.stateAction} el ítem «${state.dataset.itemName}»?`)) return;
    busy = true; state.disabled = true;
    try {
      const result = await mutate(state.dataset.stateUrl, new FormData());
      if (!result.ok) throw new Error('unknown');
      await updated();
    } catch (_) { unknown(); }
    finally { busy = false; state.disabled = false; }
  });
  dialog.addEventListener('submit', async event => {
    const form = event.target.closest('[data-item-form]');
    if (!form) return;
    event.preventDefault();
    if (busy || uncertain) return;
    busy = true;
    const button = form.querySelector('[type="submit"]');
    button.disabled = true;
    try {
      const result = await mutate(form.action, new FormData(form));
      if (result.invalid) {
        content.innerHTML = result.html;
        const input = content.querySelector('[name="nombre"]');
        if (input) input.focus();
      } else { close(); await updated(); }
    } catch (_) { unknown(); }
    finally { busy = false; button.disabled = false; }
  });
})(typeof window === 'undefined' ? globalThis : window);
