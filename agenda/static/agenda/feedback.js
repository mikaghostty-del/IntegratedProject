/* Progressive enhancement: native popover remains usable without this script. */
(() => {
  const triggers = new WeakMap();
  document.querySelectorAll('[data-feedback-close]').forEach(button => {
    button.hidden = false;
  });

  document.addEventListener('click', event => {
    const close = event.target.closest('[data-feedback-close]');
    if (close) {
      close.closest('.swal').remove();
      return;
    }
    const trigger = event.target.closest('button[popovertarget]');
    if (!trigger) return;
    const dialog = document.getElementById(trigger.getAttribute('popovertarget'));
    if (!(dialog instanceof HTMLDialogElement) || !dialog.classList.contains('dlg') ||
        typeof dialog.showModal !== 'function') return;
    event.preventDefault(); // Never submit a surrounding form or run the popover action.
    if (trigger.getAttribute('popovertargetaction') === 'hide') {
      dialog.close();
      return;
    }
    if (document.querySelector('dialog:modal')) return; // No nested modals.
    triggers.set(dialog, trigger);
    if (dialog.matches(':popover-open')) dialog.hidePopover();
    dialog.removeAttribute('popover');
    dialog.showModal(); // Native focus containment and Escape cancellation.
  });

  document.querySelectorAll('dialog.dlg').forEach(dialog => {
    dialog.addEventListener('close', () => {
      dialog.setAttribute('popover', 'manual');
      const trigger = triggers.get(dialog);
      if (trigger && trigger.isConnected) trigger.focus();
    });
  });
})();
