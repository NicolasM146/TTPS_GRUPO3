(() => {
    const dialogo = document.getElementById('confirmar-transaccion');
    if (!dialogo?.showModal) return;

    const titulo = document.getElementById('titulo-confirmar-transaccion');
    const mensaje = document.getElementById('mensaje-confirmar-transaccion');
    const cancelar = dialogo.querySelector('[data-cancelar-transaccion]');
    const aceptar = dialogo.querySelector('[data-aceptar-transaccion]');
    let pendiente = null;

    const enfocarOpcionNo = () => {
        const enlace = document.querySelector('.formulario-gestion--confirmacion a[href]');
        if (enlace) {
            enlace.focus({ preventScroll: true });
            return true;
        }
        return false;
    };
    if (!enfocarOpcionNo()) {
        const observador = new MutationObserver(() => {
            if (enfocarOpcionNo()) observador.disconnect();
        });
        observador.observe(document.body, { childList: true, subtree: true });
    }

    document.addEventListener('submit', (evento) => {
        const formulario = evento.target;
        if (!(formulario instanceof HTMLFormElement) || formulario.method !== 'post') return;
        if (formulario.dataset.confirmacionAprobada === 'true') {
            delete formulario.dataset.confirmacionAprobada;
            return;
        }
        if (formulario.matches(
            '[data-cierre-sesion], [data-confirmacion-existente], [data-sin-confirmacion]',
        ) || formulario.closest('.formulario-gestion--confirmacion')
            || document.body.classList.contains('pagina-acceso')) return;

        evento.preventDefault();
        pendiente = { formulario, submitter: evento.submitter };
        titulo.textContent = formulario.dataset.confirmacionTitulo || '¿Confirmás esta acción?';
        mensaje.textContent = formulario.dataset.confirmacionMensaje
            || `Se enviará la acción «${evento.submitter?.textContent.trim() || 'Continuar'}». ¿Querés seguir?`;
        if (!dialogo.open) dialogo.showModal();
    });

    cancelar.addEventListener('click', () => {
        pendiente = null;
        dialogo.close();
    });

    aceptar.addEventListener('click', () => {
        const envio = pendiente;
        pendiente = null;
        dialogo.close();
        if (!envio?.formulario.isConnected || !envio.formulario.reportValidity()) return;
        envio.formulario.dataset.confirmacionAprobada = 'true';
        if (envio.submitter?.form === envio.formulario) {
            envio.formulario.requestSubmit(envio.submitter);
        } else {
            envio.formulario.requestSubmit();
        }
    });

    dialogo.addEventListener('cancel', () => {
        pendiente = null;
    });
})();
