document.addEventListener('click', (evento) => {
    const boton = evento.target.closest('[data-detalle]');
    if (!boton) return;

    const fila = document.getElementById(boton.dataset.detalle);
    if (!fila) return;

    const abierta = !fila.hidden;
    fila.hidden = abierta;
    boton.setAttribute('aria-expanded', String(!abierta));
    boton.textContent = abierta ? 'Ver detalle' : 'Ocultar detalle';
});
