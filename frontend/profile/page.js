// My profile: own details and password change. /profile  (staff and admin)
// Mount with mountWithLayout(root, mount, { active: "profile" }).
//
// API: PATCH /staff/me            { first_name, last_name, title }
//      PUT   /staff/me/password   { old_password, new_password }

import { apiFetch } from "../components/api.js";

const ROLE_LABELS = { admin: "Yönetici", staff: "Personel" };

export const profilePageTemplate = `
<main class="profile-page" id="profile-page">
  <header class="admin-header">
    <h1>Profilim</h1>
  </header>

  <!-- Read-only account info -->
  <section class="profile-account">
    <dl>
      <dt>Kullanıcı adı</dt>  <dd id="profile-username"></dd>
      <dt>Rol</dt>            <dd id="profile-role"></dd>
      <dt>Google Takvim</dt>  <dd id="profile-calendar"></dd>
    </dl>
  </section>

  <!-- Editable details -->
  <form class="profile-form" id="details-form" novalidate>
    <h2>Bilgilerim</h2>
    <div class="booking-alert" id="details-alert" role="status" hidden>
      <p id="details-alert-message"></p>
    </div>

    <label for="profile-first-name">Ad</label>
    <input type="text" id="profile-first-name" autocomplete="given-name" required>

    <label for="profile-last-name">Soyad</label>
    <input type="text" id="profile-last-name" autocomplete="family-name" required>

    <label for="profile-title">Unvan <span class="field-hint">(müşterilere gösterilir)</span></label>
    <input type="text" id="profile-title" required>

    <div class="booking-actions">
      <button type="submit" id="details-save" class="btn btn--primary">Kaydet</button>
    </div>
  </form>

  <!-- Password change -->
  <form class="profile-form" id="password-form" novalidate>
    <h2>Parola değiştir</h2>
    <div class="booking-alert" id="password-alert" role="status" hidden>
      <p id="password-alert-message"></p>
    </div>

    <!-- Hidden username helps password managers save the new password correctly -->
    <input type="text" id="password-username" autocomplete="username" hidden>

    <label for="old-password">Mevcut parola</label>
    <input type="password" id="old-password" autocomplete="current-password" required>

    <label for="new-password">Yeni parola <span class="field-hint">(en az 8 karakter)</span></label>
    <input type="password" id="new-password" autocomplete="new-password" minlength="8" required>

    <label for="new-password-repeat">Yeni parola (tekrar)</label>
    <input type="password" id="new-password-repeat" autocomplete="new-password" minlength="8" required>

    <div class="booking-actions">
      <button type="submit" id="password-save" class="btn btn--primary">Parolayı Değiştir</button>
    </div>
  </form>
</main>
`;

/** Render the page into `root`. params.me is the logged-in user (from mountWithLayout). */
export function mount(root, { me }) {
  root.innerHTML = profilePageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);

  /** kind: "success" | "error" */
  function alert(prefix, kind, message) {
    const box = $(`${prefix}-alert`);
    box.className = `booking-alert booking-alert--${kind}`;
    box.setAttribute("role", kind === "error" ? "alert" : "status");
    $(`${prefix}-alert-message`).textContent = message;
    box.hidden = false;
  }

  function render(profile) {
    me = profile;
    $("profile-username").textContent = me.username;
    $("password-username").value = me.username;
    $("profile-role").textContent = ROLE_LABELS[me.role] ?? me.role;
    $("profile-calendar").textContent = me.google_calendar_id
      ? "Bağlı – onaylanan randevularınız takviminize eklenir."
      : "Bağlı değil – yöneticinizden takviminizi bağlamasını isteyin.";
    $("profile-first-name").value = me.first_name;
    $("profile-last-name").value = me.last_name;
    $("profile-title").value = me.title;
  }

  async function saveDetails(event) {
    event.preventDefault();
    const body = {
      first_name: $("profile-first-name").value.trim(),
      last_name: $("profile-last-name").value.trim(),
      title: $("profile-title").value.trim(),
    };
    if (!body.first_name || !body.last_name || !body.title) {
      return alert("details", "error", "Lütfen tüm alanları doldurun.");
    }
    $("details-save").disabled = true;
    try {
      render(await apiFetch("/staff/me", { method: "PATCH", auth: true, body }));
      alert("details", "success", "Bilgileriniz kaydedildi.");
    } catch (e) {
      alert("details", "error", e.message);
    } finally {
      $("details-save").disabled = false;
    }
  }

  async function changePassword(event) {
    event.preventDefault();
    const oldPassword = $("old-password").value;
    const newPassword = $("new-password").value;
    if (!oldPassword) return alert("password", "error", "Lütfen mevcut parolanızı girin.");
    if (newPassword.length < 8) return alert("password", "error", "Yeni parola en az 8 karakter olmalıdır.");
    if (newPassword !== $("new-password-repeat").value) {
      return alert("password", "error", "Yeni parolalar birbiriyle eşleşmiyor.");
    }

    $("password-save").disabled = true;
    try {
      await apiFetch("/staff/me/password", {
        method: "PUT", auth: true,
        body: { old_password: oldPassword, new_password: newPassword },
      });
      $("password-form").reset();
      $("password-username").value = me.username;
      alert("password", "success", "Parolanız değiştirildi.");
    } catch (e) {
      alert("password", "error", e.message);
    } finally {
      $("password-save").disabled = false;
    }
  }

  $("details-form").addEventListener("submit", saveDetails);
  $("password-form").addEventListener("submit", changePassword);

  render(me);
  return () => { root.innerHTML = ""; };
}
