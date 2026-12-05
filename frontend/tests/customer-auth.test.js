const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.resolve(__dirname, "../..");
const authSource = fs.readFileSync(path.join(root, "frontend/assets/js/tv1-auth.js"), "utf8");
const apiSource = fs.readFileSync(path.join(root, "frontend/assets/js/tv3-api.js"), "utf8");

function createStorage(values = {}) {
  const store = new Map(Object.entries(values));
  return {
    getItem(key) { return store.has(key) ? store.get(key) : null; },
    setItem(key, value) { store.set(key, String(value)); },
    removeItem(key) { store.delete(key); },
    has(key) { return store.has(key); },
  };
}

function loadAuth({ storage = createStorage(), search = "", assigned = [] } = {}) {
  const window = {
    TV1_CONFIG: {},
    localStorage: storage,
    location: { origin: "https://courtbook.test", search, assign: (url) => assigned.push(url) },
    fetch: async () => { throw new Error("Unexpected Auth API request"); },
  };
  vm.runInNewContext(authSource, {
    window,
    document: { querySelector: () => null },
    URL,
    URLSearchParams,
    Date,
  });
  return { window, storage, assigned };
}

async function submitLoginWithNext(next) {
  const assigned = [];
  const elements = new Map();
  function element(value = "") {
    return {
      value,
      handlers: {},
      addEventListener(name, handler) { this.handlers[name] = handler; },
      querySelectorAll: () => [],
      reportValidity: () => true,
    };
  }
  for (const selector of ["#auth-bridge-state", "#auth-message", "#auth-forms", "#profile-form", "#auth-panel", "#login-form", "#register-form", "#signout-button", "#google-signin"]) {
    elements.set(selector, element());
  }
  elements.get("#login-email");
  const loginEmail = element("customer@example.test");
  const loginPassword = element("password");
  const window = {
    TV1_CONFIG: {},
    localStorage: createStorage(),
    location: { origin: "https://courtbook.test", search: `?next=${encodeURIComponent(next)}`, assign: (url) => assigned.push(url) },
    fetch: async (url) => ({
      ok: true,
      json: async () => url.endsWith("/api/v1/auth/config")
        ? { google_client_id: "" }
        : { access_token: "issued-token", expires_in: 3600, user: { role: "CUSTOMER" } },
    }),
  };
  const document = {
    querySelector: (selector) => selector === "#login-email" ? loginEmail : selector === "#login-password" ? loginPassword : elements.get(selector) || null,
    querySelectorAll: () => [],
    getElementById: () => element(),
    head: { appendChild() {} },
  };
  vm.runInNewContext(authSource, { window, document, URL, URLSearchParams, Date });
  elements.get("#login-form").handlers.submit({ preventDefault() {}, currentTarget: elements.get("#login-form") });
  await new Promise((resolve) => setTimeout(resolve, 10));
  return { assigned, storage: window.localStorage };
}

function loadApi({ auth, fetchImpl, pathname = "/customer/booking-detail.html", search = "?id=123&access_token=must-not-pass" } = {}) {
  const message = {
    attrs: {},
    children: [],
    setAttribute(key, value) { this.attrs[key] = value; },
    replaceChildren(...children) { this.children = children; },
  };
  const window = {
    AUTH: auth,
    location: { href: `https://courtbook.test${pathname}${search}`, pathname, search },
  };
  const document = {
    createElement: () => ({ className: "", textContent: "", href: "" }),
    createTextNode: (text) => ({ text }),
  };
  vm.runInNewContext(apiSource, {
    window,
    document,
    fetch: fetchImpl,
    Headers,
    URL,
    URLSearchParams,
    Uint8Array,
    Intl,
    Date,
  });
  return { api: window.TV3, message };
}

test("Auth adapter exposes AUTH and reads the agreed token storage key", () => {
  const storage = createStorage({
    access_token: "valid-token",
    access_token_expires_at: String(Date.now() + 60_000),
    user_role: "CUSTOMER",
    user_info: JSON.stringify({ role: "CUSTOMER" }),
  });
  const { window } = loadAuth({ storage });

  assert.equal(window.AUTH.getAccessToken(), "valid-token");
  assert.equal(window.TV1_AUTH, window.AUTH); // Compatibility for existing TV1 account/welcome scripts.
  assert.equal(storage.getItem("user_role"), "CUSTOMER");
  assert.equal(JSON.parse(storage.getItem("user_info")).role, "CUSTOMER");
});

test("expired Auth token is cleared by the existing adapter", () => {
  const storage = createStorage({
    access_token: "expired-token",
    access_token_expires_at: String(Date.now() - 1),
    user_role: "CUSTOMER",
    user_info: "{}",
  });
  const { window } = loadAuth({ storage });

  assert.throws(() => window.AUTH.getAccessToken(), /Sign in to continue/);
  for (const key of ["access_token", "access_token_expires_at", "user_role", "user_info"]) assert.equal(storage.has(key), false);
});

test("valid adapter token is sent as a Bearer header to the relative Gateway path", async () => {
  let captured;
  const { api } = loadApi({
    auth: { getAccessToken: () => "valid-token" },
    fetchImpl: async (url, options) => {
      captured = { url, options };
      return { ok: true, headers: { get: () => "application/json" }, json: async () => [] };
    },
  });

  await api.request("booking", "/api/v1/bookings/me");
  assert.equal(captured.url, "/api/v1/bookings/me");
  assert.equal(captured.options.headers.get("Authorization"), "Bearer valid-token");
});

