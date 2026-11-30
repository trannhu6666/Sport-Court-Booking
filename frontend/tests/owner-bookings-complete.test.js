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

test("Owner overdue list and issue report use the Booking API endpoints", async () => {
  const requests = [];
  const window = {
    CourtApi: {
      get(path) { requests.push({ method: "GET", path }); return Promise.resolve([]); },
      post(path, body) { requests.push({ method: "POST", path, body }); return Promise.resolve({ status: "RECORDED" }); }
    }
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/owner-bookings-api.js", "utf8"), { window, encodeURIComponent });

  await window.OwnerBookingsApi.overdue();
  await window.OwnerBookingsApi.reportIssue(14, { issue_type: "OTHER", description: "Issue details" });

  assert.deepEqual(requests, [
    { method: "GET", path: "/api/v1/owner/overdue-bookings" },
    { method: "POST", path: "/api/v1/owner/bookings/14/issues", body: { issue_type: "OTHER", description: "Issue details" } }
  ]);
});

test("Owner overdue panel exposes real details, issue reporting and checked-in completion", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /OwnerBookingsApi\.overdue\(\)/);
  assert.match(app, /data-overdue-detail/);
  assert.match(app, /data-overdue-issue/);
  assert.match(app, /data-overdue-complete/);
  assert.match(app, /item\.payment_status/);
  assert.match(app, /item\.check_in_status/);
  assert.match(app, /A reminder appears 15 minutes after the final reserved slot ends/);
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

test("Owner and Admin revenue offer CSV export from verified successful Payment records", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /data-owner-revenue-export/);
  assert.match(app, /data-admin-revenue-export/);
  assert.match(app, /fetchOwnerRevenueExport\(range\)/);
  assert.match(app, /payment\.status === "SUCCESS" && payment\.paid_at && paymentAmountMinor\(payment\.amount\) !== null/);
  assert.match(app, /function csvCell\(value\)/);
  assert.match(app, /text\.replace\(\/"\/g, '\"\"'\)/);
});

test("Owner revenue venue filter is populated from the authenticated Owner venue API", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /CourtApi\.get\("\/api\/v1\/owner\/venues"\)/);
  assert.match(app, />All venues</);
  assert.doesNotMatch(app, /placeholder="Venue ID you manage"/);
});

test("Owner QR check-in uses venue names and never asks for a manually entered venue ID", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /owner-checkin-venue/);
  assert.doesNotMatch(app, /owner-venue-id|Managed venue ID/);
  assert.match(app, /courtScreens = .*"qr-checkin"/);
  assert.match(app, /OwnerCheckinApi\.checkIn\(qrToken, venueId\.value\)/);
});

test("Owner booking page provides a walk-in modal and server-driven filters without Apply", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  const toolbar = app.match(/var apiToolbar = ([^\n]+)/);
  assert.ok(toolbar);
  assert.doesNotMatch(toolbar[1], />Apply</);
  assert.match(app, /data-walkin-open/);
  assert.match(app, /data-walkin-modal/);
  assert.match(app, /calendarPickerMarkup\("owner-booking-from"/);
  assert.match(app, /calendarPickerMarkup\("owner-booking-to"/);
  assert.match(app, /window\.OwnerBookingsApi\.payment\(booking\.id\)/);
  assert.match(app, /<th>Payment<\/th><th>Booking status<\/th>/);
});

test("Owner Court form shows persisted media upload on create and edit and keeps retry state", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /court-media-manager/);
  assert.match(app, /data-court-media-file/);
  assert.match(app, /courtMediaToUpload/);
  assert.match(app, /uploadCourtMedia\(savedRecord\.id, courtMediaToUpload, courtMediaPrimary, authUser\.role\)/);
  assert.match(app, /selected file is retained so you can retry/);
});

test("Owner booking table keeps contact text compact and shows full ID in details", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /booking-contact-cell/);
  assert.match(app, /\["Booking ID", booking\.id\]/);
  assert.doesNotMatch(app, /<small class="d-block text-secondary">#' \+ esc\(booking\.id\)/);
});

test("Owner revenue exports all pages for All venues, shares the Schedule calendar, and has no Print action", () => {
  const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
  assert.match(app, /function fetchOwnerRevenueExport\(range\)/);
  assert.match(app, /revenueSummaryFilters\.venue_id === "all"/);
  assert.match(app, /data-owner-revenue-refresh/);
  assert.doesNotMatch(app, /data-owner-revenue-print/);
  assert.match(app, /calendarPickerMarkup\("owner-revenue-from"/);
  assert.match(app, /calendarPickerMarkup\("owner-revenue-to"/);
});
