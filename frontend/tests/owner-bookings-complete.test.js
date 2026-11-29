const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

test("Owner completion uses the authenticated API client and exact Booking route", async () => {
  let request;
  const window = {
    CourtApi: {
      post(path, body) {
        request = { path, body, argumentsLength: arguments.length };
        return Promise.resolve({ id: 14, status: "COMPLETED", completed_at: "2030-01-01T12:00:00" });
      }
    }
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/owner-bookings-api.js", "utf8"), { window, encodeURIComponent });

  const result = await window.OwnerBookingsApi.complete("14/unsafe");

  assert.equal(result.status, "COMPLETED");
  assert.equal(request.path, "/api/v1/owner/bookings/14%2Funsafe/complete");
  assert.equal(request.body, undefined);
  assert.equal(request.argumentsLength, 1);
});

test("Owner cancellation and QR issuance use the scoped Booking API routes", async () => {
  const requests = [];
  const window = { CourtApi: { post(path, body) { requests.push({ path, body, argumentsLength: arguments.length }); return Promise.resolve({}); } } };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/owner-bookings-api.js", "utf8"), { window, encodeURIComponent });

  await window.OwnerBookingsApi.cancel(14);
  await window.OwnerBookingsApi.issueQr(14);

  assert.deepEqual(requests.map((item) => item.path), [
    "/api/v1/owner/bookings/14/cancel",
    "/api/v1/owner/bookings/14/qr"
  ]);
  assert.ok(requests.every((item) => item.body === undefined && item.argumentsLength === 1));
});

test("Owner revenue uses Payment totals and restricts its transaction pages to successful payments", async () => {
  const requests = [];
  const window = { CourtApi: { get(path) { requests.push(path); return Promise.resolve([]); } } };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/owner-bookings-api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });

  await window.OwnerBookingsApi.revenue({ venue_id: 3, date_from: "2026-11-01", date_to: "2026-11-30" });
  await window.OwnerBookingsApi.paymentList({ venue_id: 3, date_from: "2026-11-01", date_to: "2026-11-30", status: "SUCCESS", offset: 50, limit: 51 });

  assert.equal(requests[0], "/api/v1/payments/owner/revenue?venue_id=3&date_from=2026-11-01&date_to=2026-11-30");
  assert.equal(requests[1], "/api/v1/payments/owner/list?venue_id=3&date_from=2026-11-01&date_to=2026-11-30&status=SUCCESS&offset=50&limit=51");
});
