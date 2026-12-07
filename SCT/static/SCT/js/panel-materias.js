const paginaEstudiante = document.querySelector("[data-layout-estudiante]");
const lateralMaterias = paginaEstudiante.querySelector(".barra-materias");
const botonesMaterias = document.querySelectorAll(".alternar-materias");
const panelMaterias = lateralMaterias.querySelector("#panel-materias");
const pantallaCompacta = window.matchMedia("(max-width: 620px)");
const clavePanel = "sct.panelMaterias";

function mostrarMaterias(abierto) {
    const etiqueta = abierto ? "Ocultar cátedras" : "Mostrar cátedras";
    paginaEstudiante.dataset.materiasAbiertas = String(abierto);
    panelMaterias.hidden = !abierto;
    botonesMaterias.forEach((boton) => {
        boton.setAttribute("aria-expanded", String(abierto));
        boton.setAttribute("aria-label", etiqueta);
        boton.title = etiqueta;
    });
}

function ajustarMateriasAPantalla() {
    let cerrado = pantallaCompacta.matches;
    if (!cerrado) {
        try {
            cerrado = sessionStorage.getItem(clavePanel) === "cerrado";
        } catch {
            // El panel sigue funcionando si el navegador restringe el almacenamiento.
        }
    }
    mostrarMaterias(!cerrado);
}

function cambiarMaterias(abierto) {
    mostrarMaterias(abierto);
    if (!pantallaCompacta.matches) {
        try {
            sessionStorage.setItem(clavePanel, abierto ? "abierto" : "cerrado");
        } catch {
            // El cambio se aplica a la página actual.
        }
    }
}

botonesMaterias.forEach((boton) => {
    boton.addEventListener("click", () => cambiarMaterias(panelMaterias.hidden));
});

paginaEstudiante.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape" && !panelMaterias.hidden && (lateralMaterias.contains(evento.target) || [...botonesMaterias].includes(evento.target))) {
        cambiarMaterias(false);
        document.querySelector(".alternar-materias:not([hidden])")?.focus();
    }
});

pantallaCompacta.addEventListener("change", ajustarMateriasAPantalla);
ajustarMateriasAPantalla();
botonesMaterias.forEach((boton) => {
    boton.hidden = false;
});
