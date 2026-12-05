// Client "manage booking" page, opened from the SMS link: /manage/{token}
// Shows the booking and lets the client cancel it or request a new time.
// A new time always needs admin approval: the booking goes back to "pending".
//
// API: GET  /booking/manage/{token}
//      PUT  /booking/manage/{token}          (reschedule request)
//      POST /booking/manage/{token}/cancel
//      GET  /procedures, /staff/list-by-procedure, /booking/availability

import {
  apiFetch, escapeHtml, formatDate, formatTime, toISODate, nowISO,
  STATUS_LABELS, MAX_ADVANCE_DAYS,
} from "../components/api.js";

export const managePageTemplate = `
<main class="manage-page" id="manage-page">
  <header class="booking-header">
    <h1>Randevunuz</h1>
  </header>

  <div class="booking-loading" id="manage-loading">Yükleniyor...</div>

  <div class="booking-alert booking-alert--error" id="manage-error" role="alert" hidden>
    <p id="manage-error-message"></p>
  </div>
  <div class="booking-alert booking-alert--success" id="manage-success" role="status" hidden>
    <p id="manage-success-message"></p>
  </div>

  <!-- Booking details (filled from PublicBookingView) -->
  <section class="manage-details" id="manage-details" hidden>
    <p class="status-badge" id="manage-status" data-status=""></p>
    <p class="manage-status-note" id="manage-status-note"></p>
    <dl>
      <dt>İşlem</dt><dd id="manage-procedure"></dd>
      <dt>Uzman</dt><dd id="manage-staff"></dd>
      <dt>Tarih</dt><dd id="manage-date"></dd>
      <dt>Saat</dt> <dd id="manage-time"></dd>
    </dl>

    <!-- Only shown while the booking is pending/confirmed and still in the future -->
    <div class="booking-actions" id="manage-actions" hidden>
      <button type="button" id="manage-reschedule-btn" class="btn btn--secondary">Tarih / Saat Değiştir</button>
      <button type="button" id="manage-cancel-btn" class="btn btn--danger">Randevuyu İptal Et</button>
    </div>
  </section>

  <!-- Reschedule request -->
  <form class="booking-form" id="reschedule-form" novalidate hidden>
    <h2>Yeni tarih ve saat</h2>
    <p class="field-hint">Değişiklik talebiniz onaylanana kadar randevunuz "onay bekliyor" durumunda olur. Onaylandığında SMS ile bilgilendirileceksiniz.</p>

    <label for="reschedule-procedure">İşlem</label>
    <select id="reschedule-procedure" name="procedure_id" required></select>

    <label for="reschedule-staff">Uzman</label>
    <select id="reschedule-staff" name="staff_id" required></select>

    <label for="reschedule-date">Tarih</label>
    <input type="date" id="reschedule-date" name="date" required>

    <p class="field-label">Saat <span class="field-hint">(30 dakika)</span></p>
    <div class="time-slots" id="reschedule-slots" role="radiogroup" aria-label="Uygun saatler">
      <!-- <button type="button" class="time-slot" data-start="10:00" aria-pressed="false">10:00</button> -->
    </div>
    <p class="field-hint" id="reschedule-slots-empty" hidden>Bu gün için uygun saat yok. Lütfen başka bir gün seçin.</p>

    <div class="booking-actions">
      <button type="button" id="reschedule-back" class="btn btn--secondary">Vazgeç</button>
      <button type="submit" id="reschedule-submit" class="btn btn--primary" disabled>Değişiklik Talebi Gönder</button>
    </div>
  </form>

  <!-- Cancel confirmation -->
  <dialog class="confirm-dialog" id="cancel-dialog">
    <form method="dialog">
      <h2>Randevuyu iptal et</h2>
      <p>Randevunuzu iptal etmek istediğinize emin misiniz? Bu işlem geri alınamaz.</p>
      <div class="booking-actions">
        <button value="no" class="btn btn--secondary">Vazgeç</button>
        <button value="yes" class="btn btn--danger">Evet, iptal et</button>
      </div>
    </form>
  </dialog>
</main>
`;

