const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

function loadDateTime() {
  const window = {};
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/datetime-utils.js", "utf8"), { window, Intl, Date });
  return window.ManagementDateTime;
}

test("Management timestamps display UTC and explicit offsets as Vietnam time", () => {
  const dateTime = loadDateTime();
  assert.equal(dateTime.formatInstant("2026-11-30T00:00:00Z"), "30/11/2026, 07:00");
  assert.equal(dateTime.formatInstant("2026-11-30T01:30:00+02:00"), "30/11/2026, 06:30");
  assert.equal(dateTime.formatInstant("2026-11-29T17:00:00-07:00"), "30/11/2026, 07:00");
  assert.equal(dateTime.formatInstant("2026-11-30 00:00:00"), "30/11/2026, 07:00");
});

test("Court schedule wall times are not shifted twice while offset datetimes convert correctly", () => {
  const dateTime = loadDateTime();
  assert.equal(dateTime.formatBusinessDate("2026-11-30"), "30/11/2026");
  assert.equal(dateTime.formatBusinessDate("2026-11-30T00:30:00"), "30/11/2026");
  assert.equal(dateTime.formatBusinessDate("2026-11-29T17:30:00Z"), "30/11/2026");
  assert.equal(dateTime.formatBusinessDate("2026-11-29T19:00:00-05:00"), "30/11/2026");
  assert.equal(dateTime.formatBusinessTime("2026-11-30T08:30:00"), "08:30");
  assert.equal(dateTime.formatBusinessTime("08:30:00"), "08:30");
  assert.equal(dateTime.formatBusinessTime("2026-11-30T01:30:00Z"), "08:30");
  assert.equal(dateTime.formatBusinessTime("2026-11-30T03:30:00-05:00"), "15:30");
});

test("Management loads the shared date utility before application rendering", () => {
  const html = fs.readFileSync("frontend/management/index.html", "utf8");
  assert.ok(html.indexOf("assets/js/datetime-utils.js") < html.indexOf("assets/js/app.js"));
});
