/* Asignación de docentes (RF22): filas materia → comisión → unidad (+ modalidad y turno). */
(function () {
    'use strict';
    var contenedor = document.querySelector('[data-filas]');
    if (!contenedor) { return; }
    var total = document.querySelector('input[name="filas-TOTAL_FORMS"]');
    var plantilla = document.getElementById('plantilla-fila');
    var botonAgregar = document.querySelector('[data-agregar-fila]');
    var docente = document.querySelector('select[name="docente"]');
    var aviso = document.querySelector('[data-aviso-docente]');

    // Materias en las que el docente elegido está dado de alta (null si no hay docente).
    function materiasDelDocente() {
        if (!docente || !docente.value) { return null; }
        var opcion = docente.options[docente.selectedIndex];
        return (opcion.dataset.catedras || '').split(',').filter(Boolean);
    }

    function avisar() {
        var materias = materiasDelDocente();
        if (aviso) { aviso.hidden = !(materias && materias.length === 0); }
    }

    function campo(fila, nombre) {
        return fila.querySelector('[name$="-' + nombre + '"]');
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

    function actualizar(fila) {
        var selectCatedra = campo(fila, 'catedra');
        var materias = materiasDelDocente();
        filtrar(selectCatedra, function (o) { return !!materias && materias.indexOf(o.value) !== -1; });
        selectCatedra.disabled = !materias || materias.length === 0;
        var catedra = selectCatedra.value;
        var comision = campo(fila, 'comision');
        var unidad = campo(fila, 'unidad');
        var turno = campo(fila, 'turno');
        var rotativa = campo(fila, 'modalidad').value === 'rotativa';

        filtrar(comision, function (o) { return o.dataset.catedra === catedra; });
        filtrar(unidad, function (o) { return o.dataset.catedra === catedra; });
        comision.disabled = !catedra;
        unidad.disabled = !catedra;

        var contenedorTurno = turno.closest('[data-campo]');
        contenedorTurno.hidden = !rotativa;
        if (!rotativa) { turno.value = ''; }
        filtrar(turno, function (o) {
            var comisiones = (o.dataset.comisiones || '').split(',');
            return o.dataset.catedra === catedra
                && o.dataset.unidad === unidad.value
                && (!comision.value || comisiones.indexOf(comision.value) !== -1);
        });
        turno.disabled = !rotativa || !catedra || !unidad.value;
    }

    // Django espera índices consecutivos: se renumeran al agregar o quitar filas.
    function renumerar() {
        var filas = contenedor.querySelectorAll('[data-fila]');
        Array.prototype.forEach.call(filas, function (fila, i) {
            Array.prototype.forEach.call(fila.querySelectorAll('[name],[id],[for]'), function (el) {
                ['name', 'id', 'for'].forEach(function (atributo) {
                    if (el.hasAttribute(atributo)) {
                        el.setAttribute(
                            atributo,
                            el.getAttribute(atributo).replace(/filas-(\d+|__prefix__)-/, 'filas-' + i + '-')
                        );
                    }
                });
            });
            var numero = fila.querySelector('[data-numero-fila]');
            if (numero) { numero.textContent = i + 1; }
            var quitar = fila.querySelector('[data-quitar-fila]');
            if (quitar) { quitar.hidden = filas.length === 1; }
        });
        total.value = filas.length;
    }

    function agregar() {
        var fragmento = plantilla.content.cloneNode(true);
        contenedor.appendChild(fragmento);
        renumerar();
        var filas = contenedor.querySelectorAll('[data-fila]');
        actualizar(filas[filas.length - 1]);
    }

    contenedor.addEventListener('change', function (evento) {
        var fila = evento.target.closest('[data-fila]');
        if (fila) { actualizar(fila); }
    });
    contenedor.addEventListener('click', function (evento) {
        var boton = evento.target.closest('[data-quitar-fila]');
        if (!boton) { return; }
        var fila = boton.closest('[data-fila]');
        if (contenedor.querySelectorAll('[data-fila]').length > 1) {
            fila.remove();
            renumerar();
        }
    });
    botonAgregar.addEventListener('click', agregar);
    if (docente) {
        docente.addEventListener('change', function () {
            avisar();
            Array.prototype.forEach.call(contenedor.querySelectorAll('[data-fila]'), actualizar);
        });
    }

    // Antes de enviar se habilitan los campos para que viajen con el formulario.
    document.querySelector('[data-asignaciones]').addEventListener('submit', function () {
        Array.prototype.forEach.call(contenedor.querySelectorAll('select:disabled'), function (s) {
            s.disabled = false;
        });
    });

    renumerar();
    avisar();
    Array.prototype.forEach.call(contenedor.querySelectorAll('[data-fila]'), actualizar);
})();
