// Shared layout for logged-in pages (admin and staff): header, navigation, logout.
// Admins also get a badge with the number of pending booking requests.
//
// Usage (in the router):
//   import { mountWithLayout } from "./components/layout.js";
//   import { mount as mountStaffPage } from "./admin/staff/page.js";
//   const cleanup = mountWithLayout(root, mountStaffPage, { active: "staff", adminOnly: true });
//
// The page's mount() receives { me } (the logged-in StaffProfile) in its params.
// Pages can update the badge with:
//   window.dispatchEvent(new CustomEvent("pending-count", { detail: 3 }))  // known count
//   window.dispatchEvent(new Event("pending-changed"))                     // "please re-fetch"

import { apiFetch, escapeHtml, logout } from "./api.js";

const BADGE_REFRESH_MS = 60_000;

const NAV = [
  { key: "requests", href: "/admin/requests", label: "Randevu Talepleri", adminOnly: true, badge: true },
  { key: "staff", href: "/admin/staff", label: "Personel", adminOnly: true },
  { key: "profile", href: "/profile", label: "Profilim" },
];

export const layoutTemplate = `
<div class="app-shell" id="app-shell">
  <header class="app-header">
    <a href="/profile" class="app-brand" id="app-brand">Randevu Yönetimi</a>
    <nav class="app-nav" id="app-nav" aria-label="Ana menü">
      <!-- <a href="/admin/requests" class="nav-link" aria-current="page">Randevu Talepleri <span class="nav-badge">3</span></a> -->
    </nav>
    <div class="app-user">
      <span class="app-user-name" id="app-user-name"></span>
      <button type="button" id="app-logout" class="btn btn--link">Çıkış Yap</button>
    </div>
  </header>

  <div class="booking-loading" id="app-loading">Yükleniyor...</div>
  <div class="booking-alert booking-alert--error" id="app-error" role="alert" hidden>
    <p id="app-error-message"></p>
  </div>

  <div class="app-content" id="app-content"></div>
</div>
`;

function renderNav(me, active) {
  const isAdmin = me.role === "admin";
  return NAV
    .filter((item) => isAdmin || !item.adminOnly)
    .map((item) => `
      <a href="${item.href}" class="nav-link"${item.key === active ? ' aria-current="page"' : ""}>
        ${escapeHtml(item.label)}${item.badge ? ' <span class="nav-badge" id="nav-pending-badge" hidden></span>' : ""}
      </a>`)
    .join("");
}

/**
 * Render the layout into `root`, then mount `mountPage` inside it.
 * options.active:    key of the current nav item ("requests" | "staff" | "profile")
 * options.adminOnly: show "no permission" instead of the page for non-admins
 * options.params:    extra params passed to the page's mount()
 * options.pageReportsPendingCount: the page dispatches "pending-count" itself
 *                    (requests page), so the layout doesn't need to poll
 * Returns a cleanup function.
 */
export function mountWithLayout(
  root, mountPage, { active, adminOnly = false, params = {}, pageReportsPendingCount = false } = {},
) {
  root.innerHTML = layoutTemplate;
  const $ = (id) => root.querySelector(`#${id}`);
  let pageCleanup = null;
  let timer = null;

  function setBadge(count) {
    const badge = $("nav-pending-badge");
    if (!badge) return;
    badge.textContent = count > 99 ? "99+" : String(count);
    badge.hidden = count === 0;
    badge.setAttribute("aria-label", `${count} bekleyen talep`);
  }

  async function refreshBadge() {
    if (document.visibilityState !== "visible") return;
    try {
      const requests = await apiFetch("/booking/requests", { auth: true });
      setBadge(requests.length);
    } catch { /* the badge is a convenience; ignore failures */ }
  }

  const onPendingCount = (e) => setBadge(e.detail);
  const onPendingChanged = () => refreshBadge();

  async function init() {
    let me;
    try {
      me = await apiFetch("/staff/me", { auth: true }); // redirects to /login if not logged in
    } catch (e) {
      if (e.status !== 401) {
        $("app-error-message").textContent = e.message;
        $("app-error").hidden = false;
      }
      return;
    } finally {
      $("app-loading").hidden = true;
    }

    $("app-nav").innerHTML = renderNav(me, active);
    $("app-brand").href = me.role === "admin" ? "/admin/requests" : "/profile";
    $("app-user-name").textContent = `${me.first_name} ${me.last_name}`;

    if (adminOnly && me.role !== "admin") {
      $("app-error-message").textContent = "Bu sayfaya erişim yetkiniz yok.";
      $("app-error").hidden = false;
      return;
    }

    if (me.role === "admin") {
      window.addEventListener("pending-count", onPendingCount);
      window.addEventListener("pending-changed", onPendingChanged);
      if (!pageReportsPendingCount) {
        refreshBadge();
        timer = setInterval(refreshBadge, BADGE_REFRESH_MS);
      }
    }

    pageCleanup = mountPage($("app-content"), { ...params, me });
  }

  $("app-logout").addEventListener("click", logout);
  init();

  return () => {
    clearInterval(timer);
    window.removeEventListener("pending-count", onPendingCount);
    window.removeEventListener("pending-changed", onPendingChanged);
    pageCleanup?.();
    root.innerHTML = "";
  };
}
