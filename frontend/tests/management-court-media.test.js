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
