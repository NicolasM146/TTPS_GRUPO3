const consultaMovil = window.matchMedia("(max-width: 760px)");

function limpiarTabla(tabla) {
    tabla.classList.remove("tabla-movil");
    tabla.parentElement.classList.remove("tabla-scroll--movil");
    tabla.querySelectorAll("tr.fila-movil, tr.fila-detalle").forEach((fila) => {
        fila.classList.remove("fila-movil", "fila-movil--abierta", "fila-detalle");
        fila.removeAttribute("tabindex");
        fila.removeAttribute("aria-expanded");
        fila.querySelectorAll("td").forEach((celda) => {
            delete celda.dataset.etiqueta;
            celda.classList.remove("celda-resumen");
        });
    });
}

function prepararTabla(tabla) {
    if (tabla.classList.contains("tabla-movil")) return;

    const encabezados = [...tabla.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    if (!encabezados.length) return;
    const resumen = Math.max(0, Number.parseInt(tabla.dataset.resumen || "0", 10) || 0);

    tabla.querySelectorAll("tbody tr").forEach((fila) => {
        const celdas = [...fila.children];
        if (!celdas.length) return;
        if (celdas.some((celda) => celda.hasAttribute("colspan"))) {
            fila.classList.add("fila-detalle");
            return;
        }

        fila.classList.add("fila-movil");
        fila.tabIndex = 0;
        fila.setAttribute("aria-expanded", "false");
        celdas.forEach((celda, indice) => {
            if (indice === resumen) {
                celda.classList.add("celda-resumen");
                return;
            }
            if (encabezados[indice]) celda.dataset.etiqueta = encabezados[indice];
        });
    });

    tabla.classList.add("tabla-movil");
    tabla.parentElement.classList.add("tabla-scroll--movil");
}

function alternarFila(fila) {
    const abierta = fila.classList.toggle("fila-movil--abierta");
    fila.setAttribute("aria-expanded", String(abierta));
}

const contenedoresObservados = new WeakSet();
let actualizacionProgramada = null;

function observarTablasReact() {
    document.querySelectorAll("[data-react-tabla]").forEach((contenedor) => {
        if (contenedoresObservados.has(contenedor)) return;
        contenedoresObservados.add(contenedor);
        new MutationObserver(programarActualizacion).observe(contenedor, {
            childList: true,
            subtree: true,
        });
    });
}

function programarActualizacion() {
    clearTimeout(actualizacionProgramada);
    actualizacionProgramada = setTimeout(actualizarTablasMoviles, 30);
}

function actualizarTablasMoviles() {
    observarTablasReact();
    const tablas = document.querySelectorAll(".tabla-scroll table, [data-react-tabla] table");
    if (!consultaMovil.matches) {
        tablas.forEach(limpiarTabla);
        return;
    }
    tablas.forEach(prepararTabla);
}

document.addEventListener("click", (evento) => {
    const fila = evento.target.closest("tr.fila-movil");
    if (!fila) return;
    if (evento.target.closest("a, button, input, select, textarea, label, summary, form, dialog")) return;
    alternarFila(fila);
});

document.addEventListener("keydown", (evento) => {
    if (evento.key !== "Enter" && evento.key !== " ") return;
    const fila = evento.target.closest("tr.fila-movil");
    if (!fila || evento.target !== fila) return;
    evento.preventDefault();
    alternarFila(fila);
});

consultaMovil.addEventListener("change", actualizarTablasMoviles);
document.addEventListener("sct:actualizar-tabla", () => {
    [0, 60, 250].forEach((espera) => setTimeout(actualizarTablasMoviles, espera));
    requestAnimationFrame(actualizarTablasMoviles);
});

actualizarTablasMoviles();
[100, 400].forEach((espera) => setTimeout(actualizarTablasMoviles, espera));
