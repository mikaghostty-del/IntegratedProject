const form = document.querySelector('[data-habilitaciones]');
const contenedor = form?.querySelector('[data-filtro-funcionarios]');
const opciones = form?.querySelectorAll('#habilitaciones-funcionarios [data-opcion]');

if (contenedor && opciones.length) {
  const filtro = contenedor.querySelector('input');
  const estado = form.querySelector('[data-filtro-estado]');
  const normalizar = (texto) => texto.normalize('NFD')
    .replace(/\p{M}/gu, '').toLocaleLowerCase('es').trim();

  function filtrar() {
    const consulta = normalizar(filtro.value);
    let coincidencias = 0;
    for (const opcion of opciones) {
      opcion.hidden = !normalizar(opcion.textContent).includes(consulta);
      if (!opcion.hidden) coincidencias += 1;
    }
    estado.textContent = consulta && !coincidencias ? 'No se encontraron funcionarios.' : '';
  }

  contenedor.hidden = false;
  filtro.addEventListener('input', filtrar);
  filtro.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter' && !evento.isComposing) evento.preventDefault();
  });
  form.addEventListener('reset', () => requestAnimationFrame(filtrar));
}
