/**
 * LibriX Auth & Role-Based Navigation Helper
 */
import { apiFetch, setAccessToken, showToast } from "./api.js";

export async function fetchCurrentUser() {
  try {
    return await apiFetch("/api/auth/me");
  } catch {
    return null;
  }
}

export async function requireRolePage(allowedRoles) {
  const user = await fetchCurrentUser();
  if (!user) {
    window.location.href = "/auth/login.html";
    return null;
  }
  if (allowedRoles.length && !allowedRoles.includes(user.role)) {
    showToast("Access denied for your role. Redirecting to your portal.", "error");
    redirectByRole(user.role);
    return null;
  }
  return user;
}

export function redirectByRole(role) {
  if (role === "Admin") window.location.href = "/admin/dashboard.html";
  else if (role === "Librarian") window.location.href = "/librarian/dashboard.html";
  else window.location.href = "/student/dashboard.html";
}

export async function logoutUser() {
  try {
    await apiFetch("/api/auth/logout", { method: "POST" });
  } catch {
    // ignore
  }
  setAccessToken(null);
  window.location.href = "/auth/login.html";
}

export async function hydrateNavbarAuth() {
  const authSlot = document.getElementById("nav-auth-slot");
  if (!authSlot) return;
  const user = await fetchCurrentUser();
  if (!user) return;

  const dashHref =
    user.role === "Admin"
      ? "/admin/dashboard.html"
      : user.role === "Librarian"
        ? "/librarian/dashboard.html"
        : "/student/dashboard.html";

  authSlot.innerHTML = "";
  const dashBtn = document.createElement("a");
  dashBtn.href = dashHref;
  dashBtn.className = "lx-btn lx-btn-primary lx-btn-sm";
  dashBtn.textContent = `${user.role} Portal`;

  const outBtn = document.createElement("button");
  outBtn.type = "button";
  outBtn.className = "lx-btn lx-btn-outline lx-btn-sm";
  outBtn.textContent = "Logout";
  outBtn.addEventListener("click", logoutUser);

  authSlot.appendChild(dashBtn);
  authSlot.appendChild(outBtn);
}
