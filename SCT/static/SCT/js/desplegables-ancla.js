const abrirDesplegablesDelDestino = () => {
    if (!location.hash) return;
    const destino = document.querySelector(location.hash);
    if (!destino) return;
    let nodo = destino;
    while (nodo) {
        if (nodo.tagName === "DETAILS") nodo.open = true;
        nodo = nodo.parentElement;
    }
};

window.addEventListener("hashchange", abrirDesplegablesDelDestino);
abrirDesplegablesDelDestino();
