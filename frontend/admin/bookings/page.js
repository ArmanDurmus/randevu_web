// Admin: one booking with the client's contact details. /admin/bookings/{id}
// Linked from the Google Calendar event ("Randevu detayi") and from the requests page.
//
// API (admin token required): GET    /booking/{id}
//                             POST   /booking/{id}/accept
//                             POST   /booking/{id}/reject          { reason?: string }
//                             POST   /booking/{id}/calendar-sync
//                             DELETE /booking/{id}

import {
  apiFetch, formatDate, formatTime, formatDateTime, telHref, nowISO, STATUS_LABELS,
} from "../../components/api.js";

export const adminBookingPageTemplate = `
<main class="admin-page" id="admin-booking-page">
  <a href="/admin/requests" class="back-link">← Randevu Talepleri</a>

  <header class="admin-header">
    <h1>Randevu <span id="booking-id"></span></h1>
  </header>

  <div class="booking-alert booking-alert--error" id="booking-error" role="alert" hidden>
    <p id="booking-error-message"></p>
  </div>
  <div class="booking-alert booking-alert--success" id="booking-notice" role="status" hidden>
    <p id="booking-notice-message"></p>
  </div>

  <div class="booking-loading" id="booking-loading">Yükleniyor...</div>

  <!-- Filled from AdminBookingView -->
  <section class="booking-details" id="booking-details" hidden>
    <p class="status-badge" id="booking-status" data-status=""></p>
    <dl>
      <dt>Ad Soyad</dt>      <dd id="booking-name"></dd>
      <dt>Telefon</dt>       <dd><a id="booking-phone" href=""></a></dd>
      <dt>İşlem</dt>         <dd id="booking-procedure"></dd>
      <dt>Uzman</dt>         <dd id="booking-staff"></dd>
      <dt>Tarih</dt>         <dd id="booking-date"></dd>
      <dt>Saat</dt>          <dd id="booking-time"></dd>
      <dt>Talep tarihi</dt>  <dd id="booking-created"></dd>
      <dt>Google Takvim</dt> <dd id="booking-calendar"></dd>
    </dl>

    <!-- Buttons are shown/hidden depending on status (see renderActions) -->
    <div class="booking-actions" id="booking-actions">
      <button type="button" id="booking-accept" class="btn btn--primary" hidden>Onayla</button>
      <button type="button" id="booking-reject" class="btn btn--danger" hidden>Reddet</button>
      <button type="button" id="booking-calendar-retry" class="btn btn--secondary" hidden>Takvime Tekrar Ekle</button>
      <button type="button" id="booking-delete" class="btn btn--danger-outline">Kalıcı Olarak Sil</button>
    </div>
  </section>

  <!-- Shown after the booking is deleted -->
  <section class="booking-deleted" id="booking-deleted" hidden>
    <p>Randevu silindi.</p>
    <a href="/admin/requests" class="btn btn--primary">Taleplere dön</a>
  </section>

  <dialog class="confirm-dialog" id="reject-dialog">
    <form method="dialog">
      <h2>Talebi reddet</h2>
      <label for="reject-reason">Açıklama <span class="field-hint">(isteğe bağlı, müşteriye SMS ile gönderilir)</span></label>
      <textarea id="reject-reason" rows="3" maxlength="200"></textarea>
      <div class="booking-actions">
        <button value="no" class="btn btn--secondary">Vazgeç</button>
        <button value="yes" class="btn btn--danger">Reddet</button>
      </div>
    </form>
  </dialog>

  <dialog class="confirm-dialog" id="delete-dialog">
    <form method="dialog">
      <h2>Randevuyu sil</h2>
      <p>Randevu kalıcı olarak silinecek ve takvimden kaldırılacak. Yaklaşan bir randevuysa müşteriye iptal SMS'i gönderilir.</p>
      <div class="booking-actions">
        <button value="no" class="btn btn--secondary">Vazgeç</button>
        <button value="yes" class="btn btn--danger">Sil</button>
      </div>
    </form>
  </dialog>
</main>
`;

/**
 * Render the page into `root`. `bookingId` defaults to the last path segment
 * (/admin/bookings/{id}). Returns a cleanup function.
 */
