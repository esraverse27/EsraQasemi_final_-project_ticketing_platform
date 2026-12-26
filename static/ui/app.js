/* رابط وب ساده برای سامانه بلیت‌فروشی (از طریق API نسخه ۱) */
const API = "/api/v1";
const TOKEN_KEY = "eventplanet_demo_token";

const state = {
  token: localStorage.getItem(TOKEN_KEY) || "",
  user: null,
  events: [],
  reservations: [],
  orders: [],
  payments: [],
  tickets: [],
  notifications: [],
};

const $ = (id) => document.getElementById(id);

function showToast(message, kind = "") {
  const el = $("toast");
  el.textContent = message;
  el.className = `toast ${kind}`;
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 4500);
}

async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && state.token) headers["Authorization"] = `Bearer ${state.token}`;
  const response = await fetch(`${API}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  let data = {};
  try {
    data = await response.json();
  } catch (_) {
    data = {};
  }
  if (!response.ok) {
    let detail = data.detail || data.error || data;
    if (typeof detail !== "string") detail = JSON.stringify(detail);
    throw new Error(detail || `خطا (${response.status})`);
  }
  return data;
}

function itemsOf(data) {
  return Array.isArray(data) ? data : data.results || [];
}

function faDate(value) {
  if (!value) return "—";
  try {
    return new Intl.DateTimeFormat("fa-IR", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch (_) {
    return value;
  }
}

function faMoney(value, currency = "IRR") {
  if (value === null || value === undefined) return "—";
  try {
    return `${new Intl.NumberFormat("fa-IR").format(Number(value))} ${currency}`;
  } catch (_) {
    return `${value} ${currency}`;
  }
}

const STATUS_LABELS = {
  DRAFT: "پیش‌نویس",
  PENDING_REVIEW: "در انتظار تأیید",
  APPROVED: "تأییدشده",
  REJECTED: "ردشده",
  PUBLISHED: "منتشرشده",
  CANCELLED: "لغوشده",
  COMPLETED: "تکمیل‌شده",
  SCHEDULED: "برنامه‌ریزی‌شده",
  ON_SALE: "در حال فروش",
  ACTIVE: "فعال",
  EXPIRED: "منقضی‌شده",
  USED: "استفاده‌شده",
  PENDING: "در انتظار پرداخت",
  SUCCESS: "موفق",
  FAILED: "ناموفق",
  REFUNDED: "بازگشت وجه‌شده",
  PARTIALLY_REFUNDED: "بازگشت جزئی",
  CREATED: "ایجادشده",
  AWAITING_PAYMENT: "در انتظار پرداخت",
  INITIATED: "آغازشده",
  CONFIRMED: "تأییدشده",
  PAID: "پرداخت‌شده",
  ISSUED: "صدورشده",
  VALID: "معتبر",
  SOLD_OUT: "فروخته‌شده",
  POSTPONED: "به تعویق افتاده",
  REQUESTED: "درخواست‌شده",
};

const ROLE_LABELS = {
  SUPER_ADMIN: "مدیر کل پلتفرم",
  ADMIN: "مدیر پلتفرم",
  ORGANIZER: "برگزارکننده",
  EVENT_MANAGER: "مدیر رویداد",
  BOX_OFFICE: "باکس‌آفیس",
  CUSTOMER: "مشتری",
};

function badge(status) {
  const label = STATUS_LABELS[status] || status || "—";
  let tone = "";
  if (["PUBLISHED", "APPROVED", "ON_SALE", "ACTIVE", "SUCCESS", "PAID", "VALID", "ISSUED"].includes(status)) tone = "ok";
  else if (["PENDING", "PENDING_REVIEW", "SCHEDULED", "DRAFT", "CREATED", "AWAITING_PAYMENT", "INITIATED", "REQUESTED"].includes(status)) tone = "warn";
  else if (["CANCELLED", "REJECTED", "FAILED", "EXPIRED", "REFUNDED"].includes(status)) tone = "bad";
  return `<span class="badge ${tone}">${escapeHtml(label)}</span>`;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderAuth() {
  const loggedIn = Boolean(state.user);
  $("authSection").classList.toggle("hidden", loggedIn);
  $("tabs").classList.toggle("hidden", !loggedIn);
  document.querySelectorAll(".tab-panel").forEach((p) => {
    if (!loggedIn) p.classList.add("hidden");
  });
  if (loggedIn) {
    const roles = (state.user.roles || []).map((r) => ROLE_LABELS[r] || r).join("، ") || "کاربر";
    $("userLabel").textContent = `${state.user.email} (${roles})`;
    $("logoutBtn").classList.remove("hidden");
    activateTab("events");
  } else {
    $("userLabel").textContent = "مهمان";
    $("logoutBtn").classList.add("hidden");
  }
}

async function login(email, password) {
  const data = await api("/auth/login/", {
    method: "POST",
    body: { email, password },
    auth: false,
  });
  state.token = data.access;
  localStorage.setItem(TOKEN_KEY, state.token);
  await loadMe();
  showToast("ورود با موفقیت انجام شد.", "success");
  await refreshAll();
}

async function loadMe() {
  try {
    state.user = await api("/users/me/");
  } catch (_) {
    state.user = null;
    state.token = "";
    localStorage.removeItem(TOKEN_KEY);
  }
  renderAuth();
}

function activateTab(name) {
  document.querySelectorAll(".tab").forEach((b) =>
    b.classList.toggle("active", b.dataset.tab === name)
  );
  document.querySelectorAll(".tab-panel").forEach((p) =>
    p.classList.toggle("hidden", p.id !== `tab-${name}`)
  );
}

async function refreshAll() {
  if (!state.user) return;
  const jobs = [loadEvents(), loadReservations(), loadOrders(), loadPayments(), loadTickets(), loadNotifications()];
  if ((state.user.roles || []).some((r) => ["ADMIN", "SUPER_ADMIN"].includes(r))) {
    jobs.push(loadOverview());
  }
  await Promise.allSettled(jobs);
}

async function loadEvents() {
  state.events = itemsOf(await api("/events/"));
  renderEvents();
}

function renderEvents() {
  const host = $("eventsList");
  if (!state.events.length) {
    host.innerHTML = '<p class="empty">رویدادی یافت نشد.</p>';
    return;
  }
  host.innerHTML = state.events
    .map(
      (e) => `<div class="item">
        <div class="item-head">
          <h3>${escapeHtml(e.title)}</h3>
          ${badge(e.status)}
        </div>
        <p class="meta">${escapeHtml(e.organization_name || "")} · ${escapeHtml(e.category_name || "")} · ${escapeHtml(e.short_description || "")}</p>
        <div class="actions">
          <button class="btn btn-sm btn-primary" data-event-id="${e.id}" data-action="sessions">جلسه‌ها و بلیت‌ها</button>
        </div>
      </div>`
    )
    .join("");
}

async function openSessions(eventId) {
  const sessions = itemsOf(await api(`/events/${eventId}/sessions/`));
  const event = state.events.find((e) => e.id === eventId);
  $("sessionPanel").classList.remove("hidden");
  $("sessionTitle").textContent = `جلسه‌های ${event ? event.title : ""}`;
  if (!sessions.length) {
    $("sessionMeta").textContent = "برای این رویداد جلسه‌ای ثبت نشده است.";
    $("ticketTypes").innerHTML = "";
    return;
  }
  $("sessionMeta").textContent = `${sessions.length} جلسه ثبت‌شده است.`;
  $("ticketTypes").innerHTML = "";
  for (const s of sessions) {
    const [saleState, availability] = await Promise.all([
      api(`/sessions/${s.id}/availability/`).catch(() => null),
      api(`/sessions/${s.id}/ticket-availability/`).catch(() => null),
    ]);
    const types = availability?.ticket_types || [];
    const card = document.createElement("div");
    card.className = "item";
    card.innerHTML = `
      <div class="item-head">
        <strong>${faDate(s.starts_at)}</strong>
        ${badge(s.status)}
      </div>
      <p class="meta">تالار: ${escapeHtml(s.hall_name || "—")} · ${escapeHtml(s.venue_name || "")} · فروش: ${faDate(s.sales_start_at)} تا ${faDate(s.sales_end_at)}</p>
      <div class="list">
        ${
          types.length
            ? types
                .map((t) => {
                  const canBuy = saleState?.is_on_sale && t.available > 0 && t.sales_started && !t.sales_ended;
                  return `<div class="row between">
                    <span>${escapeHtml(t.name)}${t.has_seat_map ? " (صندلی‌دار)" : ""}</span>
                    <span class="meta">${faMoney(t.price, t.currency)} · باقی‌مانده: ${t.available}</span>
                    ${
                      canBuy
                        ? `<button class="btn btn-sm btn-primary" data-reserve-session="${s.id}" data-type-id="${t.ticket_type_id}">رزرو</button>`
                        : `<span class="badge">غیرقابل فروش</span>`
                    }
                  </div>`;
                })
                .join("")
            : '<p class="empty">نوع بلیتی تعریف نشده است.</p>'
        }
      </div>`;
    $("ticketTypes").appendChild(card);
  }
}

async function createReservation(sessionId, ticketTypeId) {
  const qty = Number(prompt("تعداد بلیت:", "1") || 1);
  if (!Number.isInteger(qty) || qty < 1) {
    showToast("تعداد بلیت معتبر نیست.", "error");
    return;
  }
  const res = await api(`/sessions/${sessionId}/reservations/`, {
    method: "POST",
    body: { items: [{ ticket_type_id: ticketTypeId, quantity: qty }] },
  });
  showToast("رزرو با موفقیت ایجاد شد (۱۵ دقیقه نگه‌داشته می‌شود).", "success");
  await Promise.allSettled([loadReservations(), loadEvents()]);
  return res;
}

async function loadReservations() {
  state.reservations = itemsOf(await api("/reservations/me/"));
  renderReservations();
}

function renderReservations() {
  const host = $("reservationsList");
  if (!state.reservations.length) {
    host.innerHTML = '<p class="empty">رزروی وجود ندارد.</p>';
    return;
  }
  host.innerHTML = state.reservations
    .map((r) => {
      const items = (r.items || [])
        .map((i) => `${escapeHtml(i.ticket_type_name || "")} × ${i.quantity} (${faMoney(i.unit_price)})`)
        .join("، ");
      return `<div class="item">
        <div class="item-head">
          <strong>${escapeHtml(r.session_title || "جلسه")}</strong>
          ${badge(r.status)}
        </div>
        <p class="meta">${items || "—"}</p>
        <p class="meta">انقضا: ${faDate(r.expires_at)}</p>
        <div class="actions">
          ${
            r.status === "ACTIVE"
              ? `<button class="btn btn-sm btn-primary" data-create-order="${r.id}">ایجاد سفارش و پرداخت</button>
                 <button class="btn btn-sm btn-danger" data-cancel-reservation="${r.id}">لغو رزرو</button>`
              : ""
          }
        </div>
      </div>`;
    })
    .join("");
}

async function createOrder(reservationId) {
  const order = await api("/orders/", {
    method: "POST",
    body: { reservation_id: reservationId },
  });
  await api(`/orders/${order.id}/payments/`, { method: "POST", body: {} });
  showToast("سفارش و پرداخت ایجاد شد. اکنون پرداخت دمو را تأیید کنید.", "success");
  await Promise.allSettled([loadOrders(), loadPayments(), loadReservations()]);
}

async function loadOrders() {
  state.orders = itemsOf(await api("/orders/"));
  renderOrders();
}

async function loadPayments() {
  state.payments = itemsOf(await api("/payments/"));
  renderOrders();
}

function paymentForOrder(orderId) {
  return state.payments.find((p) => p.order === orderId);
}

function renderOrders() {
  const host = $("ordersList");
  if (!state.orders.length) {
    host.innerHTML = '<p class="empty">سفارشی وجود ندارد.</p>';
    return;
  }
  host.innerHTML = state.orders
    .map((o) => {
      const payment = paymentForOrder(o.id);
      return `<div class="item">
        <div class="item-head">
          <strong>سفارش ${escapeHtml(o.order_number || String(o.id).slice(0, 8))}</strong>
          <span>${badge(o.status)} ${payment ? badge(payment.status) : ""}</span>
        </div>
        <p class="meta">${escapeHtml(o.session_title || "")} · جمع: ${faMoney(o.subtotal, o.currency)} · هزینه خدمات: ${faMoney(o.service_fee, o.currency)} · کل: ${faMoney(o.total_amount, o.currency)}</p>
        <div class="actions">
          ${
            payment && payment.status === "PENDING"
              ? `<button class="btn btn-sm btn-primary" data-pay="${payment.id}">تأیید پرداخت دمو</button>`
              : ""
          }
          ${!payment ? `<button class="btn btn-sm" data-initiate-payment="${o.id}">شروع پرداخت</button>` : ""}
        </div>
      </div>`;
    })
    .join("");
}

async function initiatePayment(orderId) {
  await api(`/orders/${orderId}/payments/`, { method: "POST", body: {} });
  showToast("پرداخت ایجاد شد.", "success");
  await Promise.allSettled([loadPayments(), loadOrders()]);
}

async function confirmDemoPayment(paymentId) {
  const response = await fetch("/demo/confirm-payment/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${state.token}`,
    },
    body: JSON.stringify({ payment_id: paymentId }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "تأیید پرداخت ناموفق بود.");
  showToast("پرداخت با موفقیت تأیید و بلیت‌ها صادر شدند.", "success");
  await Promise.allSettled([loadOrders(), loadPayments(), loadTickets(), loadReservations(), loadNotifications(), loadEvents()]);
}

