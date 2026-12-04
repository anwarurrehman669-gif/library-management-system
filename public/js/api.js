// Shared helpers used by every page.
// api() sends a request to our server's JSON API and returns the result.

async function api(path, options = {}) {
  const res = await fetch(path, {
    method: options.method || "GET",
    headers: options.body ? { "Content-Type": "application/json" } : {},
    body: options.body ? JSON.stringify(options.body) : undefined,
    credentials: "same-origin",
  });
  let data = {};
  try { data = await res.json(); } catch (e) { /* empty body */ }
  if (!res.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

// Escape text before putting it in HTML (fixes the XSS bug of the original code).
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function toast(message, isError = false) {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = "show" + (isError ? " error" : "");
  clearTimeout(el._t);
  el._t = setTimeout(() => (el.className = ""), 3000);
}

function fmtDate(iso) {
  if (!iso) return "";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

// Wait a little after typing before searching.
function debounce(fn, ms = 250) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// Redirect to login if not logged in with the right role.
async function requireRole(role) {
  const { user } = await api("/api/me");
  if (!user || user.role !== role) {
    location.href = "login.html?role=" + (role === "admin" ? "admin" : "student");
    throw new Error("redirect");
  }
  return user;
}

async function logout() {
  await api("/api/logout", { method: "POST" });
  location.href = "index.html";
}