export function mount(root, { bookingId = location.pathname.split("/").filter(Boolean).pop() } = {}) {
  root.innerHTML = adminBookingPageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);
  const base = `/booking/${encodeURIComponent(bookingId)}`;
  let booking = null;

  function showError(message) {
    $("booking-notice").hidden = true;
    $("booking-error-message").textContent = message;
    $("booking-error").hidden = false;
  }
  function showNotice(message) {
    $("booking-error").hidden = true;
    $("booking-notice-message").textContent = message;
    $("booking-notice").hidden = false;
  }

  function renderActions(b) {
    const upcoming = b.start_time > nowISO();
    $("booking-accept").hidden = !(b.status === "pending" && upcoming);
    $("booking-reject").hidden = !(b.status === "pending" && upcoming);
    $("booking-calendar-retry").hidden = !(b.status === "confirmed" && upcoming && !b.calendar_synced);
  }

  function render(b) {
    booking = b;
    $("booking-id").textContent = `#${b.id}`;
    $("booking-status").textContent = STATUS_LABELS[b.status] ?? b.status;
    $("booking-status").dataset.status = b.status;
    $("booking-name").textContent = `${b.first_name} ${b.last_name}`;
    $("booking-phone").textContent = b.phone_number;
    $("booking-phone").href = telHref(b.phone_number);
    $("booking-procedure").textContent = b.procedure_name;
    $("booking-staff").textContent = b.staff_name;
    $("booking-date").textContent = formatDate(b.start_time);
    $("booking-time").textContent = `${formatTime(b.start_time)} – ${formatTime(b.end_time)}`;
    $("booking-created").textContent = formatDateTime(b.created_at);
    $("booking-calendar").textContent =
      b.status !== "confirmed" ? "—" : b.calendar_synced ? "Eklendi" : "Eklenemedi";
    renderActions(b);
    $("booking-details").hidden = false;
  }

  async function load() {
    try {
      render(await apiFetch(base, { auth: true }));
    } catch (e) {
      showError(e.status === 404 ? "Randevu bulunamadı. Silinmiş olabilir." : e.message);
    } finally {
      $("booking-loading").hidden = true;
    }
  }

  /** Run an action with all buttons disabled; reload on 409 (state changed elsewhere). */
  async function act(fn, successMessage) {
    const buttons = $("booking-actions").querySelectorAll("button");
    buttons.forEach((b) => { b.disabled = true; });
    try {
      await fn();
      if (successMessage) showNotice(successMessage);
      window.dispatchEvent(new Event("pending-changed")); // update the nav badge
    } catch (e) {
      showError(e.message);
      if (e.status === 409) await load();
    } finally {
      buttons.forEach((b) => { b.disabled = false; });
    }
  }

  $("booking-accept").addEventListener("click", () => act(async () => {
    const result = await apiFetch(`${base}/accept`, { method: "POST", auth: true });
    render(result);
    showNotice(result.calendar_synced
      ? "Randevu onaylandı, takvime eklendi ve müşteriye SMS gönderildi."
      : "Randevu onaylandı ve müşteriye SMS gönderildi, ancak Google Takvim'e eklenemedi.");
  }));

  $("booking-reject").addEventListener("click", () => {
    $("reject-reason").value = "";
    $("reject-dialog").showModal();
  });
  $("reject-dialog").addEventListener("close", () => {
    if ($("reject-dialog").returnValue !== "yes") return;
    const reason = $("reject-reason").value.trim();
    act(async () => {
      render(await apiFetch(`${base}/reject`, {
        method: "POST", auth: true, body: { reason: reason || null },
      }));
    }, "Talep reddedildi ve müşteriye SMS gönderildi.");
  });

  $("booking-calendar-retry").addEventListener("click", () => act(async () => {
    const result = await apiFetch(`${base}/calendar-sync`, { method: "POST", auth: true });
    render(result);
    if (result.calendar_synced) showNotice("Randevu Google Takvim'e eklendi.");
    else showError("Google Takvim'e yine eklenemedi. Uzmanın takvim ayarını kontrol edin.");
  }));

  $("booking-delete").addEventListener("click", () => $("delete-dialog").showModal());
  $("delete-dialog").addEventListener("close", () => {
    if ($("delete-dialog").returnValue !== "yes") return;
    act(async () => {
      await apiFetch(base, { method: "DELETE", auth: true });
      $("booking-details").hidden = true;
      $("booking-notice").hidden = true;
      $("booking-deleted").hidden = false;
    });
  });

  load();
  return () => { root.innerHTML = ""; };
}