test("missing AUTH blocks protected requests before fetch", async () => {
  let fetchCalls = 0;
  const { api } = loadApi({ fetchImpl: async () => { fetchCalls += 1; } });

  await assert.rejects(api.request("booking", "/api/v1/bookings/me"), /authentication adapter is unavailable/i);
  assert.equal(fetchCalls, 0);
});

test("TV3 consumers use AUTH rather than the legacy interface", () => {
  for (const file of ["tv3-api.js", "tv3-navigation.js", "tv3-account.js"]) {
    const source = fs.readFileSync(path.join(root, "frontend/assets/js", file), "utf8");
    assert.match(source, /window\.AUTH/);
    assert.doesNotMatch(source, /TV1_AUTH/);
  }
});

test("401 clears session and offers a safe sign-in route; 403 remains permission denied", async () => {
  let clears = 0;
  const auth = { getAccessToken: () => "token", clearSession: () => { clears += 1; } };
  const { api, message } = loadApi({
    auth,
    fetchImpl: async () => ({ ok: false, status: 401, headers: { get: () => "application/json" }, json: async () => ({ detail: "Unauthorized" }) }),
  });

  await assert.rejects(api.request("booking", "/api/v1/bookings/me"), (error) => error.status === 401);
  assert.equal(clears, 1);
  api.showMessage(message, api.apiError({ status: 401 }), "danger");
  const signIn = message.children[1];
  assert.equal(signIn.textContent, "Sign in");
  const signInUrl = new URL(signIn.href);
  assert.equal(signInUrl.pathname, "/customer/sign-in.html");
  assert.equal(signInUrl.searchParams.get("next"), "/customer/booking-detail.html?id=123");
  assert.equal(signInUrl.href.includes("must-not-pass"), false);

  const denied = api.apiError({ status: 403 });
  assert.equal(denied, "You don't have permission to do that.");
  assert.equal(clears, 1);
});

test("protected Customer booking pages load Auth before Navigation, API and Customer scripts", () => {
  for (const page of ["my-bookings.html", "booking-detail.html", "booking-payment.html", "booking-qr.html", "checkin-success.html"]) {
    const html = fs.readFileSync(path.join(root, "frontend/customer", page), "utf8");
    const scripts = [...html.matchAll(/<script src="\.\.\/assets\/js\/([^\"]+)"/g)].map((match) => match[1]);
    const navigation = scripts.indexOf("tv3-navigation.js");
    const auth = scripts.indexOf("tv1-auth.js");
    const api = scripts.indexOf("tv3-api.js");
    const customer = scripts.indexOf("tv3-customer.js");
    assert.ok(auth >= 0 && auth < navigation && navigation < api && api < customer, `${page}: ${scripts.join(" -> ")}`);
  }
});

test("Checkout processes MOCK payment in one customer confirmation action", () => {
  const checkout = fs.readFileSync(path.join(root, "frontend/customer/booking-payment.html"), "utf8");
  const customer = fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8");
  assert.doesNotMatch(checkout, /mock-result|Mock test outcome/);
  assert.doesNotMatch(customer, /mock-result/);
  assert.doesNotMatch(checkout, /simulate-payment|Complete your payment within/);
  assert.match(checkout, /id="hold-countdown"/);
  assert.match(customer, /body: JSON\.stringify\(\{ result: "SUCCESS" \}\)/);
  assert.match(customer, /payButton\.addEventListener\("click"[\s\S]*?\/simulate/);
  assert.match(customer, /operationKey\("mock-payment", paymentId/);
});

test("Checkout sends the page-exit release request for an active HOLD", () => {
  const customer = fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8");
  const bookingApi = fs.readFileSync(path.join(root, "services/booking-service/app/api.py"), "utf8");
  assert.match(bookingApi, /booking\.status = "EXPIRED"[\s\S]{0,80}db\.commit\(\)/);
  assert.match(customer, /function leaveCheckout\(\)[\s\S]*?\/checkout\/leave/);
  assert.match(customer, /keepalive: true/);
});

test("Customer booking history renders each slot on its own localized date line", () => {
  const customer = fs.readFileSync(path.join(root, "frontend/assets/js/tv3-customer.js"), "utf8");
  assert.match(customer, /dateParts\[2\].*dateParts\[1\].*dateParts\[0\]/);
  assert.match(customer, /const when = slots[\s\S]*?\.map\(\(slot\) => `<div>/);
  assert.doesNotMatch(customer, /slots\.map\(slotDateTime\).*join\("<br>"\)/);
});

test("Auth redirect allowlist does not include arbitrary or external destinations", () => {
  for (const route of ["/customer/my-bookings.html", "/customer/booking-detail.html", "/customer/booking-payment.html", "/customer/booking-qr.html", "/customer/checkin-success.html"]) {
    assert.ok(authSource.includes(`"${route}"`));
  }
  assert.match(authSource, /target\.origin === root\.location\.origin/);
  assert.match(authSource, /allowedParams\.forEach/);
});

test("login returns to an approved Customer route without carrying arbitrary query data", async () => {
  const { assigned, storage } = await submitLoginWithNext("/customer/booking-detail.html?id=44&access_token=leak");
  assert.deepEqual(assigned, ["/customer/booking-detail.html?id=44"]);
  assert.equal(storage.getItem("access_token"), "issued-token");
  assert.equal(storage.getItem("user_role"), "CUSTOMER");
  assert.deepEqual(JSON.parse(storage.getItem("user_info")), { role: "CUSTOMER" });
});

test("login rejects an external next URL and falls back to Customer home", async () => {
  const { assigned } = await submitLoginWithNext("https://attacker.test/customer/booking-detail.html");
  assert.deepEqual(assigned, ["../customer.html"]);
});
