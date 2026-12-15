// Client-side router. Maps each URL to a page's mount() function.
//
// Every page module exports mount(root, params) and returns a cleanup function.
// Logged-in pages are wrapped in the shared layout (header, navigation, logout).
// Same-site <a href="/..."> clicks are handled here without a full page reload.
//
// The web server must answer every unknown path with index.html (see serve.py),
// because links like /manage/{token} arrive from SMS as direct page loads.

import { mountWithLayout } from "./components/layout.js";
import { mount as mountBooking } from "./booking/page.js";
import { mount as mountManage } from "./manage/page.js";
import { mount as mountLogin } from "./login/page.js";
import { mount as mountProfile } from "./profile/page.js";
import { mount as mountAdminRequests } from "./admin/requests/page.js";
import { mount as mountAdminBooking } from "./admin/bookings/page.js";
import { mount as mountAdminStaff } from "./admin/staff/page.js";

const APP_NAME = "Randevu";

/**
 * Routes are matched top to bottom. `:name` segments become params.
 * render(root, params) must return a cleanup function.
 */
const ROUTES = [
  // ---------- public (clients) ----------
  { path: "/", title: "Randevu Talebi",
    render: (root) => mountBooking(root) },
  { path: "/booking", title: "Randevu Talebi",
    render: (root) => mountBooking(root) },
  { path: "/manage/:token", title: "Randevunuz",
    render: (root, { token }) => mountManage(root, { token }) },

  // ---------- staff / admin ----------
  { path: "/login", title: "Personel Girişi",
    render: (root) => mountLogin(root) },
  { path: "/profile", title: "Profilim",
    render: (root) => mountWithLayout(root, mountProfile, { active: "profile" }) },
  { path: "/admin", redirect: "/admin/requests" },
  { path: "/admin/requests", title: "Randevu Talepleri",
    render: (root) => mountWithLayout(root, mountAdminRequests, {
      active: "requests", adminOnly: true, pageReportsPendingCount: true,
    }) },
  { path: "/admin/bookings/:id", title: "Randevu Detayı",
    render: (root, { id }) => mountWithLayout(root, mountAdminBooking, {
      active: "requests", adminOnly: true, params: { bookingId: id },
    }) },
  { path: "/admin/staff", title: "Personel",
    render: (root) => mountWithLayout(root, mountAdminStaff, { active: "staff", adminOnly: true }) },
];

const notFoundTemplate = `
<main class="not-found-page">
  <h1>Sayfa bulunamadı</h1>
  <p>Aradığınız sayfa mevcut değil veya taşınmış olabilir.</p>
  <a href="/" class="btn btn--primary">Randevu sayfasına git</a>
</main>
`;

function match(pathname) {
  const parts = pathname.replace(/\/+$/, "").split("/").filter(Boolean);
  for (const route of ROUTES) {
    const pattern = route.path.split("/").filter(Boolean);
    if (pattern.length !== parts.length) continue;
    const params = {};
    const ok = pattern.every((segment, i) => {
      if (segment.startsWith(":")) {
        params[segment.slice(1)] = decodeURIComponent(parts[i]);
        return true;
      }
      return segment === parts[i];
    });
    if (ok) return { route, params };
  }
  return null;
}

const root = document.getElementById("app");
let cleanup = null;

function render() {
  cleanup?.();
  cleanup = null;
  window.scrollTo(0, 0);

  const found = match(location.pathname);
  if (found?.route.redirect) {
    history.replaceState(null, "", found.route.redirect);
    return render();
  }
  if (!found) {
    document.title = `Sayfa bulunamadı · ${APP_NAME}`;
    root.innerHTML = notFoundTemplate;
    cleanup = () => { root.innerHTML = ""; };
    return;
  }
  document.title = `${found.route.title} · ${APP_NAME}`;
  cleanup = found.route.render(root, found.params) ?? null;
}

export function navigate(path) {
  if (path === location.pathname + location.search) return;
  history.pushState(null, "", path);
  render();
}

// Handle same-site link clicks without reloading the page.
document.addEventListener("click", (e) => {
  if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const link = e.target.closest("a[href]");
  if (!link || link.target || link.hasAttribute("download")) return;
  const url = new URL(link.href, location.href);
  if (url.origin !== location.origin) return; // tel:, external sites, ...
  e.preventDefault();
  navigate(url.pathname + url.search);
});

window.addEventListener("popstate", render);
render();
