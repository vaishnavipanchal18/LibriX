/**
 * LibriX Theme Manager (Dark / Light)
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
}

export function initTheme() {
  const saved = localStorage.getItem(THEME_KEY) || "dark";
  applyTheme(saved);
  const btn = document.getElementById("theme-toggle-btn");
  if (btn) {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      applyTheme(current === "dark" ? "light" : "dark");
    });
  }
}
