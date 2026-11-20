const paginaEstudiante = document.querySelector("[data-layout-estudiante]");
const lateralMaterias = paginaEstudiante.querySelector(".barra-materias");
const botonMaterias = lateralMaterias.querySelector(".alternar-materias");
const panelMaterias = lateralMaterias.querySelector("#panel-materias");
const pantallaCompacta = window.matchMedia("(max-width: 620px)");
const clavePanel = "sct.panelMaterias";

function mostrarMaterias(abierto) {
    const etiqueta = abierto ? "Ocultar materias" : "Mostrar materias";
    paginaEstudiante.dataset.materiasAbiertas = String(abierto);
    panelMaterias.hidden = !abierto;
    botonMaterias.setAttribute("aria-expanded", String(abierto));
    botonMaterias.setAttribute("aria-label", etiqueta);
    botonMaterias.title = etiqueta;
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

botonMaterias.addEventListener("click", () => cambiarMaterias(panelMaterias.hidden));

paginaEstudiante.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape" && !panelMaterias.hidden && lateralMaterias.contains(evento.target)) {
        cambiarMaterias(false);
        botonMaterias.focus();
    }
});

pantallaCompacta.addEventListener("change", ajustarMateriasAPantalla);
ajustarMateriasAPantalla();
botonMaterias.hidden = false;
