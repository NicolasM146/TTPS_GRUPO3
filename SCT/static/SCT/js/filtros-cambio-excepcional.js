(() => {
    const form = document.querySelector('[data-filtro-cambio-excepcional]');
    if (!form) return;

    const cursada = form.querySelector('[name="cursada"]');
    const unidad = form.querySelector('[name="unidad"]');
    const fecha = form.querySelector('[name="fecha"]');
    const turno = document.querySelector('[name="turno"]');
    const cursadaPost = document.querySelector('[data-filtro-excepcional-post="cursada"]');
    const unidadPost = document.querySelector('[data-filtro-excepcional-post="unidad"]');
    const fechaPost = document.querySelector('[data-filtro-excepcional-post="fecha"]');
    if (!cursada || !unidad || !fecha || !turno) return;

    function filtrar(select, coincide) {
        Array.from(select.options).forEach((opcion) => {
            if (!opcion.value) return;
            const visible = coincide(opcion);
            opcion.hidden = !visible;
            opcion.disabled = !visible;
        });
        const seleccionada = select.options[select.selectedIndex];
        if (seleccionada?.value && seleccionada.disabled) select.value = '';
    }

    function actualizar() {
        const cursadaId = cursada.value;
        if (cursadaPost) cursadaPost.value = cursadaId;
        filtrar(unidad, (opcion) => (
            !cursadaId || opcion.dataset.cursada === cursadaId
        ));

        const unidadId = unidad.value;
        if (unidadPost) unidadPost.value = unidadId;
        if (fechaPost) fechaPost.value = fecha.value;
        filtrar(turno, (opcion) => (
            (!cursadaId || opcion.dataset.cursada === cursadaId)
            && (!unidadId || opcion.dataset.unidad === unidadId)
            && (!fecha.value || opcion.dataset.fecha === fecha.value)
        ));
    }

    function aplicarFiltro() {
        actualizar();
        form.requestSubmit();
    }

    cursada.addEventListener('change', aplicarFiltro);
    unidad.addEventListener('change', aplicarFiltro);
    fecha.addEventListener('change', aplicarFiltro);
    actualizar();
})();
