(() => {
  const normalizar = (texto) =>
    texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

  document.querySelectorAll("[data-selector-catedras]").forEach((selector) => {
    const todas = selector.querySelector("[data-todas-catedras]");
    const buscador = selector.querySelector("[data-buscar-catedra]");
    const resumen = selector.querySelector("[data-resumen-catedras]");
    const sinCoincidencias = selector.querySelector("[data-sin-coincidencias]");
    const opciones = () => [...selector.querySelectorAll("[data-lista-catedras] input[type=checkbox]")];
    const nombreDe = (opcion) => opcion.closest("label").textContent.trim();

    function sincronizar() {
      const lista = opciones();
      const marcadas = lista.filter((o) => o.checked);
      todas.checked = lista.length > 0 && marcadas.length === lista.length;
      if (!lista.length || !marcadas.length) {
        resumen.textContent = "Ninguna cátedra";
      } else if (marcadas.length === lista.length) {
        resumen.textContent = "Todas las cátedras";
      } else if (marcadas.length === 1) {
        resumen.textContent = nombreDe(marcadas[0]);
      } else {
        resumen.textContent = `${marcadas.length} cátedras`;
      }
    }

    selector.addEventListener("change", (evento) => {
      if (evento.target === todas) {
        // Activo: marca todas. Inactivo: desmarca todas.
        opciones().forEach((o) => { o.checked = todas.checked; });
      }
      sincronizar();
    });

    // Buscador: coincidencia en cualquier parte del nombre, sin tildes ni mayúsculas.
    // No tiene "name" (no se envía) y no debe disparar la búsqueda dinámica del padrón.
    buscador.addEventListener("input", (evento) => {
      evento.stopPropagation();
      const consulta = normalizar(buscador.value);
      let visibles = 0;
      opciones().forEach((o) => {
        const coincide = !consulta || normalizar(nombreDe(o)).includes(consulta);
        o.closest("label").hidden = !coincide;
        if (coincide) visibles += 1;
      });
      if (sinCoincidencias) sinCoincidencias.hidden = visibles > 0;
    });
    buscador.addEventListener("change", (evento) => evento.stopPropagation());
    buscador.addEventListener("keydown", (evento) => {
      if (evento.key === "Enter") evento.preventDefault();
    });

    // Primera visita (sin filtro aplicado en la URL): todas las cátedras marcadas.
    if (!new URLSearchParams(window.location.search).has("f")) {
      opciones().forEach((o) => { o.checked = true; });
    }
    sincronizar();
  });
})();