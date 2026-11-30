const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");

const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");
const gateway = fs.readFileSync("gateway/nginx.conf", "utf8");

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

test("Management login password toggle is accessible and cannot submit the form", () => {
  assert.match(app, /data-password-toggle aria-label="Show password" aria-pressed="false"/);
  assert.match(app, /passwordToggle\.addEventListener\("click"/);
  assert.match(app, /type="button" data-password-toggle/);
  assert.match(app, /passwordInput\.type = visible \? "text" : "password"/);
});

test("Admin venue and court views resolve Owner names without rendering IDs as labels", () => {
  assert.ok(app.includes('window.AdminManagementApi.listOwners()'));
  assert.ok(app.includes('ownerDisplayName(venue.owner_id)'));
  assert.ok(app.includes('ownerDisplayName(ownerVenue.owner_id)'));
  assert.ok(app.includes("Owner information unavailable"));
});
