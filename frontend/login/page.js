// Staff / admin login. /login?next=/admin/requests
// Stores the access token, then returns to the page that sent the user here.
//
// API: POST /auth/token  (form fields: username, password)
//      GET  /staff/me    (to decide where to go based on role)

import { apiFetch, setToken, clearToken } from "../components/api.js";

const ADMIN_HOME = "/admin/requests";
const STAFF_HOME = "/profile";

export const loginPageTemplate = `
<main class="login-page" id="login-page">
  <header class="booking-header">
    <h1>Personel Girişi</h1>
  </header>

  <div class="booking-alert booking-alert--error" id="login-error" role="alert" hidden>
    <p id="login-error-message"></p>
  </div>

  <form class="login-form" id="login-form" novalidate>
    <label for="login-username">Kullanıcı adı</label>
    <input type="text" id="login-username" name="username" autocomplete="username"
           autocapitalize="none" spellcheck="false" required>

    <label for="login-password">Parola</label>
    <input type="password" id="login-password" name="password" autocomplete="current-password" required>

    <button type="submit" id="login-submit" class="btn btn--primary">Giriş Yap</button>
  </form>
</main>
`;

/** Only allow same-site paths, so ?next= can't send someone to another website. */
function safeNext() {
  const next = new URLSearchParams(location.search).get("next");
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/login")) return null;
  return next;
}

/** Render the page into `root`. Returns a cleanup function. */
export function mount(root) {
  root.innerHTML = loginPageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);

  function showError(message) {
    $("login-error-message").textContent = message;
    $("login-error").hidden = false;
  }

  async function submit(event) {
    event.preventDefault();
    const username = $("login-username").value.trim();
    const password = $("login-password").value;
    if (!username || !password) {
      showError("Lütfen kullanıcı adı ve parolanızı girin.");
      return;
    }

    $("login-submit").disabled = true;
    $("login-error").hidden = true;
    try {
      const { access_token } = await apiFetch("/auth/token", {
        method: "POST",
        form: { username, password },
      });
      setToken(access_token);

      const me = await apiFetch("/staff/me", { auth: true });
      const next = safeNext();
      if (me.role === "admin") {
        location.href = next ?? ADMIN_HOME;
      } else {
        // Staff can't open admin pages, so ignore an admin ?next= for them.
        location.href = next && !next.startsWith("/admin") ? next : STAFF_HOME;
      }
    } catch (e) {
      clearToken();
      showError(e.message);
      $("login-password").value = "";
      $("login-password").focus();
      $("login-submit").disabled = false;
    }
  }

  $("login-form").addEventListener("submit", submit);
  $("login-username").focus();
  return () => { root.innerHTML = ""; };
}
