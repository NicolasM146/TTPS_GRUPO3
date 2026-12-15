const controlMenuNavegacion = document.querySelector(".menu-navegacion__control");

if (controlMenuNavegacion) {
    const sincronizarBloqueoDesplazamiento = () => {
        document.documentElement.classList.toggle(
            "menu-navegacion-abierto",
            controlMenuNavegacion.checked
        );
    };

    controlMenuNavegacion.addEventListener("change", sincronizarBloqueoDesplazamiento);
    document.addEventListener("keydown", (evento) => {
        if (evento.key === "Escape" && controlMenuNavegacion.checked) {
            controlMenuNavegacion.checked = false;
            sincronizarBloqueoDesplazamiento();
            document.querySelector(".menu-navegacion__boton")?.focus();
        }
    });
    // Cierre al tocar fuera del menú: si la barra quedó fuera de pantalla,
    // el botón "Menú" no sería alcanzable para cerrarlo.
    document.addEventListener("click", (evento) => {
        if (!controlMenuNavegacion.checked) return;
        if (evento.target.closest?.(".menu-navegacion")) return;
        controlMenuNavegacion.checked = false;
        sincronizarBloqueoDesplazamiento();
    });
}
