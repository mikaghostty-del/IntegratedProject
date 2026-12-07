/* Regresión funcional del panel de detalle del listado de Beneficios (S1-S3).
 *
 * Se ejecuta en el runtime de navegador del revisor, que entrega los globales
 * `taskSpace` y `node:assert`. No crea espacios ni tareas, no instala nada, no
 * abre credenciales y no define un runner propio: usa el espacio ya
 * autenticado como Delegado y solo muta el fixture desechable declarado en la
 * configuración, a través de la interfaz autorizada (formularios del panel).
 *
 * Invocación:
 *
 *   1. Servidor de demo aislado (nunca el :8010 compartido) con una copia
 *      desechable y recién sembrada de la base, y una tarea de navegador ya
 *      autenticada como Delegado en `baseUrl`.
 *   2. Antes de importar este módulo, definir la configuración en el runtime:
 *
 *        globalThis.BENEFICIOS_PANEL_TEST = {
 *          spaceId: 35,               // tarea de navegador ya abierta
 *          pageLabel: 'p1',           // página/etiqueta dentro de esa tarea
 *          disposable: true,          // obligatorio: solo se escribe aquí
 *          baseUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/',
 *          recordUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/1/',
 *          otherRecordUrl: 'http://127.0.0.1:8011/beneficios/inscripciones/4/',
 *        };
 *
 *   3. Importar el módulo:
 *
 *        // Sustituir C:/ruta/SGR por la ruta absoluta del repositorio.
 *        await import('file:///C:/ruta/SGR/scripts/test_beneficios_panel.mjs');
 *
 * El fixture debe traer los dos registros «Inscrita», sin asignación y con
 * formulario de asignación; el registro principal todavía sin entrega. El
 * guion comprueba esa precondición con un GET público independiente antes de
 * escribir nada y falla con un mensaje claro si el fixture ya se usó. Si algo
 * falla, no se crea otro espacio para «recuperar»: se informa el error y se
 * vuelve a sembrar el fixture.
 *
 * Rutas y guardas: las tres URL deben ser del mismo origen y apuntar a
 * localhost/127.0.0.1/[::1]; `disposable` debe ser `true`. No hay credenciales
 * ni rutas absolutas fuera del worktree.
 *
 * Qué comprueba (DOM público y respuestas de red, sin llamar funciones
 * internas del panel):
 *   - cerrado inicial, abrir, cerrar con «Volver al listado» y con Escape, URL
 *     intacta, foco devuelto y contenido sensible borrado del DOM;
 *   - la fila completa abre la ficha con un clic normal: URL intacta, fila
 *     marcada, ficha a la vista, desplazamiento horizontal de la tabla y de la
 *     página reiniciado y sin desbordar el ancho de la ventana;
 *   - un segundo clic en la misma fila la cierra: contenido borrado, foco al
 *     enlace, vista devuelta al listado y horizontal en cero;
 *   - un clic modificado (Ctrl/Cmd) en el enlace no se intercepta, y ni una
 *     selección de texto ni otro control de la fila abren la ficha;
 *   - formulario con errores y relectura del listado fallida: aviso neutro, sin
 *     afirmar que la acción quedó registrada;
 *   - POST real ejecutado una sola vez y una redirección seguida que termina en
 *     403: aviso de resultado incierto, sin «no se guardó nada» ni reintento
 *     automático, y GET público independiente que confirma el guardado;
 *   - relectura segura con el GET del listado retenido: éxito y fallo
 *     obsoletos no tocan la ficha, el listado ni el aviso de la selección nueva,
 *     ni al cambiar de fila ni al cerrar;
 *   - POST en vuelo: cerrar, cambiar de fila y reenviar quedan bloqueados.
 *
 * Uso manual sin JavaScript y en pantalla angosta: esta regresión no los
 * cubre, porque el runner no cambia el tamaño de la ventana. Se revisan a mano:
 * con JS desactivado el panel no se muestra y cada enlace «Ver detalle» sigue
 * abriendo la ficha completa; en 390 px el panel se apila bajo el listado y ni
 * el documento ni la tabla desplazan la página en horizontal.
 */

const assert = (await import('node:assert/strict')).default;

const CLAVES = ['spaceId', 'pageLabel', 'baseUrl', 'recordUrl', 'otherRecordUrl'];
const HOSTS_LOCALES = ['localhost', '127.0.0.1', '[::1]', '::1'];
const PATRON_RUT_COMPLETO = /\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b/;

const errorDeConfiguracion = (motivo) => new Error(
  `BENEFICIOS_PANEL_TEST inválido: ${motivo}. Define la configuración del `
  + 'runtime antes de importar este módulo (ver el encabezado del archivo).',
);

