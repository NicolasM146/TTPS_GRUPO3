(() => {
    const buscador = document.querySelector('[data-buscar-estudiante]');
    const turno = document.querySelector('[name="turno"]');
    const legajo = document.querySelector('input[name="legajo"]');
    const resultados = document.getElementById('resultados-estudiantes');
    const estado = document.querySelector('[data-estado-busqueda-estudiante]');
    const formularioFiltros = document.querySelector('[data-filtro-cambio-excepcional]');
    if (!buscador || !turno || !legajo || !resultados || !estado) return;

    let temporizador;
    let solicitud;

    function limpiarResultados() {
        resultados.replaceChildren();
        resultados.hidden = true;
        buscador.setAttribute('aria-expanded', 'false');
    }

    function limpiarSeleccion() {
        legajo.value = '';
        estado.textContent = '';
    }

    function actualizarEstadoTurno() {
        buscador.disabled = !turno.value;
        if (!turno.value) {
            buscador.value = '';
            limpiarSeleccion();
            limpiarResultados();
            estado.textContent = 'Elegí primero el turno de destino.';
        }
    }

    function parametrosBusqueda(termino) {
        const parametros = new URLSearchParams({
            q: termino,
            turno: turno.value,
        });
        for (const nombre of ['cursada', 'unidad', 'fecha']) {
            const campo = formularioFiltros?.querySelector(`[name="${nombre}"]`);
            if (campo?.value) parametros.set(nombre, campo.value);
        }
        return parametros;
    }

    async function buscar(termino, controlador) {
        try {
            const url = new URL(buscador.dataset.url, window.location.origin);
            url.search = parametrosBusqueda(termino);
            const respuesta = await fetch(url, {
                headers: { Accept: 'application/json' },
                signal: controlador.signal,
            });
            if (!respuesta.ok) throw new Error('No se pudo buscar estudiantes.');
            const datos = await respuesta.json();
            if (controlador.signal.aborted) return;

            resultados.replaceChildren();
            for (const estudiante of datos.resultados) {
                const boton = document.createElement('button');
                boton.type = 'button';
                boton.setAttribute('role', 'option');
                boton.setAttribute('aria-selected', 'false');
                boton.className = 'buscador-estudiante__opcion';
                boton.textContent = `${estudiante.nombre} · Legajo ${estudiante.legajo}`;
                boton.addEventListener('click', () => {
                    legajo.value = estudiante.legajo;
                    buscador.value = estudiante.nombre;
                    estado.textContent = `Seleccionado: ${estudiante.nombre} · Legajo ${estudiante.legajo}`;
                    limpiarResultados();
                });
                resultados.append(boton);
            }
            resultados.hidden = datos.resultados.length === 0;
            buscador.setAttribute('aria-expanded', String(datos.resultados.length > 0));
            estado.textContent = datos.resultados.length
                ? `${datos.resultados.length} resultados. Elegí un estudiante.`
                : 'No se encontraron estudiantes elegibles.';
        } catch (error) {
            if (error.name !== 'AbortError') {
                limpiarResultados();
                estado.textContent = 'No se pudo buscar estudiantes. Intentá nuevamente.';
            }
        }
    }

    buscador.addEventListener('input', () => {
        solicitud?.abort();
        clearTimeout(temporizador);
        limpiarSeleccion();
        limpiarResultados();
        const termino = buscador.value.trim();
        if (!turno.value) {
            estado.textContent = 'Elegí primero el turno de destino.';
            return;
        }
        if (termino.length < 2) {
            estado.textContent = 'Escribí al menos dos caracteres para buscar.';
            return;
        }
        estado.textContent = 'Buscando estudiantes…';
        temporizador = setTimeout(() => {
            solicitud = new AbortController();
            buscar(termino, solicitud);
        }, 250);
    });

    turno.addEventListener('change', () => {
        solicitud?.abort();
        clearTimeout(temporizador);
        buscador.value = '';
        limpiarSeleccion();
        limpiarResultados();
        actualizarEstadoTurno();
    });

    actualizarEstadoTurno();
})();