const STATUS_NOTES = {
  pending: "Talebiniz alındı ve onay bekliyor. Onaylandığında SMS ile bilgilendirileceksiniz.",
  confirmed: "Randevunuz onaylandı. Sizi bekliyoruz.",
  rejected: "Bu randevu talebi onaylanamadı.",
  cancelled: "Bu randevu iptal edildi.",
};

/**
 * Render the page into `root`. `token` defaults to the last path segment (/manage/{token}).
 * Returns a cleanup function.
 */
export function mount(root, { token = location.pathname.split("/").filter(Boolean).pop() } = {}) {
  root.innerHTML = managePageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);
  const base = `/booking/manage/${encodeURIComponent(token)}`;

  let booking = null;
  let selectedSlot = null;
  let slotRequest = 0; // ignore out-of-order availability responses

  function showError(message) {
    $("manage-success").hidden = true;
    $("manage-error-message").textContent = message;
    $("manage-error").hidden = false;
  }
  function showSuccess(message) {
    $("manage-error").hidden = true;
    $("manage-success-message").textContent = message;
    $("manage-success").hidden = false;
  }
  function clearAlerts() {
    $("manage-error").hidden = true;
    $("manage-success").hidden = true;
  }

  function render(b) {
    booking = b;
    const isPast = b.start_time <= nowISO();
    const isActive = b.status === "pending" || b.status === "confirmed";
    const canChange = isActive && !isPast;

    $("manage-status").textContent = STATUS_LABELS[b.status] ?? b.status;
    $("manage-status").dataset.status = b.status;
    $("manage-status-note").textContent = isActive && isPast
      ? "Bu randevunun saati geçtiği için değişiklik yapılamaz."
      : STATUS_NOTES[b.status];
    $("manage-procedure").textContent = b.procedure_name;
    $("manage-staff").textContent = b.staff_name;
    $("manage-date").textContent = formatDate(b.start_time);
    $("manage-time").textContent = `${formatTime(b.start_time)} – ${formatTime(b.end_time)}`;
    $("manage-actions").hidden = !canChange;
    $("manage-details").hidden = false;
  }

  async function load() {
    try {
      render(await apiFetch(base));
    } catch (e) {
      showError(e.status === 404 ? "Randevu bulunamadı. Bağlantı hatalı veya eksik olabilir." : e.message);
    } finally {
      $("manage-loading").hidden = true;
    }
  }

  // ---------- reschedule ----------

  function fillSelect(select, items, valueOf, labelOf, selected) {
    select.innerHTML = items
      .map((i) => `<option value="${escapeHtml(valueOf(i))}">${escapeHtml(labelOf(i))}</option>`)
      .join("");
    if (items.some((i) => String(valueOf(i)) === String(selected))) select.value = String(selected);
  }

  async function loadStaff(procedureId, selectedStaffId) {
    const select = $("reschedule-staff");
    try {
      const staff = await apiFetch(`/staff/list-by-procedure?procedure_id=${procedureId}`);
      fillSelect(select, staff, (s) => s.id, (s) => `${s.first_name} ${s.last_name} – ${s.title}`, selectedStaffId);
    } catch (e) {
      select.innerHTML = "";
      if (e.status !== 404) showError(e.message); // 404 = nobody does this procedure
    }
  }

  function selectSlot(button) {
    selectedSlot = button?.dataset.start ?? null;
    for (const b of $("reschedule-slots").querySelectorAll(".time-slot")) {
      b.setAttribute("aria-pressed", String(b === button));
    }
    $("reschedule-submit").disabled = selectedSlot === null;
  }

  async function loadSlots() {
    const staffId = $("reschedule-staff").value;
    const date = $("reschedule-date").value;
    const container = $("reschedule-slots");
    selectSlot(null);
    container.innerHTML = "";
    $("reschedule-slots-empty").hidden = true;
    if (!staffId || !date) return;

    const request = ++slotRequest;
    try {
      const { slots } = await apiFetch(`/booking/availability?staff_id=${staffId}&date=${date}`);
      if (request !== slotRequest) return;
      container.innerHTML = slots
        .map((s) => `<button type="button" class="time-slot" data-start="${s}" aria-pressed="false">${s}</button>`)
        .join("");
      $("reschedule-slots-empty").hidden = slots.length > 0;
    } catch (e) {
      if (request === slotRequest) showError(e.message);
    }
  }

  async function openReschedule() {
    clearAlerts();
    const today = new Date();
    const max = new Date();
    max.setDate(today.getDate() + MAX_ADVANCE_DAYS);
    const dateInput = $("reschedule-date");
    dateInput.min = toISODate(today);
    dateInput.max = toISODate(max);
    const current = booking.start_time.slice(0, 10);
    dateInput.value = current >= dateInput.min && current <= dateInput.max ? current : dateInput.min;

    $("manage-actions").hidden = true;
    $("reschedule-form").hidden = false;

    try {
      const procedures = await apiFetch("/procedures/");
      fillSelect($("reschedule-procedure"), procedures, (p) => p.id, (p) => p.operation, booking.procedure_id);
      await loadStaff($("reschedule-procedure").value, booking.staff_id);
      await loadSlots();
    } catch (e) {
      showError(e.message);
    }
  }

  function closeReschedule() {
    $("reschedule-form").hidden = true;
    render(booking);
  }

  async function submitReschedule(event) {
    event.preventDefault();
    if (!selectedSlot) return;
    const submit = $("reschedule-submit");
    submit.disabled = true;
    try {
      const updated = await apiFetch(base, {
        method: "PUT",
        body: {
          procedure_id: Number($("reschedule-procedure").value),
          staff_id: Number($("reschedule-staff").value),
          start_time: `${$("reschedule-date").value}T${selectedSlot}:00`,
        },
      });
      $("reschedule-form").hidden = true;
      render(updated);
      showSuccess("Değişiklik talebiniz alındı. Onaylandığında SMS ile bilgilendirileceksiniz.");
    } catch (e) {
      showError(e.message);
      if (e.status === 409 || e.status === 422) await loadSlots(); // slot was taken meanwhile
      else submit.disabled = false;
    }
  }

  // ---------- cancel ----------

  function openCancel() {
    clearAlerts();
    $("cancel-dialog").showModal();
  }

  async function onCancelDialogClose() {
    if ($("cancel-dialog").returnValue !== "yes") return;
    $("manage-cancel-btn").disabled = true;
    try {
      render(await apiFetch(`${base}/cancel`, { method: "POST" }));
      showSuccess("Randevunuz iptal edildi.");
    } catch (e) {
      showError(e.message);
    } finally {
      $("manage-cancel-btn").disabled = false;
    }
  }

  // ---------- events ----------

  $("manage-reschedule-btn").addEventListener("click", openReschedule);
  $("manage-cancel-btn").addEventListener("click", openCancel);
  $("cancel-dialog").addEventListener("close", onCancelDialogClose);
  $("reschedule-back").addEventListener("click", closeReschedule);
  $("reschedule-form").addEventListener("submit", submitReschedule);
  $("reschedule-procedure").addEventListener("change", async (e) => {
    await loadStaff(e.target.value, $("reschedule-staff").value);
    await loadSlots();
  });
  $("reschedule-staff").addEventListener("change", loadSlots);
  $("reschedule-date").addEventListener("change", loadSlots);
  $("reschedule-slots").addEventListener("click", (e) => {
    const button = e.target.closest(".time-slot");
    if (button) selectSlot(button);
  });

  load();
  return () => { root.innerHTML = ""; };
}
