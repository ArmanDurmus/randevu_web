// Booking request page. /booking
// Fields mirror backend/schemas/booking_schema.py (BookingRequest / PublicBookingView).
// Elements that JS needs to read or update have an id; repeated items use data-* attributes.
//
// The client sends a *request*: it waits for an admin to accept it, and the client
// is told by SMS. Only free times within working hours are offered.
//
// API: GET  /procedures/
//      GET  /staff/list-by-procedure?procedure_id={id}
//      GET  /booking/availability?staff_id={id}&date=YYYY-MM-DD
//      POST /booking/

import {
  apiFetch, escapeHtml, formatDate, formatTime, toISODate, MAX_ADVANCE_DAYS,
} from "../components/api.js";

export const bookingPageTemplate = `
<main class="booking-page" id="booking-page">
  <header class="booking-header">
    <h1>Randevu Talebi</h1>
    <p class="booking-subtitle">İşleminizi, uzmanınızı ve size uygun saati seçin. Talebiniz onaylandığında SMS ile bilgilendirileceksiniz.</p>
  </header>

  <!-- Shown while procedures are being fetched -->
  <div class="booking-loading" id="booking-loading" hidden>Yükleniyor...</div>

  <!-- Error banner (validation errors, slot taken, network errors) -->
  <div class="booking-alert booking-alert--error" id="booking-error" role="alert" hidden>
    <p id="booking-error-message"></p>
  </div>

  <form class="booking-form" id="booking-form" novalidate>
    <!-- Step 1: Procedure (filled from GET /procedures/) -->
    <fieldset class="booking-step" id="step-procedure">
      <legend>1. İşlem</legend>
      <label for="procedure-select">İşlem seçin</label>
      <select id="procedure-select" name="procedure_id" required>
        <option value="" disabled selected>İşlem seçin</option>
        <!-- <option value="{procedure.id}">{procedure.operation}</option> -->
      </select>
      <small class="field-error" id="procedure-error" hidden></small>
    </fieldset>

    <!-- Step 2: Staff (filled from GET /staff/list-by-procedure?procedure_id={id}) -->
    <fieldset class="booking-step" id="step-staff" disabled>
      <legend>2. Uzman</legend>
      <label for="staff-select">Uzman seçin</label>
      <select id="staff-select" name="staff_id" required>
        <option value="" disabled selected>Önce bir işlem seçin</option>
        <!-- <option value="{staff.id}">{staff.first_name} {staff.last_name} – {staff.title}</option> -->
      </select>
      <small class="field-error" id="staff-error" hidden></small>
    </fieldset>

    <!-- Step 3: Date and a free time (from GET /booking/availability) -->
    <fieldset class="booking-step" id="step-datetime" disabled>
      <legend>3. Tarih ve Saat</legend>

      <label for="booking-date">Tarih</label>
      <input type="date" id="booking-date" name="date" required>
      <small class="field-error" id="date-error" hidden></small>

      <!-- Every booking lasts 30 minutes; the backend sets end_time -->
      <p class="field-label">Saat <span class="field-hint">(30 dakika)</span></p>
      <div class="time-slots" id="time-slots" role="radiogroup" aria-label="Uygun saatler">
        <!-- <button type="button" class="time-slot" data-start="10:00" aria-pressed="false">10:00</button> -->
      </div>
      <p class="field-hint" id="time-slots-empty" hidden>Bu gün için uygun saat yok. Lütfen başka bir gün seçin.</p>
      <small class="field-error" id="time-error" hidden></small>
    </fieldset>

    <!-- Step 4: Customer details -->
    <fieldset class="booking-step" id="step-customer">
      <legend>4. Bilgileriniz</legend>

      <label for="first-name">Ad</label>
      <input type="text" id="first-name" name="first_name" autocomplete="given-name" maxlength="50" required>
      <small class="field-error" id="first-name-error" hidden></small>

      <label for="last-name">Soyad</label>
      <input type="text" id="last-name" name="last_name" autocomplete="family-name" maxlength="50" required>
      <small class="field-error" id="last-name-error" hidden></small>

      <label for="phone-number">Cep telefonu</label>
      <input type="tel" id="phone-number" name="phone_number" autocomplete="tel"
             inputmode="tel" placeholder="5XX XXX XX XX" required>
      <small class="field-error" id="phone-error" hidden></small>
    </fieldset>

    <!-- Summary before submitting (shown once every step is filled) -->
    <section class="booking-summary" id="booking-summary" hidden>
      <h2>Talep Özeti</h2>
      <dl>
        <dt>İşlem</dt>   <dd id="summary-procedure"></dd>
        <dt>Uzman</dt>   <dd id="summary-staff"></dd>
        <dt>Tarih</dt>   <dd id="summary-date"></dd>
        <dt>Saat</dt>    <dd id="summary-time"></dd>
        <dt>Ad Soyad</dt><dd id="summary-name"></dd>
        <dt>Telefon</dt> <dd id="summary-phone"></dd>
      </dl>
    </section>

    <div class="booking-actions">
      <button type="reset" id="booking-reset" class="btn btn--secondary">Temizle</button>
      <button type="submit" id="booking-submit" class="btn btn--primary">Talep Gönder</button>
    </div>
  </form>

  <!-- Shown after POST /booking/ succeeds (filled from PublicBookingView + form values) -->
  <section class="booking-confirmation" id="booking-confirmation" hidden>
    <h2>Randevu talebiniz alındı</h2>
    <p>Talebiniz onay bekliyor. Onaylandığında <strong id="confirm-phone"></strong> numarasına SMS ile bilgilendirileceksiniz. SMS'teki bağlantıdan talebinizi iptal edebilirsiniz.</p>
    <dl>
      <dt>Ad Soyad</dt> <dd id="confirm-name"></dd>
      <dt>İşlem</dt>    <dd id="confirm-procedure"></dd>
      <dt>Uzman</dt>    <dd id="confirm-staff"></dd>
      <dt>Tarih</dt>    <dd id="confirm-date"></dd>
      <dt>Saat</dt>     <dd id="confirm-time"></dd>
    </dl>
    <button type="button" id="booking-new" class="btn btn--primary">Yeni Talep</button>
  </section>
</main>
`;

