const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.resolve(__dirname, "../..");

test("Check-in confirmation resolves Court and Venue names from the Court API", async () => {
  const elements = new Map();
  ["#page-message", "#verified-state", "#success-code", "#success-court", "#success-venue-row", "#success-venue", "#success-time"].forEach((key) => elements.set(key, { hidden: true, textContent: "" }));
  const calls = [];
  const booking = {
    id: 41, booking_code: "BK-TEST-41", status: "CHECKED_IN", venue_id: 7, court_id: 12,
    slots: [{ slot_date: "2031-05-06", start_time: "2031-05-06T09:00:00+07:00", end_time: "2031-05-06T10:00:00+07:00" }]
  };
  const window = {
    TV3: {
      request: async (_service, route) => {
        calls.push(route);
        if (route === "/api/v1/bookings/41") return booking;
        if (route === "/api/v1/venues/7/courts") return { name: "Riverside Courts", courts: [{ id: 12, name: "Badminton Court 02" }] };
        throw new Error("Unexpected request: " + route);
      },
      text(element, value) { if (element) element.textContent = String(value ?? ""); },
      showMessage(_element, text) { calls.push("message:" + text); },
      apiError(error) { return error.message; },
      timestamp(value) { return Date.parse(value); },
      escape(value) { return String(value); }
    }
  };
  const document = { body: { dataset: { page: "customer-checkin-success" } }, querySelector: (selector) => elements.get(selector) || null };
  vm.runInNewContext(fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8"), {
    window, document, location: { search: "?id=41" }, URLSearchParams, Intl, Date, Promise, Map
  });
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.deepEqual(calls.filter((entry) => entry.startsWith("/api/")), ["/api/v1/bookings/41", "/api/v1/venues/7/courts"]);
  assert.equal(elements.get("#success-court").textContent, "Badminton Court 02");
  assert.equal(elements.get("#success-venue").textContent, "Riverside Courts");
  assert.equal(elements.get("#success-venue-row").hidden, false);
  assert.equal(elements.get("#verified-state").hidden, false);
});

test("Check-in confirmation displays Booking-provided court names without a duplicate Court lookup", async () => {
  const elements = new Map();
  ["#page-message", "#verified-state", "#success-code", "#success-court", "#success-venue-row", "#success-venue", "#success-time"].forEach((key) => elements.set(key, { hidden: true, textContent: "" }));
  const calls = [];
  const window = { TV3: {
    request: async (_service, route) => { calls.push(route); return { id: 42, booking_code: "BK-TEST-42", status: "CHECKED_IN", court_id: 13, court_name: "Tennis Court 01", slots: [] }; },
    text(element, value) { if (element) element.textContent = String(value ?? ""); }, showMessage() {}, apiError(error) { return error.message; }, timestamp(value) { return Date.parse(value); }, escape(value) { return String(value); }
  } };
  const document = { body: { dataset: { page: "customer-checkin-success" } }, querySelector: (selector) => elements.get(selector) || null };
  vm.runInNewContext(fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8"), {
    window, document, location: { search: "?id=42" }, URLSearchParams, Intl, Date, Promise, Map
  });
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.deepEqual(calls, ["/api/v1/bookings/42"]);
  assert.equal(elements.get("#success-court").textContent, "Tennis Court 01");
  assert.equal(elements.get("#success-venue-row").hidden, true);
});

test("Check-in confirmation remains successful when Court lookup has no matching name", async () => {
  const elements = new Map();
  ["#page-message", "#verified-state", "#success-code", "#success-court", "#success-venue-row", "#success-venue", "#success-time"].forEach((key) => elements.set(key, { hidden: true, textContent: "" }));
  const messages = [];
  const window = { TV3: {
    request: async (_service, route) => route === "/api/v1/bookings/43"
      ? { id: 43, booking_code: "BK-TEST-43", status: "CHECKED_IN", venue_id: 8, court_id: 14, slots: [] }
      : { name: "City Courts", courts: [] },
    text(element, value) { if (element) element.textContent = String(value ?? ""); },
    showMessage(_element, text, type) { messages.push({ text, type }); },
    apiError(error) { return error.message; }, timestamp(value) { return Date.parse(value); }, escape(value) { return String(value); }
  } };
  const document = { body: { dataset: { page: "customer-checkin-success" } }, querySelector: (selector) => elements.get(selector) || null };
  vm.runInNewContext(fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8"), {
    window, document, location: { search: "?id=43" }, URLSearchParams, Intl, Date, Promise, Map
  });
  await new Promise((resolve) => setTimeout(resolve, 0));

  assert.equal(elements.get("#verified-state").hidden, false);
  assert.equal(elements.get("#success-court").textContent, "Court information unavailable");
  assert.equal(elements.get("#success-venue").textContent, "City Courts");
  assert.equal(messages.at(-1).type, "success");
});
