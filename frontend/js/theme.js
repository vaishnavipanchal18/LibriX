/**
 * LibriX Theme Manager (Dark / Light) & Responsive Mobile Navigation
 */
const THEME_KEY = "librix_theme";

export function applyTheme(theme) {
  const normalized = theme === "light" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", normalized);
  localStorage.setItem(THEME_KEY, normalized);
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) {
    btn.textContent = normalized === "dark" ? "Light Mode" : "Dark Mode";
    btn.setAttribute("aria-label", `Switch to ${normalized === "dark" ? "light" : "dark"} theme`);
  }
  window.dispatchEvent(new CustomEvent("librix:themechange", { detail: { theme: normalized } }));
}

function initMobileMenu() {
  const navInner = document.querySelector(".lx-navbar-inner");
  const navLinks = document.querySelector(".lx-nav-links");
  const navActions = document.querySelector(".lx-nav-actions");
  if (!navInner || !navLinks || !navActions || document.getElementById("lx-mobile-menu-btn")) return;

  const toggleBtn = document.createElement("button");
  toggleBtn.id = "lx-mobile-menu-btn";
  toggleBtn.type = "button";
  toggleBtn.className = "lx-btn lx-btn-outline lx-btn-sm lx-mobile-toggle";
  toggleBtn.setAttribute("aria-label", "Toggle navigation menu");
  toggleBtn.setAttribute("aria-expanded", "false");
  toggleBtn.textContent = "Menu";
  toggleBtn.addEventListener("click", () => {
    const isOpen = navLinks.classList.toggle("open");
    toggleBtn.setAttribute("aria-expanded", String(isOpen));
    toggleBtn.textContent = isOpen ? "Close" : "Menu";
  });
  navActions.insertBefore(toggleBtn, navActions.firstChild);
}

export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY) || "dark";
  applyTheme(saved);
  initMobileMenu();
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }
}
