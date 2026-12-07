/* The existing feedback component owns announcements and dismissal. */
(() => {
  const feedback = document.querySelector('.swal-pila');
  if (feedback && feedback.querySelector('.swal')) {
    feedback.scrollIntoView({ block: 'start', behavior: 'auto' });
    const header = document.querySelector('.delegado-header');
    if (header && getComputedStyle(header).position === 'sticky') {
      window.scrollBy({ top: -header.getBoundingClientRect().height, behavior: 'auto' });
    }
  }

  document.querySelectorAll('[data-drawer-trigger]').forEach((trigger) => {
    const drawer = document.getElementById(trigger.dataset.drawerTrigger);
    if (!drawer || typeof drawer.showModal !== 'function') return;
    const close = drawer.querySelector('[data-drawer-close]');
    if (!close) return;
    trigger.addEventListener('click', (event) => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      drawer.showModal();
      close.focus();
    });
    close.addEventListener('click', () => drawer.close());
    drawer.addEventListener('close', () => trigger.focus());
  });
})();
