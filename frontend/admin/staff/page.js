// Admin: staff management. /admin/staff  (mount with mountWithLayout, adminOnly: true)
// Add staff, edit details, change role, set Google Calendar id, reset password,
// make active/inactive, delete.
//
// Inactive staff can't log in and aren't offered to clients; their bookings are kept.
// Delete only works for staff with no bookings at all (e.g. created by mistake).
//
// API (admin token): GET    /staff/
//                    POST   /staff/
//                    PATCH  /staff/{id}            { first_name, last_name, title }
//                    PUT    /staff/{id}/role       { role }
//                    PUT    /staff/{id}/calendar   { google_calendar_id }
//                    PUT    /staff/{id}/active     { is_active }
//                    PUT    /staff/{id}/password   { new_password }
//                    DELETE /staff/{id}
// Which procedures a staff member performs is managed directly in the database.

import { apiFetch, escapeHtml } from "../../components/api.js";

const ROLE_LABELS = { admin: "Yönetici", staff: "Personel" };

export const adminStaffPageTemplate = `
<main class="admin-page" id="admin-staff-page">
  <header class="admin-header">
    <h1>Personel</h1>
    <button type="button" id="staff-add" class="btn btn--primary">Yeni Personel</button>
  </header>

  <div class="booking-alert booking-alert--error" id="staff-error" role="alert" hidden>
    <p id="staff-error-message"></p>
  </div>
  <div class="booking-alert booking-alert--success" id="staff-notice" role="status" hidden>
    <p id="staff-notice-message"></p>
  </div>

  <div class="booking-loading" id="staff-loading">Yükleniyor...</div>

  <div class="table-wrap">
    <table class="staff-table" id="staff-table" hidden>
      <thead>
        <tr>
          <th scope="col">Ad Soyad</th>
          <th scope="col">Unvan</th>
          <th scope="col">Kullanıcı adı</th>
          <th scope="col">Rol</th>
          <th scope="col">Google Takvim</th>
          <th scope="col">Durum</th>
          <th scope="col"><span class="visually-hidden">İşlemler</span></th>
        </tr>
      </thead>
      <tbody id="staff-rows">
        <!-- <tr data-id="{id}"> ... <button data-action="edit|password|toggle-active|delete"> </tr> -->
      </tbody>
    </table>
  </div>

  <!-- Create / edit staff -->
  <dialog class="form-dialog" id="staff-dialog">
    <form id="staff-form" novalidate>
      <h2 id="staff-dialog-title"></h2>

      <div class="booking-alert booking-alert--error" id="staff-form-error" role="alert" hidden>
        <p id="staff-form-error-message"></p>
      </div>

      <label for="staff-first-name">Ad</label>
      <input type="text" id="staff-first-name" required>

      <label for="staff-last-name">Soyad</label>
      <input type="text" id="staff-last-name" required>

      <label for="staff-title">Unvan</label>
      <input type="text" id="staff-title" placeholder="Örn. Uzman Estetisyen" required>

      <!-- Only when creating; username can't be changed afterwards -->
      <div id="staff-create-fields">
        <label for="staff-username">Kullanıcı adı</label>
        <input type="text" id="staff-username" autocomplete="off" autocapitalize="none" minlength="3" maxlength="50" required>

        <label for="staff-password">Parola <span class="field-hint">(en az 8 karakter)</span></label>
        <input type="password" id="staff-password" autocomplete="new-password" minlength="8" required>
      </div>

      <label for="staff-role">Rol</label>
      <select id="staff-role">
        <option value="staff">Personel</option>
        <option value="admin">Yönetici</option>
      </select>
      <small class="field-hint" id="staff-role-hint" hidden>Kendi rolünüzü değiştiremezsiniz.</small>

      <label for="staff-calendar">Google Takvim kimliği <span class="field-hint">(isteğe bağlı)</span></label>
      <input type="text" id="staff-calendar" placeholder="ornek@group.calendar.google.com" spellcheck="false">
      <small class="field-hint">Google Takvim → takvim ayarları → "Takvimi entegre et" bölümündeki "Takvim kimliği". Boş bırakılırsa onaylanan randevular takvime eklenmez.</small>

      <div class="booking-actions">
        <button type="button" id="staff-dialog-cancel" class="btn btn--secondary">Vazgeç</button>
        <button type="submit" id="staff-dialog-save" class="btn btn--primary">Kaydet</button>
      </div>
    </form>
  </dialog>

  <!-- Admin password reset -->
  <dialog class="form-dialog" id="password-dialog">
    <form id="password-form" novalidate>
      <h2>Parola sıfırla</h2>
      <p id="password-dialog-name"></p>
      <div class="booking-alert booking-alert--error" id="password-form-error" role="alert" hidden>
        <p id="password-form-error-message"></p>
      </div>
      <!-- Hidden username lets password managers store the new password for the right account -->
      <input type="text" id="reset-username" autocomplete="username" hidden>
      <label for="reset-password">Yeni parola <span class="field-hint">(en az 8 karakter)</span></label>
      <input type="password" id="reset-password" autocomplete="new-password" minlength="8" required>
      <div class="booking-actions">
        <button type="button" id="password-dialog-cancel" class="btn btn--secondary">Vazgeç</button>
        <button type="submit" class="btn btn--primary">Parolayı Değiştir</button>
      </div>
    </form>
  </dialog>

  <!-- Generic yes/no confirmation (deactivate, delete) -->
  <dialog class="confirm-dialog" id="confirm-dialog">
    <form method="dialog">
      <h2 id="confirm-title"></h2>
      <p id="confirm-text"></p>
      <div class="booking-actions">
        <button value="no" class="btn btn--secondary">Vazgeç</button>
        <button value="yes" id="confirm-yes" class="btn btn--danger"></button>
      </div>
    </form>
  </dialog>
</main>
`;