async function loadTickets() {
  state.tickets = itemsOf(await api("/tickets/"));
  renderTickets();
}

function renderTickets() {
  const host = $("ticketsList");
  if (!state.tickets.length) {
    host.innerHTML = '<p class="empty">بلیتی صادر نشده است.</p>';
    return;
  }
  host.innerHTML = state.tickets
    .map(
      (t) => `<div class="item">
        <div class="item-head">
          <strong>${escapeHtml(t.event_title || "بلیت")}</strong>
          ${badge(t.status)}
        </div>
        <p class="meta">کد بلیت: <code>${escapeHtml(t.ticket_code)}</code> · صندلی: ${escapeHtml(t.seat_label || "آزاد")} · دارنده: ${escapeHtml(t.holder_name || "—")}</p>
        <p class="meta">توکن QR: <code>${escapeHtml(t.qr_token || "—")}</code> · چک‌این: ${faDate(t.checked_in_at)}</p>
        <div class="actions">
          <button class="btn btn-sm" data-copy-qr="${escapeHtml(t.qr_token || "")}">کپی توکن QR</button>
        </div>
      </div>`
    )
    .join("");
}

async function validateTicket(mode) {
  const qr = $("qrToken").value.trim();
  if (!qr) {
    showToast("توکن QR بلیت را وارد کنید.", "error");
    return;
  }
  const path = mode === "checkin" ? "/tickets/check-in/" : "/tickets/validate/";
  const data = await api(path, { method: "POST", body: { qr_token: qr } });
  showToast(mode === "checkin" ? "چک‌این بلیت با موفقیت ثبت شد." : "بلیت معتبر است.", "success");
  await Promise.allSettled([loadTickets(), loadNotifications()]);
  return data;
}

