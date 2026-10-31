(function () {
  "use strict";

  function checkIn(qrToken, venueId) {
    var token = String(qrToken || "").trim();
    if (!token) return Promise.reject(new Error("Enter a QR token to continue."));
    var id = Number(venueId);
    if (!Number.isInteger(id) || id <= 0) return Promise.reject(new Error("Enter the venue ID you manage before checking in."));
    return window.CourtApi.post("/api/v1/owner/check-ins", { qr_token: token, venue_id: id });
  }

  window.OwnerCheckinApi = { checkIn: checkIn };
})();
