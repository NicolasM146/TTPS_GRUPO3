const formularioBusqueda = document.querySelector('[data-busqueda-dinamica]');

if (formularioBusqueda) {
    let espera;
    let solicitud;

    function actualizarResultados() {
        clearTimeout(espera);
        solicitud?.abort();
        espera = setTimeout(async () => {
            solicitud = new AbortController();
            const url = new URL(formularioBusqueda.action || window.location.href);
            url.search = '';
            for (const [nombre, valor] of new FormData(formularioBusqueda)) {
                if (valor.trim()) url.searchParams.append(nombre, valor.trim());
            }
            try {
                const respuesta = await fetch(url, { signal: solicitud.signal });
                if (!respuesta.ok) throw new Error('No se pudo actualizar la búsqueda');
                const documento = new DOMParser().parseFromString(await respuesta.text(), 'text/html');
                const id = formularioBusqueda.dataset.busquedaDinamica;
                const resultados = documento.getElementById(id);
                if (!resultados) throw new Error('No se encontraron resultados');
                document.getElementById(id).replaceWith(resultados);
                document.dispatchEvent(new Event('sct:actualizar-tabla'));
                window.history.replaceState(null, '', url);
            } catch (error) {
                if (error.name !== 'AbortError') formularioBusqueda.requestSubmit();
            }
        }, 300);
    }

    function actualizarResumen() {
        const resumen = formularioBusqueda.querySelector('[data-resumen-catedras]');
        if (!resumen) return;
        const cantidad = formularioBusqueda.querySelectorAll('input[name="catedras"]:checked').length;
        resumen.textContent = cantidad ? `${cantidad} seleccionada${cantidad === 1 ? '' : 's'}` : 'Seleccionar cátedras';
    }

    function actualizarResumenRol() {
        const resumen = formularioBusqueda.querySelector('[data-resumen-rol]');
        if (!resumen) return;
        const seleccionado = formularioBusqueda.querySelector('input[name="rol"]:checked');
        resumen.textContent = seleccionado ? seleccionado.parentElement.textContent.trim() : 'Todos los roles';
    }

    actualizarResumenRol();
    formularioBusqueda.addEventListener('change', actualizarResumenRol);
    actualizarResumen();
    formularioBusqueda.addEventListener('input', actualizarResultados);
    formularioBusqueda.addEventListener('change', actualizarResultados);
    formularioBusqueda.addEventListener('change', actualizarResumen);
}
