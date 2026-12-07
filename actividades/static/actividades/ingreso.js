/* Mejora progresiva: el servidor conserva la validación y el guardado. */
"use strict";
const formularioIngreso = document.getElementById("ingreso-form");
if (formularioIngreso && formularioIngreso.dataset.modo !== "realizada") {
  const fecha = formularioIngreso.elements.fecha;
  if (fecha) {
  // Fecha con el calendario nativo previo (S7); el mínimo semanal lo da el
  // servidor y el atributo ``min`` del control, y el servidor valida.
  const contacto = formularioIngreso.elements.contacto;
  const guardar = document.getElementById("ingreso-guardar");
  const tubo = document.getElementById("ingreso-tubo");
  const resultado = document.getElementById("ingreso-resultado");
  const etiquetaAccion = formularioIngreso.querySelector('label[for="id_accion"]');
  const actualizarDestino = () => {
    const valida = Boolean(fecha.value) && !fecha.validity.badInput;
    const futura = valida && fecha.value > formularioIngreso.dataset.hoy;
    contacto.required = futura;
    // La etiqueta del avance cambia con el destino; solo texto, sin reglas.
    if (etiquetaAccion && etiquetaAccion.firstChild) {
      etiquetaAccion.firstChild.nodeValue =
        !valida ? "Acción / avance " : futura ? "Avance inicial " : "Acción realizada ";
    }
    for (const grupo of formularioIngreso.querySelectorAll("[data-futuro]")) {
      // Una fecha vacía permite preparar los datos; nunca se borran al alternar.
      grupo.hidden = valida && !futura;
      for (const control of grupo.querySelectorAll("input, select, textarea")) {
        control.disabled = valida && !futura;
      }
    }
    for (const grupo of formularioIngreso.querySelectorAll("fieldset")) {
      const campos = Array.from(grupo.querySelectorAll(".ingreso-campo"));
      grupo.hidden = campos.length > 0 && campos.every((campo) => campo.hidden);
    }
    guardar.hidden = futura;
    tubo.textContent = futura ? "Ingresar solicitud al Tubo" : "Guardar e ingresar al Tubo";
    tubo.classList.toggle("sec", !futura);
    // S7: sin la tarjeta de destino; el modo de la fecha queda reflejado en
    // el botón y en el pie, que son los únicos elementos que este script
    // actualiza (ningún otro elemento depende del banner retirado).
    resultado.textContent = futura ? "Ingresar solicitud al Tubo no crea una actividad cumplida." :
      "Guardar actividad: solo en Mis actividades. Guardar e ingresar al Tubo: también visible en el Tubo.";
  };
  fecha.addEventListener("input", actualizarDestino);
  fecha.addEventListener("change", actualizarDestino);
  actualizarDestino();
  }
}
/* Foco solo después de un envío rechazado, nunca al cambiar la fecha. */
const resumenIngreso = document.getElementById("ingreso-errores");
if (resumenIngreso) resumenIngreso.focus();

/* Resumen en vivo del ingreso del funcionario (T4, S4). Este script solo
   carga en la página de registro: muestra solo el estado real —el ítem
   elegido, la evidencia adjuntada de verdad y el vínculo comunal que ya
   valida el servidor— sin inventar porcentajes, archivos ni puntos. */
const resumenRegistro = document.getElementById("ingreso-resumen");
if (resumenRegistro && formularioIngreso) {
  const filaItem = resumenRegistro.querySelector('[data-resumen="item"]');
  const filaEvidencia = resumenRegistro.querySelector('[data-resumen="evidencia"]');
  const selectItem = document.getElementById("id_item");
  const entradaFoto = document.getElementById("id_foto");
  const nombreAdjunto = document.getElementById("ingreso-adjunto-nombre");

  if (filaItem && selectItem) {
    selectItem.addEventListener("change", () => {
      const elegido = selectItem.selectedIndex >= 0 ? selectItem.selectedOptions[0].text : "";
      filaItem.textContent = elegido || "—";
    });
  }
  if (filaEvidencia && entradaFoto) {
    const actualizaEvidencia = () => {
      const real = entradaFoto.files.length ? entradaFoto.files[0].name : "";
      if (nombreAdjunto) nombreAdjunto.textContent = real;
      filaEvidencia.textContent = real || "Sin evidencia adjunta";
    };
    entradaFoto.addEventListener("change", actualizaEvidencia);
  }

  // Estado real del vínculo comunal: sigue el campo oculto (id_organizacion_id)
  // que el servidor valida; se lee con un respiro para ver el valor final
  // seteado por el autocompletado en el mismo evento.
  const indicador = document.getElementById("ingreso-vinculo-indicador");
  const idOrganizacion = formularioIngreso.elements.organizacion_id;
  const organizacionVisible = document.getElementById("vinculo-organizacion");
  if (indicador && idOrganizacion && organizacionVisible) {
    const actualizaIndicador = () => {
      const vinculada = Boolean(idOrganizacion.value);
      indicador.hidden = !vinculada;
      if (vinculada) {
        const nombre = organizacionVisible.value.replace(/\s+/g, " ").trim().slice(0, 200);
        indicador.textContent = nombre
          ? `Organización comunal vinculada: ${nombre}`
          : "Organización comunal vinculada";
      }
    };
    const despues = () => setTimeout(actualizaIndicador, 0);
    organizacionVisible.addEventListener("input", despues);
    organizacionVisible.addEventListener("change", despues);
    actualizaIndicador();
  }
}