/** Same rules as normalize_tr_mobile() in booking_schema.py. Returns "5XXXXXXXXX" or null. */
function normalizePhone(value) {
  let digits = value.replace(/\D/g, "");
  if (digits.length === 12 && digits.startsWith("90")) digits = digits.slice(2);
  else if (digits.length === 11 && digits.startsWith("0")) digits = digits.slice(1);
  return /^5\d{9}$/.test(digits) ? digits : null;
}

/** "5321234567" -> "0532 123 45 67" */
function formatPhone(digits) {
  return `0${digits.slice(0, 3)} ${digits.slice(3, 6)} ${digits.slice(6, 8)} ${digits.slice(8)}`;
}

/** Render the page into `root`. Returns a cleanup function. */
export function mount(root) {
  root.innerHTML = bookingPageTemplate;
  const $ = (id) => root.querySelector(`#${id}`);

  let selectedSlot = null;
  let slotRequest = 0; // ignore out-of-order availability responses

  // ---------- alerts & field errors ----------

  function showError(message) {
    $("booking-error-message").textContent = message;
    $("booking-error").hidden = false;
    $("booking-error").scrollIntoView({ behavior: "smooth", block: "center" });
  }

  function setFieldError(id, message) {
    $(id).textContent = message ?? "";
    $(id).hidden = !message;
  }

  function clearErrors() {
    $("booking-error").hidden = true;
    for (const el of root.querySelectorAll(".field-error")) el.hidden = true;
  }

  // ---------- step 1 & 2: procedure -> staff ----------

  async function loadProcedures() {
    $("booking-loading").hidden = false;
    try {
      const procedures = await apiFetch("/procedures/");
      $("procedure-select").innerHTML =
        `<option value="" disabled selected>İşlem seçin</option>` +
        procedures.map((p) => `<option value="${p.id}">${escapeHtml(p.operation)}</option>`).join("");
    } catch (e) {
      showError(e.message);
    } finally {
      $("booking-loading").hidden = true;
    }
  }

  async function onProcedureChange() {
    const staffSelect = $("staff-select");
    staffSelect.innerHTML = `<option value="" disabled selected>Yükleniyor...</option>`;
    $("step-staff").disabled = true;
    $("step-datetime").disabled = true;
    setFieldError("staff-error", null);
    resetSlots();
    updateSummary();

    try {
      const staff = await apiFetch(`/staff/list-by-procedure?procedure_id=${$("procedure-select").value}`);
      staffSelect.innerHTML =
        `<option value="" disabled selected>Uzman seçin</option>` +
        staff.map((s) =>
          `<option value="${s.id}">${escapeHtml(`${s.first_name} ${s.last_name} – ${s.title}`)}</option>`
        ).join("");
      $("step-staff").disabled = false;
    } catch (e) {
      staffSelect.innerHTML = `<option value="" disabled selected>Uygun uzman yok</option>`;
      if (e.status === 404) setFieldError("staff-error", e.message);
      else showError(e.message);
    }
  }

  function onStaffChange() {
    $("step-datetime").disabled = false;
    loadSlots();
  }

  // ---------- step 3: date -> free slots ----------

  function resetSlots() {
    slotRequest++;
    selectedSlot = null;
    $("time-slots").innerHTML = "";
    $("time-slots-empty").hidden = true;
  }

  function selectSlot(button) {
    selectedSlot = button?.dataset.start ?? null;
    for (const b of $("time-slots").querySelectorAll(".time-slot")) {
      b.setAttribute("aria-pressed", String(b === button));
    }
    if (selectedSlot) setFieldError("time-error", null);
    updateSummary();
  }

  async function loadSlots() {
    resetSlots();
    updateSummary();
    const staffId = $("staff-select").value;
    const date = $("booking-date").value;
    if (!staffId || !date) return;

    const request = slotRequest;
    try {
      const { slots } = await apiFetch(`/booking/availability?staff_id=${staffId}&date=${date}`);
      if (request !== slotRequest) return;
      $("time-slots").innerHTML = slots
        .map((s) => `<button type="button" class="time-slot" data-start="${s}" aria-pressed="false">${s}</button>`)
        .join("");
      $("time-slots-empty").hidden = slots.length > 0;
    } catch (e) {
      if (request === slotRequest) showError(e.message);
    }
  }

  function initDateInput() {
    const today = new Date();
    const max = new Date();
    max.setDate(today.getDate() + MAX_ADVANCE_DAYS);
    const input = $("booking-date");
    input.min = toISODate(today);
    input.max = toISODate(max);
    input.value = toISODate(today);
  }

  // ---------- summary & submit ----------

  function selectedText(select) {
    return select.value ? select.options[select.selectedIndex].text : "";
  }

  function updateSummary() {
    const phone = normalizePhone($("phone-number").value);
    const ready = $("procedure-select").value && $("staff-select").value && selectedSlot &&
      $("first-name").value.trim() && $("last-name").value.trim() && phone;

    $("booking-summary").hidden = !ready;
    if (!ready) return;
    $("summary-procedure").textContent = selectedText($("procedure-select"));
    $("summary-staff").textContent = selectedText($("staff-select"));
    $("summary-date").textContent = formatDate($("booking-date").value);
    $("summary-time").textContent = selectedSlot;
    $("summary-name").textContent = `${$("first-name").value.trim()} ${$("last-name").value.trim()}`;
    $("summary-phone").textContent = formatPhone(phone);
  }

  /** Returns the request body, or null after showing field errors. */
  function validate() {
    clearErrors();
    let ok = true;
    const fail = (id, message) => { setFieldError(id, message); ok = false; };

    if (!$("procedure-select").value) fail("procedure-error", "Lütfen bir işlem seçin.");
    if (!$("staff-select").value) fail("staff-error", "Lütfen bir uzman seçin.");
    if (!$("booking-date").value) fail("date-error", "Lütfen bir tarih seçin.");
    if (!selectedSlot) fail("time-error", "Lütfen uygun bir saat seçin.");
    if (!$("first-name").value.trim()) fail("first-name-error", "Lütfen adınızı girin.");
    if (!$("last-name").value.trim()) fail("last-name-error", "Lütfen soyadınızı girin.");
    const phone = normalizePhone($("phone-number").value);
    if (!phone) fail("phone-error", "Lütfen geçerli bir cep telefonu numarası girin (5XX XXX XX XX).");

    if (!ok) return null;
    return {
      procedure_id: Number($("procedure-select").value),
      staff_id: Number($("staff-select").value),
      start_time: `${$("booking-date").value}T${selectedSlot}:00`,
      first_name: $("first-name").value.trim(),
      last_name: $("last-name").value.trim(),
      phone_number: phone,
    };
  }

  async function submit(event) {
    event.preventDefault();
    const body = validate();
    if (!body) return;

    $("booking-submit").disabled = true;
    try {
      const result = await apiFetch("/booking/", { method: "POST", body });
      $("confirm-phone").textContent = formatPhone(body.phone_number);
      $("confirm-name").textContent = `${body.first_name} ${body.last_name}`;
      $("confirm-procedure").textContent = result.procedure_name;
      $("confirm-staff").textContent = result.staff_name;
      $("confirm-date").textContent = formatDate(result.start_time);
      $("confirm-time").textContent = `${formatTime(result.start_time)} – ${formatTime(result.end_time)}`;
      $("booking-form").hidden = true;
      $("booking-confirmation").hidden = false;
      $("booking-confirmation").scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      showError(e.message);
      if (e.status === 409 || e.status === 422) loadSlots(); // the slot was taken meanwhile
    } finally {
      $("booking-submit").disabled = false;
    }
  }

  function resetForm() {
    // Runs after the browser's native reset has cleared the inputs.
    setTimeout(() => {
      clearErrors();
      $("staff-select").innerHTML = `<option value="" disabled selected>Önce bir işlem seçin</option>`;
      $("step-staff").disabled = true;
      $("step-datetime").disabled = true;
      initDateInput();
      resetSlots();
      updateSummary();
    });
  }

  function startNew() {
    $("booking-form").reset();
    resetForm();
    $("booking-confirmation").hidden = true;
    $("booking-form").hidden = false;
  }

  // ---------- events ----------

  $("procedure-select").addEventListener("change", onProcedureChange);
  $("staff-select").addEventListener("change", onStaffChange);
  $("booking-date").addEventListener("change", loadSlots);
  $("time-slots").addEventListener("click", (e) => {
    const button = e.target.closest(".time-slot");
    if (button) selectSlot(button);
  });
  for (const id of ["first-name", "last-name", "phone-number"]) {
    $(id).addEventListener("input", updateSummary);
  }
  $("booking-form").addEventListener("submit", submit);
  $("booking-form").addEventListener("reset", resetForm);
  $("booking-new").addEventListener("click", startNew);

  initDateInput();
  loadProcedures();
  return () => { root.innerHTML = ""; };
}