/** Render the page into `root`. params.me is the logged-in admin (from mountWithLayout). */
export function mount(root, { me }) {
  root.innerHTML = adminStaffPageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);

  let staff = new Map(); // id -> StaffProfile
  let editingId = null;  // null = creating
  let passwordId = null;
  let confirmAction = null;

  // ---------- alerts ----------

  function showError(message) {
    $("staff-notice").hidden = true;
    $("staff-error-message").textContent = message;
    $("staff-error").hidden = false;
  }
  function showNotice(message) {
    $("staff-error").hidden = true;
    $("staff-notice-message").textContent = message;
    $("staff-notice").hidden = false;
  }
  function formError(prefix, message) {
    $(`${prefix}-error-message`).textContent = message ?? "";
    $(`${prefix}-error`).hidden = !message;
  }

  // ---------- list ----------

  function row(s) {
    const self = s.id === me.id;
    return `
      <tr data-id="${s.id}" class="${s.is_active ? "" : "is-inactive"}">
        <td>${escapeHtml(s.first_name)} ${escapeHtml(s.last_name)}${self ? ' <span class="tag">Siz</span>' : ""}</td>
        <td data-label="Unvan">${escapeHtml(s.title)}</td>
        <td data-label="Kullanıcı adı">${escapeHtml(s.username)}</td>
        <td data-label="Rol">${ROLE_LABELS[s.role] ?? s.role}</td>
        <td data-label="Google Takvim">${s.google_calendar_id ? "Bağlı" : '<span class="text-muted">Bağlı değil</span>'}</td>
        <td><span class="status-badge" data-status="${s.is_active ? "active" : "inactive"}">${s.is_active ? "Aktif" : "Pasif"}</span></td>
        <td class="row-actions">
          <button type="button" class="btn btn--link" data-action="edit">Düzenle</button>
          <button type="button" class="btn btn--link" data-action="password">Parola</button>
          ${self ? "" : `
          <button type="button" class="btn btn--link" data-action="toggle-active">${s.is_active ? "Pasif yap" : "Aktif yap"}</button>
          <button type="button" class="btn btn--link btn--danger-text" data-action="delete">Sil</button>`}
        </td>
      </tr>`;
  }

  function render() {
    const list = [...staff.values()].sort((a, b) =>
      Number(b.is_active) - Number(a.is_active) ||
      `${a.first_name} ${a.last_name}`.localeCompare(`${b.first_name} ${b.last_name}`, "tr"));
    $("staff-rows").innerHTML = list.map(row).join("");
    $("staff-table").hidden = false;
  }

  async function load() {
    try {
      const data = await apiFetch("/staff/", { auth: true });
      staff = new Map(data.map((s) => [s.id, s]));
      render();
    } catch (e) {
      showError(e.message);
    } finally {
      $("staff-loading").hidden = true;
    }
  }

  // ---------- create / edit ----------

  function openStaffDialog(id = null) {
    editingId = id;
    const s = id === null ? null : staff.get(id);
    const isSelf = s?.id === me.id;

    $("staff-dialog-title").textContent = s ? `${s.first_name} ${s.last_name} – düzenle` : "Yeni personel";
    $("staff-create-fields").hidden = s !== null;
    $("staff-first-name").value = s?.first_name ?? "";
    $("staff-last-name").value = s?.last_name ?? "";
    $("staff-title").value = s?.title ?? "";
    $("staff-username").value = "";
    $("staff-password").value = "";
    $("staff-role").value = s?.role ?? "staff";
    $("staff-role").disabled = isSelf;
    $("staff-role-hint").hidden = !isSelf;
    $("staff-calendar").value = s?.google_calendar_id ?? "";
    formError("staff-form", null);
    $("staff-dialog").showModal();
    $("staff-first-name").focus();
  }

  function readStaffForm() {
    const values = {
      first_name: $("staff-first-name").value.trim(),
      last_name: $("staff-last-name").value.trim(),
      title: $("staff-title").value.trim(),
      role: $("staff-role").value,
      google_calendar_id: $("staff-calendar").value.trim() || null,
      username: $("staff-username").value.trim(),
      password: $("staff-password").value,
    };
    if (!values.first_name || !values.last_name || !values.title) {
      return [null, "Lütfen ad, soyad ve unvan alanlarını doldurun."];
    }
    if (editingId === null) {
      if (values.username.length < 3) return [null, "Kullanıcı adı en az 3 karakter olmalıdır."];
      if (values.password.length < 8) return [null, "Parola en az 8 karakter olmalıdır."];
    }
    return [values, null];
  }

  async function saveStaff(event) {
    event.preventDefault();
    const [v, error] = readStaffForm();
    if (error) return formError("staff-form", error);

    $("staff-dialog-save").disabled = true;
    try {
      let saved;
      if (editingId === null) {
        saved = await apiFetch("/staff/", { method: "POST", auth: true, body: v });
        showNotice(`${saved.first_name} ${saved.last_name} eklendi.`);
      } else {
        const old = staff.get(editingId);
        const base = `/staff/${editingId}`;
        // Each setting has its own endpoint; only call the ones that changed.
        saved = old;
        if (v.first_name !== old.first_name || v.last_name !== old.last_name || v.title !== old.title) {
          saved = await apiFetch(base, {
            method: "PATCH", auth: true,
            body: { first_name: v.first_name, last_name: v.last_name, title: v.title },
          });
        }
        if (v.role !== old.role && old.id !== me.id) {
          saved = await apiFetch(`${base}/role`, { method: "PUT", auth: true, body: { role: v.role } });
        }
        if (v.google_calendar_id !== old.google_calendar_id) {
          saved = await apiFetch(`${base}/calendar`, {
            method: "PUT", auth: true, body: { google_calendar_id: v.google_calendar_id },
          });
        }
        showNotice(`${saved.first_name} ${saved.last_name} güncellendi.`);
      }
      $("staff-dialog").close();
      await load(); // reload: a partial failure above may have saved some fields
    } catch (e) {
      formError("staff-form", e.message);
    } finally {
      $("staff-dialog-save").disabled = false;
    }
  }

  // ---------- password reset ----------

  function openPasswordDialog(id) {
    const s = staff.get(id);
    passwordId = id;
    $("password-dialog-name").textContent = `${s.first_name} ${s.last_name} (${s.username})`;
    $("reset-username").value = s.username;
    $("reset-password").value = "";
    formError("password-form", null);
    $("password-dialog").showModal();
    $("reset-password").focus();
  }

  async function savePassword(event) {
    event.preventDefault();
    const password = $("reset-password").value;
    if (password.length < 8) return formError("password-form", "Parola en az 8 karakter olmalıdır.");
    try {
      await apiFetch(`/staff/${passwordId}/password`, {
        method: "PUT", auth: true, body: { new_password: password },
      });
      $("password-dialog").close();
      const s = staff.get(passwordId);
      showNotice(`${s.first_name} ${s.last_name} için parola değiştirildi. Yeni parolayı kendisine iletin.`);
    } catch (e) {
      formError("password-form", e.message);
    }
  }

  // ---------- activate / deactivate / delete ----------

  function confirm({ title, text, yes, action }) {
    $("confirm-title").textContent = title;
    $("confirm-text").textContent = text;
    $("confirm-yes").textContent = yes;
    confirmAction = action;
    $("confirm-dialog").showModal();
  }

  async function setActive(id, isActive) {
    try {
      const saved = await apiFetch(`/staff/${id}/active`, {
        method: "PUT", auth: true, body: { is_active: isActive },
      });
      staff.set(id, saved);
      render();
      showNotice(`${saved.first_name} ${saved.last_name} ${isActive ? "aktif" : "pasif"} hale getirildi.`);
    } catch (e) {
      showError(e.message);
    }
  }

  async function deleteStaff(id) {
    const s = staff.get(id);
    try {
      await apiFetch(`/staff/${id}`, { method: "DELETE", auth: true });
      staff.delete(id);
      render();
      showNotice(`${s.first_name} ${s.last_name} silindi.`);
    } catch (e) {
      showError(e.message); // 409: has bookings -> message suggests deactivating instead
    }
  }

  function onRowAction(e) {
    const button = e.target.closest("button[data-action]");
    if (!button) return;
    const id = Number(button.closest("tr").dataset.id);
    const s = staff.get(id);
    const name = `${s.first_name} ${s.last_name}`;

    switch (button.dataset.action) {
      case "edit":
        openStaffDialog(id);
        break;
      case "password":
        openPasswordDialog(id);
        break;
      case "toggle-active":
        if (!s.is_active) { setActive(id, true); break; }
        confirm({
          title: "Personeli pasif yap",
          text: `${name} artık giriş yapamayacak ve müşterilere uzman olarak gösterilmeyecek. ` +
                "Geçmiş randevu kayıtları korunur. Bekleyen veya onaylanmış randevuları varsa ayrıca ilgilenmeniz gerekir.",
          yes: "Pasif yap",
          action: () => setActive(id, false),
        });
        break;
      case "delete":
        confirm({
          title: "Personeli sil",
          text: `${name} kalıcı olarak silinecek. Randevu kaydı olan personel silinemez; bu durumda pasif hale getirin.`,
          yes: "Sil",
          action: () => deleteStaff(id),
        });
        break;
    }
  }

  // ---------- events ----------

  $("staff-add").addEventListener("click", () => openStaffDialog());
  $("staff-rows").addEventListener("click", onRowAction);
  $("staff-form").addEventListener("submit", saveStaff);
  $("staff-dialog-cancel").addEventListener("click", () => $("staff-dialog").close());
  $("password-form").addEventListener("submit", savePassword);
  $("password-dialog-cancel").addEventListener("click", () => $("password-dialog").close());
  $("confirm-dialog").addEventListener("close", () => {
    const action = confirmAction;
    confirmAction = null;
    if ($("confirm-dialog").returnValue === "yes") action?.();
  });

  load();
  return () => { root.innerHTML = ""; };
}
