/* Asignación de docentes (RF22): filas cursada → comisiones → unidades (+ modalidad y turno). */
(function () {
    'use strict';
    var contenedor = document.querySelector('[data-filas]');
    if (!contenedor) { return; }
    var total = document.querySelector('input[name="filas-TOTAL_FORMS"]');
    var plantilla = document.getElementById('plantilla-fila');
    var botonAgregar = document.querySelector('[data-agregar-fila]');
    var docente = document.querySelector('select[name="docente"]');
    var aviso = document.querySelector('[data-aviso-docente]');

    // Cátedras en las que el docente elegido está dado de alta (null si no hay docente).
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

    function campos(fila, nombre) {
        return Array.prototype.slice.call(fila.querySelectorAll('[name$="-' + nombre + '"]'));
    }

    function elegidos(fila, nombre) {
        return campos(fila, nombre)
            .filter(function (el) { return el.checked; })
            .map(function (el) { return el.value; });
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

    // Oculta y deshabilita las casillas que no cumplen; las desmarcadas no viajan.
    function filtrarCasillas(fila, nombre, cumple) {
        campos(fila, nombre).forEach(function (casilla) {
            var ok = cumple(casilla);
            casilla.disabled = !ok;
            if (!ok) { casilla.checked = false; }
            var etiqueta = casilla.closest('label');
            var item = etiqueta ? etiqueta.parentElement : casilla;
            if (item) { item.hidden = !ok; }
        });
    }

    function actualizar(fila) {
        var selectCatedra = campo(fila, 'catedra');
        var materias = materiasDelDocente();
        filtrar(selectCatedra, function (o) { return !!materias && materias.indexOf(o.dataset.catedra) !== -1; });
        selectCatedra.disabled = !materias || materias.length === 0;
        var cursada = selectCatedra.value;
        var turno = campo(fila, 'turno');
        var rotativa = campo(fila, 'modalidad').value === 'rotativa';

        filtrarCasillas(fila, 'comision', function (c) { return c.dataset.cursada === cursada; });
        filtrarCasillas(fila, 'unidad', function (u) { return u.dataset.cursada === cursada; });
        var comisiones = elegidos(fila, 'comision');
        var unidades = elegidos(fila, 'unidad');

        var contenedorTurno = turno.closest('[data-campo]');
        contenedorTurno.hidden = !rotativa;
        if (!rotativa) { turno.value = ''; }
        filtrar(turno, function (o) {
            var delTurno = (o.dataset.comisiones || '').split(',');
            return o.dataset.cursada === cursada
                && unidades.length === 1
                && o.dataset.unidad === unidades[0]
                && comisiones.length > 0
                && comisiones.every(function (c) { return delTurno.indexOf(c) !== -1; });
        });
        turno.disabled = !rotativa || !cursada || unidades.length !== 1 || comisiones.length === 0;
    }

    function ubicarControlesTodas(fila) {
        ['comision', 'unidad'].forEach(function (nombre) {
            var widget = fila.querySelector('[data-campo="' + nombre + '"] .selector-asignacion');
            var todas = fila.querySelector('[data-campo="' + nombre + '"] .selector-asignacion__todas');
            if (widget && todas) {
                todas.classList.add('selector-asignacion__todos');
                widget.insertBefore(todas, widget.firstChild);
            }
        });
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
        Array.prototype.forEach.call(filas, ubicarControlesTodas);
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
        if (!fila) { return; }
        ['comision', 'unidad'].forEach(function (nombre) {
            var seleccionar = campo(fila, nombre + '_todas');
            if (evento.target !== seleccionar) { return; }
            var disponibles = campos(fila, nombre).filter(function (casilla) { return !casilla.disabled; });
            var quitarTodas = disponibles.length > 0 && disponibles.every(function (casilla) { return casilla.checked; });
            disponibles.forEach(function (casilla) { casilla.checked = !quitarTodas; });
            seleccionar.checked = quitarTodas ? false : disponibles.length > 0;
        });
        actualizar(fila);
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
        Array.prototype.forEach.call(
            contenedor.querySelectorAll('select:disabled, input[type="checkbox"]:disabled'),
            function (el) { el.disabled = false; }
        );
    });

    renumerar();
    Array.prototype.forEach.call(contenedor.querySelectorAll('[data-fila]'), ubicarControlesTodas);
    avisar();
    Array.prototype.forEach.call(contenedor.querySelectorAll('[data-fila]'), actualizar);
})();
