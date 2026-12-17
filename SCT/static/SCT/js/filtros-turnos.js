/* Filtros de turnos: cátedra → unidad → tipo de actividad. */
(function () {
    'use strict';
    var form = document.querySelector('[data-filtro-turnos]');
    if (!form) { return; }

    function campo(nombre) {
        return form.querySelector('[name="' + nombre + '"]');
    }

    // Muestra solo las opciones que cumplen la condición; si la elegida deja de valer, la limpia.
    function filtrar(select, cumple) {
        Array.prototype.forEach.call(select.options, function (opcion) {
            if (!opcion.value) { return; }
            var ok = cumple(opcion);
            opcion.hidden = !ok;
            opcion.disabled = !ok;
        });
        var elegida = select.options[select.selectedIndex];
        if (elegida && elegida.value && elegida.disabled) { select.value = ''; }
    }

    var catedra = campo('catedra');
    var unidad = campo('unidad');
    var tipo = campo('tipo');

    function actualizar() {
        var catedraId = catedra ? catedra.value : '';

        if (unidad) {
            filtrar(unidad, function (opcion) {
                return !catedraId || opcion.dataset.catedra === catedraId;
            });
        }

        var unidadId = unidad ? unidad.value : '';
        if (tipo) {
            filtrar(tipo, function (opcion) {
                if (unidadId) {
                    return (opcion.dataset.unidades || '').split(',').indexOf(unidadId) !== -1;
                }
                if (catedraId) {
                    return (opcion.dataset.catedras || '').split(',').indexOf(catedraId) !== -1;
                }
                return true;
            });
        }
    }

    if (catedra) { catedra.addEventListener('change', actualizar); }
    if (unidad) { unidad.addEventListener('change', actualizar); }
    actualizar();
})();
