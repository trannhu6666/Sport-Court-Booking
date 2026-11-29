const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

function loadAdminApi(get) {
  const window = { CourtApi: { get } };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/admin-api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });
  return window.AdminManagementApi;
}

test("Admin Payment report reads paged real Payment records through the shared API client", async () => {
  let requested;
  const api = loadAdminApi(async (path) => {
    requested = path;
    return [{ id: 19, payment_code: "PAY-19", booking_id: 27, amount: "100.00", status: "SUCCESS", method: "VNPAY", paid_at: "2026-11-29T02:00:00" }];
  });

  const rows = await api.listPayments({ offset: 200, limit: 500 });

  assert.equal(requested, "/api/v1/admin/payments?offset=200&limit=100");
  assert.equal(rows[0].id, 19);
});

test("Admin Payment report rejects a malformed list response", async () => {
  const api = loadAdminApi(async () => ({ items: [] }));
  await assert.rejects(api.listPayments({ offset: 0, limit: 100 }), /unexpected list response/);
});

test("Admin booking filters use the verified Booking endpoint query fields", async () => {
  let requested;
  const api = loadAdminApi(async (path) => {
    requested = path;
    return [];
  });

  const page = await api.listBookings({ page: 2, page_size: 25, q: "BK-9", status: "CONFIRMED", date_from: "2030-01-01", date_to: "2030-01-02" });

  assert.equal(requested, "/api/v1/admin/bookings?offset=25&limit=26&q=BK-9&status=CONFIRMED&date_from=2030-01-01&date_to=2030-01-02");
  assert.equal(page.has_next, false);
});
