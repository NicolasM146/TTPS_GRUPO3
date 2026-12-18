document.addEventListener('click', (evento) => {
    const desplegar = evento.target.closest('[data-desplegar-acciones]');
    if (desplegar) {
        const opciones = document.getElementById(desplegar.dataset.desplegarAcciones);
        const visible = opciones?.hidden;
        if (opciones) opciones.hidden = !visible;
        desplegar.setAttribute('aria-expanded', String(visible));
        return;
    }
    const abrir = evento.target.closest('[data-confirmar-modal]');
    if (abrir) {
        const dialogo = document.getElementById(abrir.dataset.confirmarModal);
        const dialogoActual = abrir.closest('dialog');
        if (dialogoActual && dialogoActual !== dialogo) dialogoActual.close();
        if (dialogo?.showModal) dialogo.showModal();
        return;
    }

    const cerrar = evento.target.closest('[data-cerrar-modal]');
    if (cerrar) {
        document.getElementById(cerrar.dataset.cerrarModal)?.close();
    }
});
