document.addEventListener('click', (evento) => {
    const abrir = evento.target.closest('[data-confirmar-modal]');
    if (abrir) {
        const dialogo = document.getElementById(abrir.dataset.confirmarModal);
        if (dialogo?.showModal) dialogo.showModal();
        return;
    }

    const cerrar = evento.target.closest('[data-cerrar-modal]');
    if (cerrar) {
        document.getElementById(cerrar.dataset.cerrarModal)?.close();
    }
});
