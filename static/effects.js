/**
 * FolioFX — Lightweight Editorial Fade Transitions
 */
window.FolioFX = (() => {
  function disintegrateElement(el) {
    if (!el) return;
    el.animate([{ opacity: 1 }, { opacity: 0.2 }], { duration: 160 });
  }

  return { disintegrateElement };
})();
