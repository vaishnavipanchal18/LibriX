/**
 * LibriX GSAP Scroll & Counter Animations (respects prefers-reduced-motion)
 */

export function initAnimations() {
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduced || typeof gsap === "undefined") return;

  gsap.from(".lx-reveal", {
    y: 22,
    opacity: 0,
    duration: 0.65,
    stagger: 0.08,
    ease: "power2.out",
    clearProps: "transform",
  });
}

export function animateCounter(el, targetVal) {
  if (!el) return;
  const num = Number(targetVal) || 0;
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduced || typeof gsap === "undefined") {
    el.textContent = num.toLocaleString();
    return;
  }
  const obj = { val: 0 };
  gsap.to(obj, {
    val: num,
    duration: 0.9,
    ease: "power2.out",
    onUpdate: () => {
      el.textContent = Math.round(obj.val).toLocaleString();
    },
  });
}
