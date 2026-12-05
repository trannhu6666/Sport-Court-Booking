const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

test("Court media upload uses the authenticated Gateway and lets the browser set multipart headers", async () => {
  let captured;
  class FormDataMock {
    constructor() { this.values = []; }
    append(key, value) { this.values.push([key, value]); }
  }
  const window = {
    ManagementConfig: { gatewayBasePath: "" },
    FormData: FormDataMock,
    AUTH: { getAccessToken: () => "owner-token", setSession() {}, clearSession() {}, hasAccessToken: () => true },
    fetch: async (url, options) => {
      captured = { url, options };
      return { status: 201, ok: true, statusText: "Created", json: async () => ({ id: 5, media_type: "IMAGE" }) };
    }
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });

  const file = { name: "court.png" };
  const result = await window.CourtApi.uploadCourtMedia(12, file, true);

  assert.equal(result.id, 5);
  assert.equal(captured.url, "/api/v1/owner/courts/12/media");
  assert.equal(captured.options.method, "POST");
  assert.equal(captured.options.headers.Authorization, "Bearer owner-token");
  assert.equal(captured.options.headers["Content-Type"], undefined);
  assert.deepEqual(captured.options.body.values, [["file", file], ["is_primary", "true"]]);
});

test("Venue image upload uses the Owner Gateway route and requires a confirmed HTTPS URL", async () => {
  let captured;
  class FormDataMock { constructor() { this.values = []; } append(key, value) { this.values.push([key, value]); } }
  const window = {
    ManagementConfig: { gatewayBasePath: "" }, FormData: FormDataMock,
    AUTH: { getAccessToken: () => "owner-token", setSession() {}, clearSession() {}, hasAccessToken: () => true },
    fetch: async (url, options) => {
      captured = { url, options };
      return { status: 200, ok: true, statusText: "OK", json: async () => ({ id: 12, image_url: "https://res.cloudinary.com/demo/image/upload/venue.png" }) };
    }
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });
  const file = { name: "venue.png" };

  const result = await window.CourtApi.uploadVenueImage(12, file);

  assert.equal(result.image_url, "https://res.cloudinary.com/demo/image/upload/venue.png");
  assert.equal(captured.url, "/api/v1/owner/venues/12/image");
  assert.equal(captured.options.headers.Authorization, "Bearer owner-token");
  assert.equal(captured.options.headers["Content-Type"], undefined);
  assert.deepEqual(captured.options.body.values, [["file", file]]);
});

test("Venue image upload rejects an unconfirmed or non-secure response", async () => {
  const window = {
    ManagementConfig: { gatewayBasePath: "" }, FormData: class { append() {} },
    AUTH: { getAccessToken: () => "owner-token", setSession() {}, clearSession() {}, hasAccessToken: () => true },
    fetch: async () => ({ status: 200, ok: true, statusText: "OK", json: async () => ({ id: 12, image_url: "http://example.test/image.png" }) })
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });

  await assert.rejects(window.CourtApi.uploadVenueImage(12, { name: "venue.png" }), /did not confirm the saved Venue image/);
});

test("Admin media uploads use the Admin Gateway routes", async () => {
  const captured = [];
  class FormDataMock { append() {} }
  const window = {
    ManagementConfig: { gatewayBasePath: "" }, FormData: FormDataMock,
    AUTH: { getAccessToken: () => "admin-token", setSession() {}, clearSession() {}, hasAccessToken: () => true },
    fetch: async (url, options) => {
      captured.push({ url, options });
      return {
        status: url.includes("/venues/") ? 200 : 201,
        ok: true,
        statusText: "OK",
        json: async () => url.includes("/venues/")
          ? { id: 7, image_url: "https://res.cloudinary.com/demo/image/upload/venue.png" }
          : { id: 9, media_url: "https://res.cloudinary.com/demo/image/upload/court.png" }
      };
    }
  };
  vm.runInNewContext(fs.readFileSync("frontend/management/assets/js/api.js", "utf8"), { window, URLSearchParams, encodeURIComponent });

  await window.CourtApi.uploadVenueImage(7, { name: "venue.png" }, "ADMIN");
  await window.CourtApi.uploadCourtMedia(9, { name: "court.png" }, false, "ADMIN");

  assert.equal(captured[0].url, "/api/v1/admin/venues/7/image");
  assert.equal(captured[1].url, "/api/v1/admin/courts/9/media");
  assert.equal(captured[0].options.headers.Authorization, "Bearer admin-token");
  assert.equal(captured[1].options.headers.Authorization, "Bearer admin-token");
});
