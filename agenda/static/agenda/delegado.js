'use strict';
document.addEventListener('DOMContentLoaded', function () {
  const body = document.body;
  const modeSelect = document.getElementById('navigation-mode');
  const toggleBtn = document.getElementById('navigation-toggle');
  const sidebarCollapseBtn = document.getElementById('sidebar-collapse-btn');
  const modeToggleBtn = document.getElementById('navigation-mode-toggle');
  const topNav = document.getElementById('top-navigation');
  const preference = document.getElementById('navigation-preference');

  let collapsed = false;
  let currentMode = 'sidebar';

  try {
    const saved = localStorage.getItem('sgr-delegado-navegacion');
    if (saved === 'rail' || saved === 'collapsed') {
      collapsed = true;
      currentMode = 'rail';
    } else if (saved === 'navbar' || saved === 'sidebar' || saved === 'both') {
      currentMode = saved;
    }
  } catch (error) { /* almacenamiento opcional */ }

  function update() {
    body.dataset.navigation = currentMode;
    body.classList.toggle('delegado-collapsed', collapsed);

    if (toggleBtn) {
      toggleBtn.setAttribute('aria-expanded', String(!collapsed));
      toggleBtn.setAttribute('title', collapsed ? 'Expandir barra lateral' : 'Contraer barra lateral');
    }
    if (sidebarCollapseBtn) {
      sidebarCollapseBtn.setAttribute('aria-expanded', String(!collapsed));
      sidebarCollapseBtn.setAttribute('title', collapsed ? 'Expandir barra lateral' : 'Contraer barra lateral');
    }
    if (modeToggleBtn) {
      modeToggleBtn.setAttribute('title', collapsed ? 'Modo actual: Compacto (Rail). Click para expandir' : 'Modo actual: Barra lateral completa. Click para compactar');
      const iconSidebar = modeToggleBtn.querySelector ? modeToggleBtn.querySelector('.mode-sidebar') : null;
      const iconRail = modeToggleBtn.querySelector ? modeToggleBtn.querySelector('.mode-rail') : null;
      if (iconSidebar && iconRail) {
        iconSidebar.hidden = collapsed;
        iconRail.hidden = !collapsed;
      }
    }
    if (topNav) {
      topNav.hidden = currentMode === 'sidebar';
    }
    if (modeSelect) {
      modeSelect.value = currentMode;
      if (toggleBtn) toggleBtn.hidden = currentMode === 'navbar';
      if (toggleBtn) toggleBtn.textContent = collapsed ? 'Expandir menú lateral' : 'Contraer menú lateral';
    }
  }

  function toggleCollapse() {
    collapsed = !collapsed;
    currentMode = collapsed ? 'rail' : 'sidebar';
    try {
      localStorage.setItem('sgr-delegado-navegacion', currentMode);
    } catch (e) {}
    update();
  }

  if (toggleBtn) toggleBtn.addEventListener('click', toggleCollapse);
  if (sidebarCollapseBtn) sidebarCollapseBtn.addEventListener('click', toggleCollapse);
  if (modeToggleBtn) modeToggleBtn.addEventListener('click', toggleCollapse);

  if (modeSelect) {
    modeSelect.addEventListener('change', function () {
      currentMode = modeSelect.value;
      collapsed = currentMode === 'rail';
      try { localStorage.setItem('sgr-delegado-navegacion', currentMode); } catch (e) {}
      update();
    });
  }

  if (preference) preference.hidden = false;

  /* Menú móvil: cajón fuera del flujo con aria-expanded honesto, Escape
     y foco devuelto al disparador. En escritorio no interviene. */
  const menuBtn = document.getElementById('delegado-menu-btn');
  const menuCerrar = document.getElementById('delegado-menu-cerrar');
  const menuCapa = document.getElementById('delegado-menu-capa');
  const drawer = document.getElementById('delegado-sidebar');
  const cuentaMovil = document.getElementById('delegado-cuenta-movil');
  const headerMe = document.querySelector ? document.querySelector('.delegado-header .me') : null;
  const enlacePerfil = document.querySelector
    ? document.querySelector('.delegado-header .me .perfil') : null;
  const formSalir = document.querySelector
    ? document.querySelector('.delegado-header .me form') : null;
  const movil = window.matchMedia ? window.matchMedia('(max-width: 760px)') : null;

  let menuAbierto = false;
  /* Turno del foco diferido: cualquier cierre o cambio de punto de corte lo
     invalida para no mover el foco después de que el cajón dejó de importar. */
  let turnoFoco = 0;

  function esMovil() {
    return !!(movil && movil.matches);
  }

  /* Perfil y salida son los mismos controles (misma sesión y CSRF):
     en móvil se acomodan en el cajón y vuelven al escritorio. */
  function ubicarCuenta() {
    if (!enlacePerfil || !formSalir) return;
    const destino = esMovil() ? cuentaMovil : headerMe;
    if (!destino || typeof destino.appendChild !== 'function') return;
    destino.appendChild(enlacePerfil);
    destino.appendChild(formSalir);
  }

  function alCambiarPuntoDeCorte() {
    if (!esMovil()) cerrarMenu(false);
    ubicarCuenta();
  }

  function estadoMenu(abierto) {
    menuAbierto = abierto;
    body.classList.toggle('delegado-menu-abierto', abierto);
    body.classList.toggle('delegado-menu-bloqueado', abierto);
    if (menuBtn) {
      menuBtn.setAttribute('aria-expanded', String(abierto));
      menuBtn.setAttribute('aria-label', abierto
        ? 'Cerrar menú de navegación' : 'Abrir menú de navegación');
    }
  }

  function abrirMenu() {
    if (!esMovil() || !menuBtn || menuAbierto) return;
    estadoMenu(true);
    programarFocoCierre();
  }

  function cerrarMenu(devolverFoco) {
    turnoFoco += 1;
    if (!menuAbierto) return;
    estadoMenu(false);
    if (devolverFoco && menuBtn && typeof menuBtn.focus === 'function') menuBtn.focus();
  }

  function alternarMenu() {
    if (menuAbierto) cerrarMenu(true);
    else abrirMenu();
  }

  /* El foco del cierre no se fuerza desde el disparador (o desde la página):
     si el usuario ya eligió otro control, no se lo quitamos. */
  function focoDelUsuarioCambio() {
    const activo = document.activeElement;
    if (!activo) return false;
    return activo !== menuBtn && activo !== menuCerrar && activo !== drawer &&
      activo !== body && activo !== document.documentElement;
  }

  function enfocarCierre() {
    if (!menuAbierto || !menuCerrar) return;
    if (typeof menuCerrar.focus !== 'function') return;
    if (focoDelUsuarioCambio()) return;
    menuCerrar.focus();
  }

  /* La clase abre el cajón de inmediato, pero `visibility` la resuelve el
     navegador: con transición recién en el primer cuadro pintado. Enfocar un
     nodo todavía invisible no hace nada, así que esperamos ese cuadro real en
     lugar de encadenar temporizadores. Con movimiento reducido (sin
     transición) el cajón ya es enfocable y el foco ocurre en el acto. */
  function programarFocoCierre() {
    const turno = ++turnoFoco;
    const listo = function () {
      if (turno !== turnoFoco) return;
      enfocarCierre();
    };
    if (!drawer || typeof window.getComputedStyle !== 'function' ||
        typeof window.requestAnimationFrame !== 'function') {
      listo();
      return;
    }
    if (window.getComputedStyle(drawer).visibility !== 'hidden') {
      listo();
      return;
    }
    let cuadros = 0;
    const esperarCuadro = function () {
      if (turno !== turnoFoco) return;
      if (window.getComputedStyle(drawer).visibility !== 'hidden') {
        listo();
        return;
      }
      cuadros += 1;
      if (cuadros > 30) return;
      window.requestAnimationFrame(esperarCuadro);
    };
    window.requestAnimationFrame(esperarCuadro);
  }

  if (menuBtn) {
    menuBtn.setAttribute('aria-expanded', 'false');
    menuBtn.addEventListener('click', alternarMenu);
  }
  if (menuCerrar) menuCerrar.addEventListener('click', function () { cerrarMenu(true); });
  if (menuCapa) menuCapa.addEventListener('click', function () { cerrarMenu(true); });
  if (drawer) {
    drawer.addEventListener('click', function (event) {
      const objetivo = event && event.target;
      if (!menuAbierto || !objetivo || typeof objetivo.closest !== 'function') return;
      if (objetivo.closest('a')) cerrarMenu(false);
    });
  }
  document.addEventListener('keydown', function (event) {
    if (!menuAbierto || !event || event.key !== 'Escape') return;
    if (typeof event.preventDefault === 'function') event.preventDefault();
    cerrarMenu(true);
  });
  if (movil && typeof movil.addEventListener === 'function') {
    movil.addEventListener('change', alCambiarPuntoDeCorte);
  } else if (movil && typeof movil.addListener === 'function') {
    /* MediaQueryList antiguo: sólo expone addListener. */
    movil.addListener(alCambiarPuntoDeCorte);
  }

  ubicarCuenta();

  update();
});
