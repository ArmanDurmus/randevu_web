// Admin: pending booking requests, soonest first. /admin/requests
// Accepting puts the booking on the staff member's Google Calendar and texts the client.
//
// API (admin token required): GET  /booking/requests
//                             POST /booking/{id}/accept
//                             POST /booking/{id}/reject   { reason?: string }

import {
  apiFetch, escapeHtml, formatDate, formatTime, formatDateTime, telHref,
} from "../../components/api.js";

const REFRESH_INTERVAL_MS = 60_000;

export const adminRequestsPageTemplate = `
<main class="admin-page" id="admin-requests-page">
  <header class="admin-header">
    <h1>Randevu Talepleri</h1>
    <p class="admin-subtitle" id="requests-count"></p>
    <button type="button" id="requests-refresh" class="btn btn--secondary">Yenile</button>
  </header>

  <div class="booking-alert booking-alert--error" id="requests-error" role="alert" hidden>
    <p id="requests-error-message"></p>
  </div>
  <div class="booking-alert booking-alert--success" id="requests-notice" role="status" hidden>
    <p id="requests-notice-message"></p>
  </div>

  <div class="booking-loading" id="requests-loading">Yükleniyor...</div>
  <p class="admin-empty" id="requests-empty" hidden>Bekleyen talep yok.</p>

  <!-- One card per pending request (filled from AdminBookingView) -->
  <ul class="request-list" id="request-list">
    <!--
    <li class="request-card" data-id="{id}">
      <p class="request-when">{date} {start}–{end}</p>
      <p class="request-client">{first_name} {last_name} · <a href="tel:{phone}">{phone}</a></p>
      <p class="request-meta">{procedure_name} · {staff_name}</p>
      <p class="request-created">Talep: {created_at}</p>
      <div class="request-actions">…</div>
    </li>
    -->
  </ul>

  <!-- Reject with an optional reason (sent to the client by SMS) -->
  <dialog class="confirm-dialog" id="reject-dialog">
    <form method="dialog">
      <h2>Talebi reddet</h2>
      <p id="reject-dialog-summary"></p>
      <label for="reject-reason">Açıklama <span class="field-hint">(isteğe bağlı, müşteriye SMS ile gönderilir)</span></label>
      <textarea id="reject-reason" rows="3" maxlength="200"
                placeholder="Örn. Bu saatte uzmanımız müsait değil, lütfen başka bir saat seçin."></textarea>
      <div class="booking-actions">
        <button value="no" class="btn btn--secondary">Vazgeç</button>
        <button value="yes" class="btn btn--danger">Reddet</button>
      </div>
    </form>
  </dialog>
</main>
`;

function requestCard(b) {
  return `
    <li class="request-card" data-id="${b.id}">
      <p class="request-when">
        <strong>${formatDate(b.start_time)}</strong> ${formatTime(b.start_time)}–${formatTime(b.end_time)}
      </p>
      <p class="request-client">
        ${escapeHtml(b.first_name)} ${escapeHtml(b.last_name)} ·
        <a href="${escapeHtml(telHref(b.phone_number))}">${escapeHtml(b.phone_number)}</a>
      </p>
      <p class="request-meta">${escapeHtml(b.procedure_name)} · ${escapeHtml(b.staff_name)}</p>
      <p class="request-created">Talep: ${formatDateTime(b.created_at)}</p>
      <div class="request-actions">
        <a href="/admin/bookings/${b.id}" class="btn btn--link">Detay</a>
        <button type="button" class="btn btn--danger" data-action="reject">Reddet</button>
        <button type="button" class="btn btn--primary" data-action="accept">Onayla</button>
      </div>
    </li>`;
}

/** Render the page into `root`. Returns a cleanup function (stops auto-refresh). */
export function mount(root) {
  root.innerHTML = adminRequestsPageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);

  let requests = new Map(); // id -> AdminBookingView
  let rejectingId = null;

  function showError(message) {
    $("requests-error-message").textContent = message;
    $("requests-error").hidden = false;
  }
  function showNotice(message) {
    $("requests-notice-message").textContent = message;
    $("requests-notice").hidden = false;
  }

  function render() {
    const list = [...requests.values()];
    $("request-list").innerHTML = list.map(requestCard).join("");
    $("requests-empty").hidden = list.length > 0;
    $("requests-count").textContent = list.length ? `${list.length} bekleyen talep` : "";
    // Keeps the badge in the shared layout's navigation in sync.
    window.dispatchEvent(new CustomEvent("pending-count", { detail: list.length }));
  }

  async function load() {
    try {
      const data = await apiFetch("/booking/requests", { auth: true });
      requests = new Map(data.map((b) => [b.id, b]));
      $("requests-error").hidden = true;
      render();
    } catch (e) {
      showError(e.message);
    } finally {
      $("requests-loading").hidden = true;
    }
  }

  function setCardBusy(id, busy) {
    const card = $("request-list").querySelector(`[data-id="${id}"]`);
    card?.querySelectorAll("button").forEach((b) => { b.disabled = busy; });
  }

  async function accept(id) {
    const b = requests.get(id);
    setCardBusy(id, true);
    try {
      const result = await apiFetch(`/booking/${id}/accept`, { method: "POST", auth: true });
      requests.delete(id);
      render();
      let message = `${b.first_name} ${b.last_name} – ${formatDateTime(b.start_time)} onaylandı.`;
      if (!result.calendar_synced) {
        message += " Ancak Google Takvim'e eklenemedi; detay sayfasından tekrar deneyebilirsiniz.";
      }
      showNotice(message);
    } catch (e) {
      showError(e.message);
      if (e.status === 409 || e.status === 404) await load(); // already handled elsewhere
      else setCardBusy(id, false);
    }
  }

  function openReject(id) {
    const b = requests.get(id);
    rejectingId = id;
    $("reject-dialog-summary").textContent =
      `${b.first_name} ${b.last_name} – ${b.procedure_name}, ${formatDateTime(b.start_time)}`;
    $("reject-reason").value = "";
    $("reject-dialog").showModal();
  }

  async function onRejectDialogClose() {
    const id = rejectingId;
    rejectingId = null;
    if ($("reject-dialog").returnValue !== "yes" || id === null) return;

    const reason = $("reject-reason").value.trim();
    setCardBusy(id, true);
    try {
      await apiFetch(`/booking/${id}/reject`, {
        method: "POST", auth: true, body: { reason: reason || null },
      });
      const b = requests.get(id);
      requests.delete(id);
      render();
      showNotice(`${b.first_name} ${b.last_name} talebi reddedildi ve müşteriye SMS gönderildi.`);
    } catch (e) {
      showError(e.message);
      if (e.status === 409 || e.status === 404) await load();
      else setCardBusy(id, false);
    }
  }

  $("requests-refresh").addEventListener("click", load);
  $("reject-dialog").addEventListener("close", onRejectDialogClose);
  $("request-list").addEventListener("click", (e) => {
    const button = e.target.closest("button[data-action]");
    if (!button) return;
    const id = Number(button.closest(".request-card").dataset.id);
    if (button.dataset.action === "accept") accept(id);
    else openReject(id);
  });

  // Pick up new requests automatically, but only while the tab is visible.
  const timer = setInterval(() => {
    if (document.visibilityState === "visible" && !$("reject-dialog").open) load();
  }, REFRESH_INTERVAL_MS);

  load();
  return () => {
    clearInterval(timer);
    root.innerHTML = "";
  };
}