/* Configuración, guardas de origen local y derivación de rutas relativas. */
const leerConfiguracion = () => {
  const cfg = globalThis.BENEFICIOS_PANEL_TEST;
  if (!cfg || typeof cfg !== 'object') {
    throw errorDeConfiguracion('falta el objeto de configuración');
  }
  const faltantes = CLAVES.filter((clave) => cfg[clave] === undefined || cfg[clave] === '');
  if (faltantes.length) throw errorDeConfiguracion(`faltan ${faltantes.join(', ')}`);
  if (cfg.disposable !== true) {
    throw errorDeConfiguracion('disposable debe ser true: solo se escribe en un fixture desechable');
  }
  if (!Number.isInteger(cfg.spaceId) || cfg.spaceId <= 0) {
    throw errorDeConfiguracion('spaceId debe ser el número de la tarea de navegador ya abierta');
  }
  if (typeof cfg.pageLabel !== 'string' || !cfg.pageLabel.trim()) {
    throw errorDeConfiguracion('pageLabel debe ser una etiqueta de página no vacía');
  }
  const base = new URL(cfg.baseUrl);
  const registro = new URL(cfg.recordUrl);
  const otro = new URL(cfg.otherRecordUrl);
  for (const [nombre, url] of [['baseUrl', base], ['recordUrl', registro], ['otherRecordUrl', otro]]) {
    if (!HOSTS_LOCALES.includes(url.hostname)) {
      throw errorDeConfiguracion(`${nombre} debe apuntar a localhost, 127.0.0.1 o [::1]`);
    }
  }
  if (registro.origin !== base.origin || otro.origin !== base.origin) {
    throw errorDeConfiguracion('baseUrl, recordUrl y otherRecordUrl deben compartir el origen');
  }
  if (registro.pathname === otro.pathname) {
    throw errorDeConfiguracion('recordUrl y otherRecordUrl deben ser registros distintos');
  }
  const segmento = (url) => url.pathname.split('/').filter(Boolean).pop() || '';
  return {
    spaceId: cfg.spaceId,
    pageLabel: cfg.pageLabel,
    baseUrl: base.href,
    recordUrl: registro.href,
    otherRecordUrl: otro.href,
    origen: base.origin,
    rutaLista: base.pathname,
    rutaRegistro: registro.pathname,
    rutaOtro: otro.pathname,
    pkRegistro: segmento(registro),
    pkOtro: segmento(otro),
  };
};

const cfg = leerConfiguracion();
const espacio = await taskSpace(cfg.spaceId);
const pagina = espacio.page(cfg.pageLabel);

const pasos = [];
const registrar = (paso, datos = {}) => {
  pasos.push({ paso, ...datos });
  console.log(JSON.stringify({ paso, ...datos }));
};
const espera = (ms) => new Promise((listo) => setTimeout(listo, ms));

const estado = () => pagina.evaluate(() => window.__panelPrueba.estado());
const instalarHooks = (modo) => pagina.evaluate((m) => window.__panelPrueba.instalar(m), modo);
const restablecerHooks = () => pagina.evaluate(() => window.__panelPrueba.restablecer());
const reiniciarPosts = () => pagina.evaluate(() => {
  window.__panelPrueba.postCount = 0;
  window.__panelPrueba.posts = [];
});
const detallePublico = (url) => pagina.evaluate((u) => window.__panelPrueba.detallePublico(u), url);
const liberar = (accion, html = null) => pagina.evaluate(
  ([a, h]) => window.__panelPrueba.retenido[a](h), [accion, html],
);

/* El guion actúa solo sobre el DOM público: clic normal en el enlace de la
   fila y clic en el botón de envío del formulario (evento submit real, CSRF
   incluido). Nunca llama funciones internas del panel. */