async function loadNotifications() {
  state.notifications = itemsOf(await api("/notifications/"));
  renderNotifications();
}

function renderNotifications() {
  const host = $("notificationsList");
  if (!state.notifications.length) {
    host.innerHTML = '<p class="empty">اعلانی وجود ندارد.</p>';
    return;
  }
  host.innerHTML = state.notifications
    .map(
      (n) => `<div class="item">
        <div class="item-head">
          <strong>${escapeHtml(n.title)}</strong>
          <span class="meta">${faDate(n.created_at)}</span>
        </div>
        <p class="meta">${escapeHtml(n.message || "")}</p>
        <div class="actions">
          ${n.is_read ? '<span class="badge ok">خوانده‌شده</span>' : `<button class="btn btn-sm" data-mark-read="${n.id}">علامت‌گذاری به‌عنوان خوانده‌شده</button>`}
        </div>
      </div>`
    )
    .join("");
}

async function loadOverview() {
  const [orgs, venues, cats, payments, refunds] = await Promise.allSettled([
    api("/organizations/"),
    api("/venues/"),
    api("/event-categories/"),
    api("/payments/"),
    api("/refunds/"),
  ]);
  const val = (r) => (r.status === "fulfilled" ? itemsOf(r.value).length : "—");
  $("overview").innerHTML = `
    <div class="item"><strong>سازمان‌ها:</strong> ${val(orgs)} · <strong>مکان‌ها:</strong> ${val(venues)} · <strong>دسته‌بندی‌ها:</strong> ${val(cats)}</div>
    <div class="item"><strong>پرداخت‌ها:</strong> ${val(payments)} · <strong>بازگشت وجه‌ها:</strong> ${val(refunds)}</div>
    <p class="meta">نمای کلی برای حساب مدیر پلتفرم و داده‌های دمو نمایش داده می‌شود.</p>`;
}

