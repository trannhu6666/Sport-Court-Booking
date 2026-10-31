(function () {
  "use strict";
  const api = window.TV3;
  const page = document.body.dataset.page;

  function tableRow(booking, role) {
    const detail = role === "admin" ? `admin/booking-detail.html?id=${encodeURIComponent(booking.id)}` : `owner/booking-detail.html?id=${encodeURIComponent(booking.id)}`;
    const customer = role === "admin" ? `<td>Customer #${api.escape(booking.customer_id)}</td>` : "";
    return `<tr><td><span class="tv3-primary-cell">${api.escape(booking.booking_code)}</span><div class="small text-secondary">#${api.escape(booking.id)}</div></td><td>${api.escape(booking.court_name || `Court #${booking.court_id}`)}<div class="small text-secondary">Venue #${api.escape(booking.venue_id)}</div></td>${customer}<td>${api.escape(api.dateTime(booking.start_time))}</td><td>${api.money(booking.total_amount)}</td><td>${api.statusBadge(booking.status)}</td><td><a class="btn btn-sm btn-outline-secondary" href="${detail}">View</a></td></tr>`;
  }

  async function bookings(role) {
    const body = document.querySelector("#bookings-body");
    const message = document.querySelector("#page-message");
    const search = document.querySelector("#booking-search");
    const filter = document.querySelector("#status-filter");
    const summary = document.querySelector("#summary-cards");
    let records = [];
    try {
      records = await api.request("booking", role === "admin" ? "/api/v1/admin/bookings?offset=0&limit=100" : "/api/v1/owner/bookings?offset=0&limit=100");
      function render() {
        const q = search.value.trim().toLowerCase();
        const status = filter.value;
        const visible = records.filter((row) => (!status || row.status === status) && (!q || `${row.booking_code} ${row.court_id} ${row.venue_id} ${row.customer_id}`.toLowerCase().includes(q)));
      body.innerHTML = visible.length ? visible.map((row) => tableRow(row, role)).join("") : `<tr><td colspan="${role === "admin" ? 7 : 6}"><div class="tv3-empty">Không có booking trong dữ liệu đã tải.</div></td></tr>`;
        if (summary) {
          const paid = records.filter((row) => ["CONFIRMED", "CHECKED_IN", "COMPLETED"].includes(row.status)).length;
          const checked = records.filter((row) => row.status === "CHECKED_IN").length;
          const revenue = records.filter((row) => ["CONFIRMED", "CHECKED_IN", "COMPLETED"].includes(row.status)).reduce((sum, row) => sum + Number(row.total_amount || 0), 0);
          summary.innerHTML = `<div class="col-6 col-xl-3"><div class="tv3-stat"><div class="tv3-stat-label">Booking đã tải</div><div class="tv3-stat-value">${records.length}</div><div class="tv3-stat-note">Tối đa 100 bản ghi gần nhất</div></div></div><div class="col-6 col-xl-3"><div class="tv3-stat"><div class="tv3-stat-label">Đã xác nhận / check-in</div><div class="tv3-stat-value">${paid}</div><div class="tv3-stat-note">Trong tập dữ liệu đã tải</div></div></div><div class="col-6 col-xl-3"><div class="tv3-stat"><div class="tv3-stat-label">Đã check-in</div><div class="tv3-stat-value">${checked}</div><div class="tv3-stat-note">Trong tập dữ liệu đã tải</div></div></div><div class="col-6 col-xl-3"><div class="tv3-stat"><div class="tv3-stat-label">Giá trị đã xác nhận</div><div class="tv3-stat-value fs-5">${api.money(revenue)}</div><div class="tv3-stat-note">Không phải tổng doanh thu toàn hệ thống</div></div></div>`;
        }
      }
      search.addEventListener("input", render);
      filter.addEventListener("change", render);
      render();
    } catch (error) {
      body.innerHTML = "";
      api.showMessage(message, role === "owner" && error.status === 503 ? "BLOCKED: Owner booking list đang fail-closed cho đến khi TV2 cung cấp contract xác minh quyền sở hữu venue." : api.apiError(error), error.status === 503 ? "warning" : "danger");
      const limit = document.querySelector("#scope-note");
      if (limit) limit.hidden = false;
    }
  }

  async function detail() {
    const id = new URLSearchParams(location.search).get("id");
    const message = document.querySelector("#page-message");
    if (!id) return api.showMessage(message, "Thiếu booking ID.", "warning");
    try {
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}`);
      api.text(document.querySelector("#detail-code"), booking.booking_code);
      api.text(document.querySelector("#detail-customer"), `Customer #${booking.customer_id}`);
      api.text(document.querySelector("#detail-court"), booking.court_name || `Court #${booking.court_id}`);
      api.text(document.querySelector("#detail-venue"), `Venue #${booking.venue_id}`);
      api.text(document.querySelector("#detail-slot"), `Slot #${booking.slot_id}`);
      api.text(document.querySelector("#detail-time"), `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`);
      api.text(document.querySelector("#detail-amount"), api.money(booking.total_amount));
      api.text(document.querySelector("#detail-hold"), api.dateTime(booking.hold_expires_at));
      const badge = document.querySelector("#detail-status");
      badge.outerHTML = api.statusBadge(booking.status);
      document.querySelector("#detail-panel").hidden = false;
      if (booking.status === "CHECKED_IN") document.querySelector("#checkin-info").hidden = false;
    } catch (error) { api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger"); }
  }

  async function checkins() {
    const body = document.querySelector("#checkins-body");
    const message = document.querySelector("#page-message");
    const resultFilter = document.querySelector("#checkin-result-filter");
    const fromFilter = document.querySelector("#checkin-from");
    const toFilter = document.querySelector("#checkin-to");
    const previous = document.querySelector("#checkins-previous");
    const next = document.querySelector("#checkins-next");
    const pageLabel = document.querySelector("#checkins-page");
    let offset = 0;
    const limit = 50;
    async function load() {
      const query = new URLSearchParams({ offset: String(offset), limit: String(limit) });
      if (resultFilter.value) query.set("result", resultFilter.value);
      if (fromFilter.value) query.set("date_from", new Date(fromFilter.value).toISOString());
      if (toFilter.value) query.set("date_to", new Date(toFilter.value).toISOString());
      body.innerHTML = `<tr><td colspan="6"><div class="tv3-empty">Loading audit records…</div></td></tr>`;
      try {
        const rows = await api.request("booking", `/api/v1/admin/check-ins?${query}`);
        body.innerHTML = rows.length ? rows.map((row) => `<tr><td class="tv3-mono">${api.escape(row.id)}</td><td>${row.booking_id == null ? "—" : `#${api.escape(row.booking_id)}`}</td><td>${row.venue_id == null ? "—" : `#${api.escape(row.venue_id)}`}</td><td>${api.statusBadge(row.result)}</td><td>${api.escape(row.reason || "—")}</td><td>${api.escape(api.dateTime(row.checked_at))}</td></tr>`).join("") : `<tr><td colspan="6"><div class="tv3-empty">No check-in audit records match these filters.</div></td></tr>`;
        previous.disabled = offset === 0;
        next.disabled = rows.length < limit;
        pageLabel.textContent = `Rows ${offset + (rows.length ? 1 : 0)}–${offset + rows.length}`;
        document.querySelector("#checkins-panel").hidden = false;
        document.querySelector("#checkins-limit").hidden = true;
      } catch (error) { body.innerHTML = ""; api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger"); }
    }
    resultFilter.addEventListener("change", () => { offset = 0; load(); });
    fromFilter.addEventListener("change", () => { offset = 0; load(); });
    toFilter.addEventListener("change", () => { offset = 0; load(); });
    previous.addEventListener("click", () => { offset = Math.max(0, offset - limit); load(); });
    next.addEventListener("click", () => { offset += limit; load(); });
    await load();
  }

  async function revenue() {
    const form = document.querySelector("#revenue-filter");
    const output = document.querySelector("#revenue-result");
    const message = document.querySelector("#revenue-message");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const venueId = Number(document.querySelector("#revenue-venue-id").value);
      const query = new URLSearchParams({ venue_id: String(venueId) });
      const from = document.querySelector("#revenue-from").value;
      const to = document.querySelector("#revenue-to").value;
      if (from) query.set("date_from", from);
      if (to) query.set("date_to", to);
      output.hidden = true;
      try {
        const result = await api.request("booking", `/api/v1/owner/revenue?${query}`);
        api.text(document.querySelector("#revenue-count"), result.successful_booking_count);
        api.text(document.querySelector("#revenue-amount"), api.money(result.total_revenue));
        output.hidden = false;
        message.hidden = true;
      } catch (error) {
        api.showMessage(message, error.status === 503 ? "BLOCKED: contract xác minh Owner–Venue của TV2 chưa được cấu hình; API đang fail-closed." : api.apiError(error), error.status === 503 ? "warning" : "danger");
      }
    });
  }

  if (page === "admin-bookings") bookings("admin");
  if (page === "owner-bookings") { bookings("owner"); revenue(); }
  if (page === "admin-detail" || page === "owner-detail") detail();
  if (page === "admin-checkins") checkins();
})();