const selectorEnlace = (href) => '[data-beneficios-enlace][href="'
  + String(href).replace(/"/g, '\\"') + '"]';

const abrirFicha = (href) => pagina.click(selectorEnlace(href));

/* Envío del formulario de asignación con `requestSubmit()`: dispara el evento
   submit normal (con CSRF y sin tocar el estado interno del panel) y sigue
   funcionando mientras los botones están deshabilitados por un POST en vuelo. */
const enviarAsignacion = () => pagina.evaluate(() => {
  const formulario = document.querySelector(
    '[data-beneficios-panel] form:has(select[name="funcionario"])');
  if (!formulario) throw new Error('La ficha no ofrece el formulario de asignación.');
  formulario.requestSubmit();
});

const esperarDetalle = () => pagina.waitForFunction(
  () => Boolean(document.querySelector('[data-beneficios-cuerpo] [data-beneficios-detalle]')),
  undefined,
  { timeout: 20000 },
);

const esperarRetenido = () => pagina.waitForFunction(
  () => Boolean(window.__panelPrueba && window.__panelPrueba.retenido),
  undefined,
  { timeout: 20000 },
);

const esperarCodigoDistinto = (anterior) => pagina.waitForFunction((previo) => {
  const titulo = document.querySelector('[data-beneficios-cuerpo] h2');
  return Boolean(titulo) && titulo.textContent.trim() !== previo;
}, anterior, { timeout: 20000 });

const esperarAviso = (texto) => pagina.waitForFunction((esperado) => {
  const aviso = document.querySelector('[data-beneficios-aviso]');
  return Boolean(aviso) && aviso.textContent.includes(esperado);
}, texto, { timeout: 20000 });

/* La carrera de relectura se inicia mediante el GET seguro, no manteniendo
   un POST ocupado: ese bloqueo debe impedir correctamente cerrar o cambiar. */
const retenerRelecturaSegura = async () => {
  await instalarHooks('post403');
  await pagina.selectOption('[data-beneficios-panel] select[name="funcionario"]', '');
  await enviarAsignacion();
  await esperarAviso('No se pudo confirmar el resultado');
  await instalarHooks('retieneLista');
  // Activación por teclado: el auto-scroll del navegador de pruebas puede
  // alinear este aviso debajo de la navbar fija e interceptar el puntero.
  await pagina.focus('[data-beneficios-aviso] button');
  await pagina.keyboard.press('Enter');
  await esperarRetenido();
};

try {
  /* Arnés de prueba: solo instrumenta fetch y lee el DOM público. No llama
     funciones internas del panel ni modifica su estado. */
  await pagina.evaluate((rutas) => {
    const original = window.fetch.bind(window);
    const normalizar = (valor) => (valor || '').replace(/\s+/g, ' ').trim();

    const estado = () => {
      const panel = document.querySelector('[data-beneficios-panel]');
      const cuerpo = document.querySelector('[data-beneficios-cuerpo]');
      const aviso = document.querySelector('[data-beneficios-aviso]');
      const activa = document.querySelector('.beneficios-fila-activa');
      const titulo = cuerpo && cuerpo.querySelector('h2');
      const cerrar = panel && panel.querySelector('[data-beneficios-cerrar]');
      return {
        url: location.href,
        ruta: location.pathname,
        panelOculto: Boolean(panel && panel.hidden),
        cuerpoVacio: Boolean(cuerpo) && cuerpo.childNodes.length === 0,
        detalle: Boolean(cuerpo && cuerpo.querySelector('[data-beneficios-detalle]')),
        codigo: titulo ? titulo.textContent.trim() : '',
        texto: normalizar(cuerpo && cuerpo.textContent),
        aviso: normalizar(aviso && aviso.textContent),
        avisoOculto: Boolean(aviso && aviso.hidden),
        avisoAcciones: aviso
          ? [...aviso.querySelectorAll('a, button')].map((nodo) => normalizar(nodo.textContent))
          : [],
        seleccion: activa ? activa.dataset.beneficiosFila : null,
        filas: [...document.querySelectorAll('[data-beneficios-fila]')]
          .map((fila) => fila.dataset.beneficiosFila),
        enlaces: [...document.querySelectorAll('[data-beneficios-enlace]')]
          .map((enlace) => enlace.getAttribute('href')),
        expandidos: [...document.querySelectorAll('[data-beneficios-enlace]')]
          .map((enlace) => enlace.getAttribute('aria-expanded')),
        focoEnlace: Boolean(document.activeElement && document.activeElement.hasAttribute
          && document.activeElement.hasAttribute('data-beneficios-enlace')),
        scrollY: window.scrollY,
        scrollX: window.scrollX,
        scrollOrigen: window.__panelPrueba?.scrollOrigen ?? null,
        scrollAncho: document.documentElement.scrollWidth,
        anchoVentana: window.innerWidth,
        errores: cuerpo ? cuerpo.querySelectorAll('.emsg, .errorlist').length : 0,
        formularioAsignacion: Boolean(
          cuerpo && cuerpo.querySelector('form[action$="/asignar/"]')),
        ariaBusy: panel ? panel.getAttribute('aria-busy') : null,
        cerrar: cerrar ? normalizar(cerrar.textContent) : '',
      };
    };

    /* GET independiente del detalle: usa fetch original, no el interceptado. */
    const detallePublico = async (url) => {
      const respuesta = await original(url, {
        credentials: 'same-origin',
        cache: 'no-store',
      });
      return { status: respuesta.status, html: await respuesta.text() };
    };

    // La ruta del listado es la de la página actual; el argumento solo la
    // confirma, para que el arnés siga funcionando si el runtime no lo pasa.
    const rutaLista = (rutas && rutas.lista) || location.pathname;

    const h = window.__panelPrueba = {
      original,
      modo: 'normal',
      retenido: null,
      postCount: 0,
      posts: [],
      rutas: { lista: rutaLista },
      htmlInicial: document.documentElement.outerHTML,
      estado,
      detallePublico,
      restablecer: () => {
        window.fetch = original;
        h.modo = 'normal';
        h.retenido = null;
      },
      instalar: (modo) => {
        h.modo = modo;
        h.retenido = null;
        window.fetch = (url, opciones) => h.interceptar(url, opciones);
      },
      interceptar: (url, opciones) => {
        const destino = new URL(url && url.url ? url.url : String(url), location.href);
        const metodo = String((opciones && opciones.method) || 'GET').toUpperCase();
        if (metodo === 'GET' && destino.pathname === h.rutas.lista) {
          if (h.modo === 'fallaLista') {
            h.modo = 'normal';
            return Promise.reject(new TypeError('prueba aislada: listado no disponible'));
          }
          if (h.modo === 'retieneLista') {
            h.modo = 'normal';
            return new Promise((resolver, rechazar) => {
              h.retenido = {
                resolver: (html) => resolver(new Response(String(html), {
                  status: 200,
                  headers: { 'Content-Type': 'text/html; charset=utf-8' },
                })),
                rechazar: () => rechazar(
                  new TypeError('prueba aislada: listado obsoleto no disponible'),
                ),
              };
            });
          }
        }
        if (metodo === 'POST') {
          return original(url, opciones).then((respuesta) => {
            h.postCount += 1;
            h.posts = h.posts.concat([{
              ruta: destino.pathname,
              estado: respuesta.status,
              redirigido: respuesta.redirected,
            }]);
            if (h.modo === 'post403') {
              // El POST original ya terminó (y pudo escribir); lo que falla es
              // la petición posterior de la redirección, como en el defecto real.
              h.modo = 'normal';
              const fabricada = new Response('prueba aislada: destino 403', {
                status: 403,
                headers: { 'Content-Type': 'text/plain; charset=utf-8' },
              });
              Object.defineProperties(fabricada, {
                redirected: { value: true },
                url: { value: respuesta.url },
              });
              return fabricada;
            }
            if (h.modo === 'retienePost') {
              h.modo = 'normal';
              return new Promise((resolver) => {
                h.retenido = { resolver: () => resolver(respuesta) };
              });
            }
            return respuesta;
          });
        }
        return original(url, opciones);
      },
    };
    // Medir el origen en la captura del clic real, antes del manejador del
    // panel y después del auto-scroll de la herramienta hasta el control. Vale
    // tanto para el enlace de la fila como para un clic en cualquier celda.
    h.observarOrigen = (evento) => {
      if (evento.target instanceof Element
          && evento.target.closest('[data-beneficios-fila]')) {
        h.scrollOrigen = window.scrollY;
      }
    };
    document.addEventListener('click', h.observarOrigen, true);
  }, { lista: cfg.rutaLista });

  /* Paso 1 — espacio autenticado, listado y fixture desechable recién sembrado. */
  const arranque = await estado();
  if (!arranque.ruta.startsWith(cfg.rutaLista)) {
    throw new Error(
      'Abre la tarea de navegador en ' + cfg.baseUrl + ' (listado de Beneficios). '
      + 'Ruta actual: ' + arranque.ruta,
    );
  }
  assert.equal(new URL(arranque.url).origin, cfg.origen,
    'La página de la tarea y las URL configuradas deben ser del mismo origen.');
  assert.equal(arranque.panelOculto, true, 'El listado debe abrir con el panel cerrado.');
  assert.equal(arranque.cuerpoVacio, true, 'El listado no debe precargar ninguna ficha.');
  assert.equal(arranque.detalle, false);
  assert.equal(arranque.seleccion, null, 'Ninguna fila debe venir seleccionada.');
  assert.ok(arranque.filas.length >= 2, 'El fixture debe tener al menos dos inscripciones.');
  assert.ok(arranque.filas.includes(cfg.pkRegistro),
    'El registro principal debe estar en el listado.');
  assert.ok(arranque.filas.includes(cfg.pkOtro),
    'El otro registro debe estar en el mismo listado.');
  const detalleInicial = await detallePublico(cfg.recordUrl);
  assert.equal(detalleInicial.status, 200, 'El registro principal debe seguir visible para Delegado.');
  assert.ok(detalleInicial.html.includes('Sin asignar'),
    'El registro principal debe estar Inscrita y sin asignación: usa una base desechable recién sembrada.');
  assert.ok(detalleInicial.html.includes('/asignar/'),
    'El registro principal debe ofrecer el formulario de asignación.');
  assert.ok(detalleInicial.html.includes('/validar/'),
    'El registro principal debe ofrecer Validar.');
  assert.equal(detalleInicial.html.includes('/entregar/'), false,
    'El registro principal no debe tener entrega registrada todavía.');
  const detalleOtro = await detallePublico(cfg.otherRecordUrl);
  assert.equal(detalleOtro.status, 200);
  assert.ok(detalleOtro.html.includes('/asignar/'),
    'El otro registro debe estar Inscrita con formulario de asignación.');
  const hrefDe = (enlaces, ruta) => {
    const href = (enlaces || []).find(
      (valor) => valor === ruta || new URL(valor, cfg.baseUrl).pathname === ruta,
    );
    if (!href) throw new Error('No hay fila con el enlace ' + ruta + ' en el listado.');
    return href;
  };
  const hrefRegistro = hrefDe(arranque.enlaces, cfg.rutaRegistro);
  const hrefOtro = hrefDe(arranque.enlaces, cfg.rutaOtro);
  const urlAntes = arranque.url;
  registrar('arranque', { filas: arranque.filas, panelOculto: arranque.panelOculto });

  /* Paso 2 — abrir: ficha autorizada en el panel, URL y listado intactos. */
  await abrirFicha(hrefRegistro);
  await esperarDetalle();
  const abierto = await estado();
  const scrollApertura = abierto.scrollOrigen;
  assert.equal(typeof scrollApertura, 'number', 'Debe observarse el clic de origen.');
  assert.equal(abierto.url, urlAntes, 'Abrir el panel no puede cambiar la URL.');
  assert.equal(abierto.panelOculto, false);
  assert.equal(abierto.detalle, true);
  assert.equal(abierto.seleccion, cfg.pkRegistro, 'La fila elegida debe quedar marcada.');
  assert.equal(abierto.cerrar, 'Volver al listado');
  assert.ok(abierto.texto.includes('Persona beneficiaria'), 'La ficha debe mostrar sus tarjetas.');
  assert.equal(abierto.formularioAsignacion, true);
  assert.ok(abierto.scrollAncho <= abierto.anchoVentana,
    'El panel abierto no debe desbordar el ancho de la ventana.');
  registrar('abrir', { seleccion: abierto.seleccion, codigo: abierto.codigo });

  /* Paso 3 — cerrar con «Volver al listado»: foco, scroll y DOM sensible. */
  await pagina.click('[data-beneficios-cerrar]');
  const cerrado = await estado();
  assert.equal(cerrado.panelOculto, true);
  assert.equal(cerrado.cuerpoVacio, true, 'Cerrar debe borrar el contenido del panel del DOM.');
  assert.equal(cerrado.detalle, false);
  assert.equal(cerrado.seleccion, null);
  assert.equal(cerrado.focoEnlace, true, 'Cerrar debe devolver el foco al enlace de la fila.');
  assert.equal(cerrado.url, urlAntes, 'Cerrar no puede cambiar la URL.');
  assert.equal(cerrado.avisoOculto, true, 'Cerrar no puede dejar avisos visibles.');
  assert.ok(Math.abs(cerrado.scrollY - scrollApertura) <= 40,
    'Cerrar debe devolver la vista al listado (scroll restaurado, con tolerancia de animación).');
  const pii = await pagina.evaluate(() => ({
    panel: document.querySelector('[data-beneficios-panel]').innerHTML,
    cuerpo: document.querySelector('[data-beneficios-cuerpo]').textContent.trim(),
  }));
  assert.equal(pii.cuerpo, '', 'El contenido sensible debe quedar vacío.');
  assert.equal(PATRON_RUT_COMPLETO.test(pii.panel), false, 'No debe quedar RUT completo en el DOM.');
  assert.equal(pii.panel.includes('Persona beneficiaria'), false,
    'No debe quedar la ficha autorizada en el DOM.');
  registrar('cerrar', { focoEnlace: cerrado.focoEnlace, scrollY: cerrado.scrollY });

  /* Paso 4 — Escape cierra igual y tampoco navega. */
  await abrirFicha(hrefRegistro);
  await esperarDetalle();
  await pagina.keyboard.press('Escape');
  const cerradoEscape = await estado();
  assert.equal(cerradoEscape.panelOculto, true);
  assert.equal(cerradoEscape.cuerpoVacio, true);
  assert.equal(cerradoEscape.focoEnlace, true);
  assert.equal(cerradoEscape.url, urlAntes);
  registrar('escape', { panelOculto: cerradoEscape.panelOculto });

  const celdaMenor = `[data-beneficios-fila="${cfg.pkRegistro}"] td[data-label="Menor"]`;
  const celdaEstado = `[data-beneficios-fila="${cfg.pkRegistro}"] td[data-label="Estado"]`;
  const celdaAcciones = `[data-beneficios-fila="${cfg.pkRegistro}"] td[data-label="Acciones"]`;

  /* Paso 4.1 — la fila completa abre la ficha con un clic normal y el
     desplazamiento horizontal obsoleto se reinicia. */
  const desfase = await pagina.evaluate(() => {
    const tabla = document.querySelector('[data-beneficios-listado] .tw');
    if (!tabla) throw new Error('El listado no tiene el contenedor desplazable de la tabla.');
    tabla.scrollLeft = 80;
    window.scrollTo({ top: window.scrollY, left: 120 });
    return { tabla: tabla.scrollLeft, pagina: window.scrollX };
  });
  await pagina.click(celdaMenor);
  await esperarDetalle();
  const porFila = await estado();
  assert.equal(typeof porFila.scrollOrigen, 'number', 'Debe observarse el clic de origen de la fila.');
  assert.equal(porFila.url, urlAntes, 'Abrir la ficha con un clic en la fila no puede cambiar la URL.');
  assert.equal(porFila.panelOculto, false);
  assert.equal(porFila.detalle, true);
  assert.equal(porFila.seleccion, cfg.pkRegistro, 'La fila clicada debe quedar marcada.');
  assert.equal(porFila.expandidos.includes('true'), true,
    'El enlace de la fila abierta debe declararse expandido.');
  const encuadre = await pagina.evaluate(() => {
    const panel = document.querySelector('[data-beneficios-panel]');
    const marco = panel.getBoundingClientRect();
    const tabla = document.querySelector('[data-beneficios-listado] .tw');
    return {
      visible: marco.bottom > 0 && marco.top < window.innerHeight,
      tablaLeft: tabla.scrollLeft,
      paginaX: window.scrollX,
      documento: document.documentElement.scrollWidth,
      ventana: window.innerWidth,
    };
  });
  assert.equal(encuadre.visible, true,
    'Tras abrir con un clic en la fila, la ficha debe quedar a la vista.');
  assert.equal(encuadre.tablaLeft, 0,
    'El desplazamiento horizontal de la tabla debe reiniciarse al cambiar la maqueta.');
  assert.equal(encuadre.paginaX, 0,
    'Abrir la ficha no puede dejar la página desplazada en horizontal.');
  assert.ok(encuadre.documento <= encuadre.ventana,
    'Con la ficha abierta la pantalla no debe desbordar el ancho de la ventana.');
  registrar('fila-abrir', { seleccion: porFila.seleccion, desfase, scrollY: porFila.scrollY });

  /* Paso 4.2 — un segundo clic en la misma fila cierra la ficha: foco al
     enlace, contenido borrado, vista devuelta y horizontal en cero. */
  await pagina.click(celdaEstado);
  const cerradoPorFila = await estado();
  assert.equal(cerradoPorFila.panelOculto, true, 'El segundo clic en la fila debe cerrar la ficha.');
  assert.equal(cerradoPorFila.cuerpoVacio, true,
    'Cerrar desde la fila debe borrar el contenido del panel del DOM.');
  assert.equal(cerradoPorFila.detalle, false);
  assert.equal(cerradoPorFila.seleccion, null);
  assert.equal(cerradoPorFila.focoEnlace, true,
    'El segundo clic debe devolver el foco al enlace de la fila.');
  assert.equal(cerradoPorFila.url, urlAntes, 'Cerrar desde la fila no puede cambiar la URL.');
  assert.equal(cerradoPorFila.expandidos.includes('true'), false,
    'Cerrada la ficha, ningún enlace de fila puede seguir declarado expandido.');
  assert.ok(Math.abs(cerradoPorFila.scrollY - porFila.scrollOrigen) <= 40,
    'Cerrar con el segundo clic debe devolver la vista al listado (tolerancia de animación).');
  assert.equal(cerradoPorFila.scrollX, 0,
    'Cerrar la ficha no puede dejar un desplazamiento horizontal de la página.');
  assert.ok(cerradoPorFila.scrollAncho <= cerradoPorFila.anchoVentana,
    'Con la ficha cerrada la pantalla no debe desbordar el ancho de la ventana.');
  registrar('fila-cerrar', { focoEnlace: cerradoPorFila.focoEnlace, scrollY: cerradoPorFila.scrollY });

  /* Paso 4.3 — clic modificado en el enlace: no se intercepta y no abre nada. */
  const modificado = await pagina.evaluate((href) => {
    const enlace = document.querySelector(`[data-beneficios-enlace][href="${href}"]`);
    if (!enlace) throw new Error('No hay enlace de detalle para el registro principal.');
    const evento = new MouseEvent('click', {
      bubbles: true, cancelable: true, ctrlKey: true, button: 0, detail: 1,
    });
    enlace.dispatchEvent(evento);
    return { cancelado: !evento.defaultPrevented };
  }, hrefRegistro);
  const trasModificado = await estado();
  assert.equal(modificado.cancelado, true,
    'Un clic modificado debe conservar la navegación nativa del enlace de detalle.');
  assert.equal(trasModificado.panelOculto, true, 'Un clic modificado no abre el panel.');
  assert.equal(trasModificado.seleccion, null);
  registrar('clic-modificado', modificado);

  /* Paso 4.4 — ni una selección de texto ni otro control de la fila abren la
     ficha: la fila solo se apropia del clic normal sobre su propio contenido. */
  const guardas = await pagina.evaluate(([selectorCelda, selectorAcciones]) => {
    const celda = document.querySelector(selectorCelda);
    const acciones = document.querySelector(selectorAcciones);
    if (!celda || !acciones) throw new Error('La fila del registro principal no tiene sus celdas.');
    const rango = document.createRange();
    rango.selectNodeContents(celda);
    const seleccion = window.getSelection();
    seleccion.removeAllRanges();
    seleccion.addRange(rango);
    const conSeleccion = new MouseEvent('click', {
      bubbles: true, cancelable: true, button: 0, detail: 1,
    });
    celda.dispatchEvent(conSeleccion);
    seleccion.removeAllRanges();
    const boton = document.createElement('button');
    boton.type = 'button';
    boton.id = 'control-prueba-fila';
    acciones.appendChild(boton);
    const conControl = new MouseEvent('click', {
      bubbles: true, cancelable: true, button: 0, detail: 1,
    });
    boton.dispatchEvent(conControl);
    boton.remove();
    return {
      seleccionCancelada: !conSeleccion.defaultPrevented,
      controlCancelado: !conControl.defaultPrevented,
    };
  }, [celdaMenor, celdaAcciones]);
  const trasGuardas = await estado();
  assert.equal(guardas.seleccionCancelada, true,
    'Un clic que cierra una selección de texto no debe ser interceptado.');
  assert.equal(guardas.controlCancelado, true,
    'La fila no puede apropiarse del clic de otro control.');
  assert.equal(trasGuardas.panelOculto, true,
    'Ni la selección de texto ni otro control pueden abrir la ficha.');
  assert.equal(trasGuardas.seleccion, null);
  registrar('guardas-de-fila', guardas);

  /* Paso 5 — A) formulario inválido (sin escritura) y relectura fallida. */
  await abrirFicha(hrefRegistro);
  await esperarDetalle();
  assert.equal((await estado()).formularioAsignacion, true);
  await instalarHooks('fallaLista');
  await pagina.selectOption('[data-beneficios-panel] select[name="funcionario"]', '');
  await enviarAsignacion();
  await pagina.waitForFunction(() => {
    const cuerpo = document.querySelector('[data-beneficios-cuerpo]');
    return Boolean(cuerpo && cuerpo.querySelectorAll('.emsg, .errorlist').length);
  }, undefined, { timeout: 20000 });
  await esperarAviso('No se pudo actualizar la lista');
  const invalido = await estado();
  assert.ok(invalido.errores > 0, 'Los errores de validación deben seguir visibles.');
  assert.ok(/No se pudo actualizar la lista/.test(invalido.aviso),
    'La relectura del listado fallida debe avisar de forma neutra.');
  assert.equal(/quedó registrada/i.test(invalido.aviso), false,
    'Un formulario con errores y una relectura fallida no pueden afirmar que la acción quedó registrada.');
  assert.equal(/no se guardó nada/i.test(invalido.aviso), false);
  assert.equal(invalido.formularioAsignacion, true, 'Los formularios del detalle deben seguir en el panel.');
  const sinEscritura = await detallePublico(cfg.recordUrl);
  assert.equal(sinEscritura.status, 200);
  assert.ok(sinEscritura.html.includes('Sin asignar'));
  assert.equal(sinEscritura.html.includes('Funcionario asignado:'), false,
    'La asignación inválida no puede escribir nada.');
  await restablecerHooks();
  registrar('formulario-invalido', { errores: invalido.errores, aviso: invalido.aviso });

  /* Paso 6 — B) POST real una vez y 403 de la redirección seguida. */
  await reiniciarPosts();
  await instalarHooks('post403');
  await pagina.click('loc=role:button[name="Validar"]');
  await esperarAviso('No se pudo confirmar el resultado');
  const incierto = await estado();
  assert.ok(/No se pudo confirmar el resultado de esta acción/.test(incierto.aviso),
    'El resultado debe declararse incierto.');
  assert.equal(/no se guardó nada/i.test(incierto.aviso), false,
    'Un 403 de la redirección seguida no autoriza afirmar que no se guardó nada.');
  assert.ok(incierto.avisoAcciones.includes('Volver a leer el estado'),
    'Debe ofrecerse la relectura segura.');
  const postsTrasPost = await pagina.evaluate(() => window.__panelPrueba.posts);
  assert.equal(postsTrasPost.length, 1, 'El POST real debe ejecutarse exactamente una vez.');
  assert.equal(postsTrasPost[0].estado, 200, 'La escritura original debe haber terminado.');
  await espera(1200);
  const postCount = await pagina.evaluate(() => window.__panelPrueba.postCount);
  assert.equal(postCount, 1, 'Un resultado incierto no puede repetir el POST automáticamente.');
  const confirmado = await detallePublico(cfg.recordUrl);
  assert.equal(confirmado.status, 200);
  assert.ok(confirmado.html.includes('Registrar entrega'),
    'El GET público independiente debe confirmar la escritura guardada.');
  assert.ok(confirmado.html.includes('Sin asignar'));
  await restablecerHooks();
  registrar('post-403', { posts: postsTrasPost, aviso: incierto.aviso });

  /* Paso 7 — C) relectura segura, GET del listado retenido y fallo obsoleto. */
  const codigoPrincipal = incierto.codigo;
  await instalarHooks('retieneLista');
  await pagina.focus('[data-beneficios-aviso] button');
  await pagina.keyboard.press('Enter');
  await esperarRetenido();
  await abrirFicha(hrefOtro);
  await esperarCodigoDistinto(codigoPrincipal);
  const trasCambio = await estado();
  assert.equal(trasCambio.seleccion, cfg.pkOtro);
  assert.equal(trasCambio.detalle, true);
  await liberar('rechazar');
  await espera(1500);
  const obsoleto = await estado();
  assert.equal(obsoleto.seleccion, cfg.pkOtro, 'La selección nueva debe mantenerse.');
  assert.equal(obsoleto.codigo !== codigoPrincipal, true);
  assert.equal(obsoleto.detalle, true);
  assert.equal(obsoleto.aviso, '', 'El fallo de una relectura obsoleta no puede tapar la ficha nueva.');
  assert.equal(obsoleto.avisoOculto, true);
  await restablecerHooks();
  registrar('relectura-obsoleta-fallo', { seleccion: obsoleto.seleccion });

  /* Paso 8 — C) éxito obsoleto del listado tras cambiar de fila. */
  const codigoOtro = obsoleto.codigo;
  await retenerRelecturaSegura();
  await abrirFicha(hrefRegistro);
  await esperarCodigoDistinto(codigoOtro);
  await pagina.evaluate(() => {
    const fila = document.querySelector('[data-beneficios-listado] [data-beneficios-fila]');
    if (!fila) throw new Error('El listado no tiene filas para marcar.');
    fila.dataset.pruebaMarca = 'vigente';
  });
  const htmlViejo = await pagina.evaluate(() => window.__panelPrueba.htmlInicial);
  await liberar('resolver', htmlViejo);
  await espera(1500);
  const despuesExito = await estado();
  assert.equal(despuesExito.seleccion, cfg.pkRegistro);
  assert.equal(despuesExito.detalle, true);
  assert.equal(despuesExito.aviso, '');
  assert.equal(despuesExito.avisoOculto, true);
  const marcaListado = await pagina.evaluate(() => Boolean(
    document.querySelector('[data-beneficios-listado] [data-beneficios-fila][data-prueba-marca="vigente"]')));
  assert.equal(marcaListado, true,
    'Una relectura obsoleta con éxito no puede reemplazar el listado vigente.');
  await restablecerHooks();
  registrar('relectura-obsoleta-exito', { seleccion: despuesExito.seleccion, marcaListado });

  /* Paso 9 — C) fallo obsoleto con el panel ya cerrado. */
  await retenerRelecturaSegura();
  await pagina.keyboard.press('Escape');
  const cerradoEnVuelo = await estado();
  assert.equal(cerradoEnVuelo.panelOculto, true);
  assert.equal(cerradoEnVuelo.cuerpoVacio, true);
  assert.equal(cerradoEnVuelo.focoEnlace, true);
  assert.equal(cerradoEnVuelo.avisoOculto, true);
  await liberar('rechazar');
  await espera(1500);
  const trasCierre = await estado();
  assert.equal(trasCierre.panelOculto, true);
  assert.equal(trasCierre.cuerpoVacio, true);
  assert.equal(trasCierre.aviso, '', 'Un fallo obsoleto no puede avisar con el panel cerrado.');
  const listaTrasFalloObsoleto = await pagina.evaluate(() => Boolean(
    document.querySelector('[data-beneficios-listado] [data-beneficios-fila][data-prueba-marca="vigente"]')));
  assert.equal(listaTrasFalloObsoleto, true,
    'El listado vigente no puede cambiar por una relectura obsoleta.');
  await restablecerHooks();
  registrar('cerrado-relectura-obsoleta', { panelOculto: trasCierre.panelOculto });

  /* Paso 10 — C) éxito obsoleto con el panel ya cerrado. */
  await abrirFicha(hrefOtro);
  await esperarDetalle();
  await retenerRelecturaSegura();
  await pagina.keyboard.press('Escape');
  const cerradoTrasExito = await estado();
  assert.equal(cerradoTrasExito.panelOculto, true);
  assert.equal(cerradoTrasExito.cuerpoVacio, true);
  await liberar('resolver', htmlViejo);
  await espera(1500);
  const trasExitoCerrado = await estado();
  assert.equal(trasExitoCerrado.panelOculto, true);
  assert.equal(trasExitoCerrado.cuerpoVacio, true);
  assert.equal(trasExitoCerrado.aviso, '');
  const listaTrasExitoObsoleto = await pagina.evaluate(() => Boolean(
    document.querySelector('[data-beneficios-listado] [data-beneficios-fila][data-prueba-marca="vigente"]')));
  assert.equal(listaTrasExitoObsoleto, true,
    'El listado vigente no puede cambiar por una relectura obsoleta con el panel cerrado.');
  await restablecerHooks();
  registrar('cerrado-relectura-obsoleta-exito', { panelOculto: trasExitoCerrado.panelOculto });

  /* Paso 11 — POST en vuelo: no se puede cerrar, cambiar de fila ni reenviar. */
  await reiniciarPosts();
  await abrirFicha(hrefOtro);
  await esperarDetalle();
  const opcion = await pagina.evaluate(() => {
    const select = document.querySelector('[data-beneficios-panel] select[name="funcionario"]');
    if (!select) throw new Error('La ficha no ofrece el selector de funcionario.');
    const valida = [...select.options].find((o) => o.value);
    if (!valida) throw new Error('El fixture no tiene funcionario de la delegación.');
    select.value = valida.value;
    return { valor: valida.value, texto: valida.textContent.trim() };
  });
  const codigoOcupado = (await estado()).codigo;
  await instalarHooks('retienePost');
  await enviarAsignacion();
  await esperarRetenido();
  const ocupado = await estado();
  assert.equal(ocupado.ariaBusy, 'true', 'El panel debe declararse ocupado durante el POST.');
  assert.equal(ocupado.panelOculto, false);
  await pagina.keyboard.press('Escape');
  await espera(400);
  const trasEscapeOcupado = await estado();
  assert.equal(trasEscapeOcupado.panelOculto, false, 'Un POST en vuelo bloquea cerrar.');
  assert.ok(/Espera a que termine/.test(trasEscapeOcupado.aviso));
  await abrirFicha(hrefRegistro);
  await espera(400);
  const trasIntentarCambiar = await estado();
  assert.equal(trasIntentarCambiar.seleccion, cfg.pkOtro, 'Un POST en vuelo bloquea cambiar de fila.');
  assert.equal(trasIntentarCambiar.codigo, codigoOcupado);
  await enviarAsignacion();
  await espera(600);
  const postsEnVuelo = await pagina.evaluate(() => ({
    total: window.__panelPrueba.postCount,
    detalle: window.__panelPrueba.posts,
  }));
  assert.equal(postsEnVuelo.total, 1, 'Con un POST en vuelo no se reenvía el formulario.');
  assert.equal(postsEnVuelo.detalle.length, 1);
  await liberar('resolver');
  await pagina.waitForFunction(() => document.querySelector('[data-beneficios-cuerpo]')
    .textContent.includes('Funcionario asignado:'), undefined, { timeout: 20000 });
  const asignado = await estado();
  assert.equal(asignado.seleccion, cfg.pkOtro);
  assert.equal(asignado.avisoOculto, true);
  assert.ok(asignado.texto.includes('Funcionario asignado:'));
  const asignadoPublico = await detallePublico(cfg.otherRecordUrl);
  assert.equal(asignadoPublico.status, 200);
  assert.ok(asignadoPublico.html.includes('Funcionario asignado:'),
    'La asignación hecha desde el panel debe quedar guardada.');
  await restablecerHooks();
  registrar('post-en-vuelo', { posts: postsEnVuelo.detalle, funcionario: opcion.texto });

  console.log(JSON.stringify({ resultado: 'ok', pasos }));
} catch (error) {
  console.error('Falló la regresión funcional del panel:', error && (error.stack || error.message));
  throw error;
} finally {
  try {
    await pagina.evaluate(() => {
      if (window.__panelPrueba) {
        window.fetch = window.__panelPrueba.original;
        document.removeEventListener('click', window.__panelPrueba.observarOrigen, true);
        delete window.__panelPrueba;
      }
    });
  } catch (error) {
    console.error('No se pudo retirar el arnés de fetch del panel:',
      error && (error.stack || error.message));
  }
}
