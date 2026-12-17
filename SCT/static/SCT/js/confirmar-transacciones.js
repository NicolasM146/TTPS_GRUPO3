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

    const limpiarPendiente = () => {
        if (pendiente?.formulario) {
            delete pendiente.formulario.dataset.confirmacionPaso;
        }
        pendiente = null;
    };

    // El tono puede declararse en el formulario o en el botón que dispara el envío.
    const aplicarTono = (tono) => {
        const peligro = tono === 'peligro';
        const advertencia = tono === 'advertencia';
        aceptar.classList.toggle('boton--primario', !peligro && !advertencia);
        aceptar.classList.toggle('boton--peligro-solid', peligro);
        aceptar.classList.toggle('boton--advertencia-solid', advertencia);
    };

    document.addEventListener('submit', (evento) => {
        const formulario = evento.target;
        if (!(formulario instanceof HTMLFormElement) || formulario.method !== 'post') return;
        if (formulario.dataset.confirmacionAprobada === 'true') {
            delete formulario.dataset.confirmacionAprobada;
            return;
        }
        if (formulario.matches(
            '[data-cierre-sesion], [data-confirmacion-existente], [data-sin-confirmacion]',
        ) || (
            formulario.closest('.formulario-gestion--confirmacion')
            && formulario.dataset.confirmacionModal !== 'true'
        )
            || document.body.classList.contains('pagina-acceso')) return;

        evento.preventDefault();
        delete formulario.dataset.confirmacionPaso;
        const origen = evento.submitter || formulario;
        pendiente = { formulario, submitter: evento.submitter };
        titulo.textContent = origen.dataset.confirmacionTitulo
            || formulario.dataset.confirmacionTitulo || '¿Confirmás esta acción?';
        mensaje.textContent = origen.dataset.confirmacionMensaje
            || formulario.dataset.confirmacionMensaje
            || `Se enviará la acción «${evento.submitter?.textContent.trim() || 'Continuar'}». ¿Querés seguir?`;
        aplicarTono(origen.dataset.confirmacionTono || formulario.dataset.confirmacionTono);
        if (!dialogo.open) dialogo.showModal();
    });

    cancelar.addEventListener('click', () => {
        limpiarPendiente();
        dialogo.close();
    });

    aceptar.addEventListener('click', () => {
        const envio = pendiente;
        if (!envio?.formulario.isConnected) {
            limpiarPendiente();
            dialogo.close();
            return;
        }
        if (
            envio.formulario.dataset.confirmacionDobleMensaje
            && envio.formulario.dataset.confirmacionPaso !== '2'
        ) {
            envio.formulario.dataset.confirmacionPaso = '2';
            titulo.textContent = envio.formulario.dataset.confirmacionDobleTitulo || '¿Confirmás por segunda vez?';
            mensaje.textContent = envio.formulario.dataset.confirmacionDobleMensaje;
            cancelar.focus({ preventScroll: true });
            return;
        }
        limpiarPendiente();
        dialogo.close();
        if (!envio.formulario.reportValidity()) return;
        const campoAnticipada = envio.formulario.querySelector('input[name="confirmacion_anticipada"]');
        if (campoAnticipada) {
            campoAnticipada.value = '1';
        }
        envio.formulario.dataset.confirmacionAprobada = 'true';
        if (envio.submitter?.form === envio.formulario) {
            envio.formulario.requestSubmit(envio.submitter);
        } else {
            envio.formulario.requestSubmit();
        }
    });

    dialogo.addEventListener('cancel', () => {
        limpiarPendiente();
    });
})();
