/* Autocompletado comunal visible (T2, S2): mejora progresiva con controles
   nativos (input + datalist), que funcionan con teclado y lectores de
   pantalla. Sin JavaScript, los campos manuales del formulario (contacto y
   junta de vecinos) son el respaldo completo. El servidor re-valida los ids
   del vínculo con el alcance del catálogo; aquí nunca se inyecta HTML del
   catálogo (textContent y value de nodos creados) y el teléfono solo se llena
   si el campo manual está vacío, sin sobrescribir lo escrito. */
"use strict";
const raizVinculo = document.querySelector("[data-vinculo-comunal]");
if (raizVinculo) {
  const formulario = raizVinculo.closest("form");
  const idOrganizacion = formulario ? formulario.elements.organizacion_id : null;
  const idContacto = formulario ? formulario.elements.contacto_persona_id : null;
  const contactoManual = formulario ? formulario.elements.contacto : null;
  const telefono = formulario ? formulario.elements.telefono : null;
  // Territorio opcional (T8, S9): con organización del catálogo se completa
  // con su territorio canónico y queda fijo; sin vínculo vuelve a editarse y
  // conserva el dato escrito a mano.
  const territorio = formulario ? formulario.elements.territorio : null;
  const organizacion = document.getElementById("vinculo-organizacion");
  const listaOrganizaciones = document.getElementById("vinculo-lista-organizaciones");
  const contactoVinculo = document.getElementById("vinculo-contacto");
  const listaContactos = document.getElementById("vinculo-lista-contactos");
  const bloqueContacto = document.getElementById("vinculo-contacto-bloque");
  const estado = raizVinculo.querySelector("[data-vinculo-estado]");
  const urlOrganizaciones = raizVinculo.dataset.sugerenciasOrg;
  const urlContactos = raizVinculo.dataset.sugerenciasContactos;

  if (idOrganizacion && idContacto && organizacion && listaOrganizaciones &&
      contactoVinculo && listaContactos && bloqueContacto && urlOrganizaciones && urlContactos) {
    const normaliza = (texto) => texto.replace(/\s+/g, " ").trim();
    const organizacionesPorNombre = new Map();
    const contactosPorNombre = new Map();
    let ordenOrganizaciones = 0;
    let ordenContactos = 0;
    let temporizadorOrganizaciones = null;
    let temporizadorContactos = null;

    const avisa = (mensaje) => { if (estado) estado.textContent = mensaje; };

    async function pide(url, termino) {
      const respuesta = await fetch(url + "?q=" + encodeURIComponent(termino), {
        headers: { Accept: "application/json" },
      });
      if (!respuesta.ok) throw new Error("sugerencias: HTTP " + respuesta.status);
      const datos = await respuesta.json();
      if (!datos || !Array.isArray(datos.resultados)) {
        throw new Error("sugerencias: formato inesperado");
      }
      return datos.resultados;
    }

    function llena(lista, filas) {
      // Sin inyectar HTML del catálogo: option nodos con value de texto.
      lista.textContent = "";
      for (const fila of filas) {
        const opcion = document.createElement("option");
        opcion.value = fila.nombre;
        lista.appendChild(opcion);
      }
    }

    function abreContactos() {
      bloqueContacto.hidden = false;
      contactosPorNombre.clear();
      listaContactos.textContent = "";
      idContacto.value = "";
      avisa("Organización vinculada: elija o escriba la persona de contacto (opcional).");
    }

    function copiaTerritorio(fila) {
      if (!territorio || !fila || !fila.territorio) return;
      // Sin truncar en silencio: si el valor no cabe en el campo, el servidor
      // sigue siendo quien decide y el texto queda como estaba.
      if (territorio.maxLength < 0 || fila.territorio.length <= territorio.maxLength) {
        territorio.value = fila.territorio;
        territorio.readOnly = true;
      }
    }

    function liberaTerritorio() {
      if (territorio) territorio.readOnly = false;
    }

    function cierraContactos() {
      idOrganizacion.value = "";
      idContacto.value = "";
      bloqueContacto.hidden = true;
      contactosPorNombre.clear();
      listaContactos.textContent = "";
      liberaTerritorio();
    }

    function eligeOrganizacion() {
      const fila = organizacionesPorNombre.get(normaliza(organizacion.value));
      if (fila) {
        idOrganizacion.value = String(fila.id);
        abreContactos();
        copiaTerritorio(fila);
      } else {
        cierraContactos();
      }
    }

    async function buscaOrganizaciones() {
      const termino = normaliza(organizacion.value);
      const orden = ++ordenOrganizaciones;
      if (termino.length < 2) {
        listaOrganizaciones.textContent = "";
        return;
      }
      try {
        const filas = await pide(urlOrganizaciones, termino);
        if (orden !== ordenOrganizaciones) return; // respuesta vencida: se ignora
        organizacionesPorNombre.clear();
        for (const fila of filas) organizacionesPorNombre.set(fila.nombre, fila);
        llena(listaOrganizaciones, filas);
        if (filas.length === 0) avisa("Sin coincidencias: complete los datos a mano abajo.");
      } catch (error) {
        if (orden !== ordenOrganizaciones) return;
        avisa("No se pudieron cargar sugerencias: complete los datos a mano.");
      }
    }

    function eligeContacto() {
      const elegido = contactosPorNombre.get(normaliza(contactoVinculo.value));
      if (elegido) {
        idContacto.value = String(elegido.id);
        // No sobrescribir datos escritos ni truncar los datos del catálogo.
        if (contactoManual && !contactoManual.value &&
            (contactoManual.maxLength < 0 || elegido.nombre.length <= contactoManual.maxLength)) {
          contactoManual.value = elegido.nombre;
        }
        if (telefono && !telefono.value && elegido.telefono &&
            (telefono.maxLength < 0 || elegido.telefono.length <= telefono.maxLength)) {
          telefono.value = elegido.telefono;
        }
      } else {
        idContacto.value = "";
      }
    }

    async function buscaContactos() {
      const id = idOrganizacion.value;
      const termino = normaliza(contactoVinculo.value);
      const orden = ++ordenContactos;
      if (!id || termino.length < 2) {
        listaContactos.textContent = "";
        return;
      }
      try {
        const filas = await pide(urlContactos.replace("/0/", "/" + id + "/"), termino);
        if (orden !== ordenContactos) return; // respuesta vencida: se ignora
        contactosPorNombre.clear();
        for (const fila of filas) {
          contactosPorNombre.set(fila.nombre, fila);
        }
        llena(listaContactos, filas);
      } catch (error) {
        if (orden !== ordenContactos) return;
        avisa("No se pudieron cargar contactos: escríbalos a mano.");
      }
    }

    organizacion.addEventListener("input", () => {
      clearTimeout(temporizadorOrganizaciones);
      eligeOrganizacion();
      temporizadorOrganizaciones = setTimeout(buscaOrganizaciones, 250);
    });
    organizacion.addEventListener("change", () => {
      clearTimeout(temporizadorOrganizaciones);
      eligeOrganizacion();
      buscaOrganizaciones();
    });
    contactoVinculo.addEventListener("input", () => {
      clearTimeout(temporizadorContactos);
      eligeContacto();
      temporizadorContactos = setTimeout(buscaContactos, 250);
    });
    contactoVinculo.addEventListener("change", () => {
      clearTimeout(temporizadorContactos);
      eligeContacto();
      buscaContactos();
    });

    // Tras un POST rechazado, el id elegido persiste en el campo oculto: la
    // persona de contacto vuelve a estar disponible sin repetir la búsqueda.
    if (idOrganizacion.value) {
      bloqueContacto.hidden = false;
      avisa("Organización vinculada: continúe o busque otra para corregir.");
    }
  }
}
