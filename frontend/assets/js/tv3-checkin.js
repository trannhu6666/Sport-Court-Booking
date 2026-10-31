(function () {
  "use strict";
  const api = window.TV3;
  if (document.body.dataset.page !== "owner-checkin") return;
  const start = document.querySelector("#camera-start");
  const stop = document.querySelector("#camera-stop");
  const manual = document.querySelector("#manual-checkin");
  const venue = document.querySelector("#venue-id");
  const message = document.querySelector("#page-message");
  const result = document.querySelector("#checkin-result");
  let scanner = null;
  let scannerStarting = false;
  let stopRequested = false;
  let busy = false;

  function clearScanner(instance) {
    try { Promise.resolve(instance.clear()).catch(() => {}); }
    catch (_) { /* The scanner may already be cleared or still initializing. */ }
  }

  function displaySuccess(data) {
    result.hidden = false;
    result.innerHTML = `<div class="d-flex gap-3 align-items-start"><div class="tv3-empty-icon m-0"><i class="bi bi-check-lg"></i></div><div><div class="fw-bold">Check-in xác nhận</div><div class="small text-secondary mt-1">Booking #${api.escape(data.booking_id)} · ${api.escape(data.status)}</div><div class="small text-secondary">${api.escape(api.dateTime(data.checked_in_at))}</div></div></div>`;
  }

  function stopCamera() {
    if (!scanner) return;
    if (scannerStarting) {
      stopRequested = true;
      return;
    }
    const instance = scanner;
    scanner = null;
    Promise.resolve().then(() => instance.stop()).catch(() => {}).finally(() => clearScanner(instance));
    start.disabled = false;
    stop.disabled = true;
  }

  async function submitToken(token) {
    if (busy || !token || !venue.value) {
      if (!venue.value) api.showMessage(message, "Nhập Venue ID do hệ thống cung cấp trước khi quét.", "warning");
      return;
    }
    busy = true;
    stopCamera();
    api.withBusy(manual, true, "Đang xác minh…");
    try {
      const data = await api.request("booking", "/api/v1/owner/check-ins", { method: "POST", body: JSON.stringify({ venue_id: Number(venue.value), qr_token: token }) });
      displaySuccess(data);
      api.showMessage(message, "Booking Service xác nhận CHECKED_IN.", "success");
    } catch (error) {
      api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
    } finally {
      document.querySelector("#qr-token").value = "";
      busy = false;
      api.withBusy(manual, false);
    }
  }

  document.querySelector("#manual-form").addEventListener("submit", (event) => {
    event.preventDefault();
    submitToken(document.querySelector("#qr-token").value.trim());
  });

  start.addEventListener("click", async () => {
    if (!venue.value) return api.showMessage(message, "Nhập Venue ID trước khi bật camera.", "warning");
    if (!window.Html5Qrcode) return api.showMessage(message, "Không tải được QR scanner. Bạn vẫn có thể nhập token để xác minh qua cùng API.", "warning");
    start.disabled = true;
    stopRequested = false;
    try {
      scanner = new Html5Qrcode("qr-reader");
      const instance = scanner;
      scannerStarting = true;
      await instance.start({ facingMode: "environment" }, { fps: 8, qrbox: { width: 230, height: 230 } }, (decodedText) => {
        if (busy) return;
        document.querySelector("#qr-token").value = decodedText;
        submitToken(decodedText);
      }, () => {});
      scannerStarting = false;
      if (stopRequested || scanner !== instance) {
        scanner = instance;
        stopCamera();
        return;
      }
      stop.disabled = false;
      api.hideMessage(message);
    } catch (error) {
      const failedScanner = scanner;
      scanner = null;
      scannerStarting = false;
      stopRequested = false;
      if (failedScanner) {
        Promise.resolve().then(() => failedScanner.stop()).catch(() => {}).finally(() => clearScanner(failedScanner));
      }
      start.disabled = false;
      api.showMessage(message, `Không thể mở camera: ${error.message || "hãy kiểm tra quyền truy cập và HTTPS/localhost."}`, "warning");
    }
  });
  stop.addEventListener("click", stopCamera);
  document.addEventListener("visibilitychange", () => { if (document.hidden) stopCamera(); });
  window.addEventListener("pagehide", stopCamera);
})();