async function run(fn) {
  try {
    await fn();
  } catch (err) {
    showToast(err.message || "خطای ناشناخته", "error");
  }
}

document.addEventListener("click", (e) => {
  const target = e.target.closest("button");
  if (!target) return;

  if (target.dataset.email) {
    $("email").value = target.dataset.email;
    return;
  }
  if (target.classList.contains("tab")) {
    activateTab(target.dataset.tab);
    return;
  }
  if (target.dataset.action === "sessions") return run(() => openSessions(target.dataset.eventId));
  if (target.dataset.reserveSession) return run(() => createReservation(target.dataset.reserveSession, target.dataset.typeId));
  if (target.dataset.createOrder) return run(() => createOrder(target.dataset.createOrder));
  if (target.dataset.cancelReservation) {
    return run(async () => {
      await api(`/reservations/${target.dataset.cancelReservation}/cancel/`, { method: "POST", body: {} });
      showToast("رزرو لغو شد.", "success");
      await Promise.allSettled([loadReservations(), loadEvents()]);
    });
  }
  if (target.dataset.initiatePayment) return run(() => initiatePayment(target.dataset.initiatePayment));
  if (target.dataset.pay) return run(() => confirmDemoPayment(target.dataset.pay));
  if (target.id === "validateBtn") return run(() => validateTicket("validate"));
  if (target.id === "checkinBtn") return run(() => validateTicket("checkin"));
  if (target.dataset.copyQr) {
    navigator.clipboard?.writeText(target.dataset.copyQr);
    showToast("توکن QR کپی شد.", "success");
    return;
  }
  if (target.dataset.markRead) {
    return run(async () => {
      await api(`/notifications/${target.dataset.markRead}/mark-read/`, { method: "POST", body: {} });
      await loadNotifications();
    });
  }
});

$("authForm").addEventListener("submit", (e) => {
  e.preventDefault();
  run(() => login($("email").value.trim(), $("password").value));
});

$("registerBtn").addEventListener("click", () =>
  run(async () => {
    await api("/auth/register/", {
      method: "POST",
      auth: false,
      body: {
        email: $("email").value.trim(),
        password: $("password").value,
        first_name: "کاربر",
        last_name: "دمو",
      },
    });
    await login($("email").value.trim(), $("password").value);
    showToast("ثبت‌نام و ورود با موفقیت انجام شد.", "success");
  })
);

$("logoutBtn").addEventListener("click", () => {
  state.token = "";
  state.user = null;
  localStorage.removeItem(TOKEN_KEY);
  renderAuth();
  showToast("خروج انجام شد.");
});

for (const [btn, fn] of [
  ["refreshEvents", loadEvents],
  ["refreshOrders", () => Promise.allSettled([loadReservations(), loadOrders(), loadPayments()])],
  ["refreshTickets", loadTickets],
  ["refreshNotifications", loadNotifications],
  ["closeSession", () => $("sessionPanel").classList.add("hidden")],
]) {
  $(btn).addEventListener("click", () => run(fn));
}

loadMe();
