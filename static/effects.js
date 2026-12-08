/**
 * DocuMindFX — Tailored Interactive Motion Engine
 *  1. Liquid Cursor Reveal  (Dashboard Hero ambient spotlight)
 *  2. Click Path Reveal     (Theme toggle & view navigation)
 *  3. Particle Disintegration (Document / conversation deletion)
 *  4. Object Click Momentum (Tactile spring impulse on buttons)
 *  5. 3D Flip Card          (Quiz flashcard reveal)
 */
window.DocuMindFX = (() => {
  let enabled = true;

  function isEnabled() {
    return enabled;
  }

  function setEnabled(val) {
    enabled = Boolean(val);
    const spot = document.getElementById("liquid-spotlight");
    if (spot) spot.style.display = enabled ? "block" : "none";
  }

  function initLiquidCursor() {
    const hero = document.getElementById("dashboard-hero");
    const spot = document.getElementById("liquid-spotlight");
    if (!hero || !spot) return;
    hero.addEventListener("pointermove", (e) => {
      if (!enabled) return;
      const r = hero.getBoundingClientRect();
      spot.style.left = `${e.clientX - r.left}px`;
      spot.style.top = `${e.clientY - r.top}px`;
    });
  }

  function triggerClickReveal(event, color, onMidpoint) {
    if (!enabled || !event) {
      if (onMidpoint) onMidpoint();
      return;
    }
    const overlay = document.getElementById("click-reveal-overlay");
    if (!overlay) {
      if (onMidpoint) onMidpoint();
      return;
    }
    const x = event.clientX ?? window.innerWidth / 2;
    const y = event.clientY ?? window.innerHeight / 2;
    const maxR = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));

    overlay.style.background = color || "rgba(99, 102, 241, 0.18)";
    overlay.style.opacity = "1";
    overlay.style.clipPath = `circle(0px at ${x}px ${y}px)`;

    const anim = overlay.animate(
      [
        { clipPath: `circle(0px at ${x}px ${y}px)`, opacity: 0.85 },
        { clipPath: `circle(${maxR}px at ${x}px ${y}px)`, opacity: 0.1 },
      ],
      { duration: 420, easing: "cubic-bezier(0.22, 1, 0.36, 1)" }
    );
    setTimeout(() => {
      if (onMidpoint) onMidpoint();
    }, 120);
    anim.onfinish = () => {
      overlay.style.opacity = "0";
      overlay.style.clipPath = "none";
    };
  }

  function disintegrateElement(el) {
    if (!enabled || !el) return;
    const canvas = document.getElementById("particle-canvas");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const rect = el.getBoundingClientRect();
    if (!rect.width || !rect.height) return;

    const palette = ["#6366f1", "#38bdf8", "#10b981", "#e2e8f0"];
    const particles = Array.from({ length: 55 }, (_, i) => ({
      x: rect.left + Math.random() * rect.width,
      y: rect.top + Math.random() * rect.height,
      vx: (Math.random() - 0.5) * 4,
      vy: (Math.random() - 0.7) * 3.8,
      size: 2 + Math.random() * 3,
      alpha: 1,
      color: palette[i % palette.length],
    }));

    function tick() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      let alive = false;
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        p.vy += 0.08;
        p.alpha -= 0.03;
        if (p.alpha > 0) {
          alive = true;
          ctx.globalAlpha = Math.max(0, p.alpha);
          ctx.fillStyle = p.color;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.globalAlpha = 1;
      if (alive) requestAnimationFrame(tick);
      else ctx.clearRect(0, 0, canvas.width, canvas.height);
    }
    requestAnimationFrame(tick);
  }

  function initClickMomentum() {
    document.addEventListener("pointerdown", (e) => {
      if (!enabled) return;
      const btn = e.target.closest(".momentum-btn");
      if (!btn || btn.disabled) return;
      btn.animate(
        [{ transform: "scale(1)" }, { transform: "scale(0.93)" }, { transform: "scale(1.03)" }, { transform: "scale(1)" }],
        { duration: 280, easing: "cubic-bezier(0.34, 1.56, 0.64, 1)" }
      );
    });
  }

  return {
    isEnabled,
    setEnabled,
    initLiquidCursor,
    triggerClickReveal,
    disintegrateElement,
    initClickMomentum,
  };
})();
