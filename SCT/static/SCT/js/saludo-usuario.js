/* Oculta el saludo "Hola, Nombre (Rol)" cuando ya no entra en la barra
   (se superpondría con el menú o con el botón "Mi cuenta"). */
(() => {
  const saludo = document.querySelector(".saludo-usuario");
  const barra = document.querySelector(".navegacion-principal__interior");
  if (!saludo || !barra) return;

  const ORDENADOS = [".marca-sct", ".menu-navegacion"]
    .map((selector) => barra.querySelector(selector))
    .filter(Boolean);

  function ajustar() {
    saludo.classList.remove("saludo-usuario--oculto");
    const caja = saludo.getBoundingClientRect();
    const desborda = barra.scrollWidth > barra.clientWidth + 1;
    const choca = ORDENADOS.some((el) => {
      const otra = el.getBoundingClientRect();
      return otra.width > 0 && otra.height > 0 && caja.left < otra.right
        && caja.right > otra.left && caja.top < otra.bottom && caja.bottom > otra.top;
    });
    if (desborda || choca) saludo.classList.add("saludo-usuario--oculto");
  }

  ajustar();
  new ResizeObserver(ajustar).observe(barra);
  window.addEventListener("resize", ajustar);
  if (document.fonts?.ready) document.fonts.ready.then(ajustar);
})();