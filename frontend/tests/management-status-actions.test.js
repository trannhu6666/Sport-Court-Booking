const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");

const app = fs.readFileSync("frontend/management/assets/js/app.js", "utf8");

test("Owner and Admin catalogue status actions use role-scoped existing APIs", () => {
  assert.ok(app.includes('var ownerPath = resource === "venues" ? "/api/v1/owner/venues/" : "/api/v1/owner/courts/";'));
  assert.ok(app.includes('request = window.CourtApi.put(ownerPath + encodeURIComponent(id), { status: nextStatus });'));
  assert.ok(app.includes('request = window.CourtApi.patch(adminPath + encodeURIComponent(id) + "/status", { status: nextStatus });'));
  assert.ok(app.includes('window.CourtApi.put("/api/v1/admin/sports/" + encodeURIComponent(id), { status: nextStatus })'));
  assert.ok(app.includes("showActionConfirmation(title, description, confirmLabel"));
  assert.ok(app.includes("Existing bookings and history will be preserved."));
  assert.ok(app.includes('data-court-status-resource="\' + resource'));
});

test("Catalogue quick actions are rendered for Owners and Admins, never for Customers", () => {
  assert.match(app, /authUser\.role === "ADMIN" \|\| authUser\.role === "OWNER"\)\) actions \+= '<div class="crud-actions">' \+ courtStatusActionButton\("venues"/);
  assert.match(app, /authUser\.role === "ADMIN" \|\| authUser\.role === "OWNER"\)\) actions \+= '<div class="crud-actions">' \+ courtStatusActionButton\("courts"/);
  assert.match(app, /authUser\.role === "ADMIN"\) actions \+= '<div class="crud-actions">' \+ courtStatusActionButton\("sports"/);
});
