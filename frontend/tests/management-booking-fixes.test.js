const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");

const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
const gateway = fs.readFileSync("gateway/nginx.conf", "utf8");
const css = fs.readFileSync("frontend/management/assets/css/management.css", "utf8");

test("Gateway routes Owner overdue bookings to Booking Service instead of static frontend", () => {
  assert.match(gateway, /bookings\|owner\/bookings\|owner\/overdue-bookings\|owner\/check-ins/);
  assert.ok(app.includes('window.OwnerBookingsApi.overdue()'));
  assert.ok(app.includes('if (!Array.isArray(items)) throw new Error("The overdue booking list could not be read.")'));
});

test("Owner and Admin booking views prefer Booking's court snapshot and use one loaded Court catalogue fallback", () => {
  assert.match(app, /function courtDisplayName\(booking\)/);
  assert.match(app, /booking\.court_name\.trim\(\)/);
  assert.match(app, /courtResources\.courts\.data/);
  assert.ok(app.includes("Court details unavailable"));
});

test("Admin booking search is debounced and real-time without an Apply action", () => {
  assert.ok(app.includes('adminBookingSearch.addEventListener("input"'));
  assert.ok(app.includes("window.setTimeout(function () { updateAdminBookingFilters(adminBookingSearch); }, 250)"));
  assert.doesNotMatch(app, /data-admin-booking-filter-form[\s\S]{0,1600}>Apply</);
});

test("Admin Check-in table does not repeat the Booking details action", () => {
  const source = app.slice(app.indexOf('function checkinPage'), app.indexOf('function ownerCheckinErrorMessage'));
  assert.doesNotMatch(source, /data-admin-booking-detail/);
  assert.match(source, /formatInstant\(item\.checked_at\)/);
});

test("Booking detail uses one customer name source instead of duplicate name fields", () => {
  const detail = app.slice(app.indexOf("function bookingDetail"), app.indexOf("function showManagedModal"));
  assert.match(detail, /else if \(apiBooking && booking\.customer_id !== null\)[\s\S]{0,180}booking\.customer_name/);
  assert.doesNotMatch(detail, /customerRows\.push\(\["Customer name"/);
  assert.match(detail, /related\.customer\.full_name/);
});

test("Owner schedule exposes a confirmed soft-deactivation API action for eligible slots", () => {
  assert.match(app, /data-slot-status-next="' \+ next/);
  assert.match(app, /\/api\/v1\/owner\/slots\/" \+ encodeURIComponent\(button\.dataset\.slotId\) \+ "\/status/);
  assert.match(app, /showActionConfirmation\("Deactivate time slot"/);
  assert.match(app, /slot\.status === "INACTIVE"/);
  assert.match(app, /courtResources\.slots\.data/);
});

test("Admin Revenue exposes Refresh and Export in the heading without print or View report actions", () => {
  const page = app.slice(app.indexOf("function adminRevenuePage"), app.indexOf("function loadOwnerRevenueReport"));
  assert.match(page, /data-admin-revenue-refresh/);
  assert.match(page, /data-admin-revenue-export/);
  assert.doesNotMatch(page, /data-admin-revenue-print|>Print report|>View report/);
});

test("Management login password toggle is accessible and cannot submit the form", () => {
  assert.match(app, /data-password-toggle aria-label="Show password" aria-pressed="false"/);
  assert.match(app, /passwordToggle\.addEventListener\("click"/);
  assert.match(app, /type="button" data-password-toggle/);
  assert.match(app, /passwordInput\.type = visible \? "text" : "password"/);
  assert.match(css, /\.management-password-field \{ position: relative/);
  assert.match(css, /\.management-password-field \.btn \{ position: absolute; top: 50%/);
});

test("Management controls retain visible button boundaries including icon-only and mode buttons", () => {
  assert.match(css, /\.btn \{[^}]*border: 1px solid #d5dfd7/);
  assert.match(css, /\.btn-close \{[^}]*border: 1px solid #d5dfd7/);
  assert.match(css, /\.login-mode-switch button \{[^}]*border: 1px solid #d5dfd7/);
  assert.match(css, /\.registry-tab \{[^}]*border: 1px solid #d5dfd7/);
  assert.match(css, /\.calendar-day \{[^}]*border: 1px solid #e5ebe6/);
  assert.match(css, /\.mobile-backdrop\.open \{[^}]*border: 1px solid/);
  const previewCss = fs.readFileSync("frontend/management/assets/css/preview.css", "utf8");
  assert.match(previewCss, /\.ui-preview-switch button \{[^}]*border: 1px solid/);
});

test("Admin venue and court views resolve Owner names without rendering IDs as labels", () => {
  assert.ok(app.includes('window.AdminManagementApi.listOwners()'));
  assert.ok(app.includes('ownerDisplayName(venue.owner_id)'));
  assert.ok(app.includes('ownerDisplayName(ownerVenue.owner_id)'));
  assert.ok(app.includes("Owner information unavailable"));
});

test("Venue details format timestamps through the shared Vietnam timezone utility", () => {
  assert.match(app, /ManagementDateTime\.formatInstant\(value\) \|\| "Unavailable"/);
  assert.doesNotMatch(app, /formatInstant\(value\) \|\| value/);
});
