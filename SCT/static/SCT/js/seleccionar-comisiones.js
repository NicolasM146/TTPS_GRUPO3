(() => {
    const maestro = document.getElementById('comisiones-todas');
    if (!maestro) return;

    const contenedor = maestro.closest('.campo-creacion__control');
    const checks = Array.from(contenedor.querySelectorAll('input[name="comisiones"]'));
    const etiqueta = maestro.parentElement.querySelector('[data-texto-seleccionar-todas]');

    const actualizarEstado = () => {
        const seleccionadas = checks.filter((check) => check.checked).length;
        maestro.checked = checks.length > 0 && seleccionadas === checks.length;
        maestro.indeterminate = seleccionadas > 0 && seleccionadas < checks.length;
        etiqueta.textContent = maestro.checked ? 'Deseleccionar todas' : 'Seleccionar todas';
    };

    maestro.addEventListener('change', () => {
        checks.forEach((check) => { check.checked = maestro.checked; });
        maestro.indeterminate = false;
        actualizarEstado();
    });

    checks.forEach((check) => check.addEventListener('change', actualizarEstado));
    actualizarEstado();
})();
