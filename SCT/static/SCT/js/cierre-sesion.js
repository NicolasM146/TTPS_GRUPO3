const formularioCierre = document.querySelector('[data-cierre-sesion]');
const dialogoCierre = formularioCierre?.querySelector('dialog');

if (dialogoCierre && typeof dialogoCierre.showModal === 'function') {
    formularioCierre.addEventListener('submit', (evento) => {
        if (!evento.submitter?.hasAttribute('data-confirmar-cierre')) {
            evento.preventDefault();
            dialogoCierre.showModal();
        }
    });
    dialogoCierre.querySelector('[data-cancelar-cierre]').addEventListener('click', () => {
        dialogoCierre.close();
    });
}
