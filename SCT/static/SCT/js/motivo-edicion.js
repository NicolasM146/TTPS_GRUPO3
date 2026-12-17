/* Muestra el motivo por el que un turno no se puede editar, sin salir del listado. */
(function () {
    'use strict';
    document.addEventListener('click', function (evento) {
        var boton = evento.target.closest('[data-motivo-edicion]');
        if (!boton) { return; }
        var id = boton.getAttribute('aria-controls');
        var mensaje = id ? document.getElementById(id) : null;
        if (!mensaje) { return; }
        var abrir = mensaje.hidden;
        mensaje.hidden = !abrir;
        boton.setAttribute('aria-expanded', String(abrir));
        if (abrir) {
            if (boton._cierreMotivo) {
                window.clearTimeout(boton._cierreMotivo);
            }
            boton._cierreMotivo = window.setTimeout(function () {
                mensaje.hidden = true;
                boton.setAttribute('aria-expanded', 'false');
                boton._cierreMotivo = null;
            }, 4000);
        }
    });
})();
