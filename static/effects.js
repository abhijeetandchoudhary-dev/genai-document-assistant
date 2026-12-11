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

  const ripples = [];
  let rippleLoopActive = false;

  function ensureRippleCanvas() {
    let c = document.getElementById("water-ripple-canvas");
    if (!c) {
      c = document.createElement("canvas");
      c.id = "water-ripple-canvas";
      c.setAttribute("aria-hidden", "true");
      Object.assign(c.style, {
        position: "fixed", inset: "0", width: "100%", height: "100%",
        pointerEvents: "none", zIndex: "975",
      });
      document.body.appendChild(c);
    }
    return c;
  }

  function spawnWaterRipple(x, y, maxR = 85, rings = 3, duration = 640, rgb = "245, 158, 11", highlightRgb = "234, 88, 12") {
    if (!enabled) return;
    const now = performance.now();
    for (let i = 0; i < rings; i++) {
      ripples.push({
        x, y, maxR: maxR * (1 - i * 0.14),
        start: now + i * 75,
        duration: duration + i * 85,
        rgb: i % 2 === 0 ? rgb : highlightRgb,
        lineWidth: Math.max(1.2, 2.7 - i * 0.55),
      });
    }
    if (!rippleLoopActive) {
      rippleLoopActive = true;
      requestAnimationFrame(drawRipples);
    }
  }

  function drawRipples(now) {
    const c = ensureRippleCanvas();
    const ctx = c.getContext("2d");
    if (c.width !== window.innerWidth || c.height !== window.innerHeight) {
      c.width = window.innerWidth;
      c.height = window.innerHeight;
    }
    ctx.clearRect(0, 0, c.width, c.height);

    for (let i = ripples.length - 1; i >= 0; i--) {
      const rp = ripples[i];
      if (now < rp.start) continue;
      const t = (now - rp.start) / rp.duration;
      if (t >= 1) {
        ripples.splice(i, 1);
        continue;
      }
      const ease = 1 - Math.pow(1 - t, 3);
      const radius = Math.max(1, rp.maxR * ease);
      const alpha = (1 - t) * 0.65;

      const grad = ctx.createRadialGradient(rp.x, rp.y, Math.max(0, radius - 14), rp.x, rp.y, radius + 4);
      grad.addColorStop(0, `rgba(${rp.rgb}, 0)`);
      grad.addColorStop(0.7, `rgba(${rp.rgb}, ${(alpha * 0.35).toFixed(3)})`);
      grad.addColorStop(1, `rgba(${rp.rgb}, 0)`);
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(rp.x, rp.y, radius + 4, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = `rgba(${rp.rgb}, ${alpha.toFixed(3)})`;
      ctx.lineWidth = rp.lineWidth * (1 - t * 0.5);
      ctx.beginPath();
      ctx.arc(rp.x, rp.y, radius, 0, Math.PI * 2);
      ctx.stroke();
    }

    if (ripples.length > 0) {
      requestAnimationFrame(drawRipples);
    } else {
      ctx.clearRect(0, 0, c.width, c.height);
      rippleLoopActive = false;
    }
  }

  function triggerClickReveal(event, _color, onMidpoint) {
    if (!enabled || !event) {
      if (onMidpoint) onMidpoint();
      return;
    }
    const x = event.clientX ?? window.innerWidth / 2;
    const y = event.clientY ?? window.innerHeight / 2;
    const maxR = Math.hypot(Math.max(x, window.innerWidth - x), Math.max(y, window.innerHeight - y));

    spawnWaterRipple(x, y, maxR * 0.92, 4, 780, "245, 158, 11", "234, 88, 12");

    if (typeof document.startViewTransition === "function") {
      const vt = document.startViewTransition(() => {
        if (onMidpoint) onMidpoint();
      });
      vt.ready.then(() => {
        document.documentElement.animate(
          { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${maxR}px at ${x}px ${y}px)`] },
          { duration: 600, easing: "cubic-bezier(0.22, 1, 0.36, 1)", pseudoElement: "::view-transition-new(root)" }
        );
      }).catch(() => {});
      return;
    }

    if (onMidpoint) onMidpoint();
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
      spawnWaterRipple(e.clientX, e.clientY, 72, 3, 560, "245, 158, 11", "234, 88, 12");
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
