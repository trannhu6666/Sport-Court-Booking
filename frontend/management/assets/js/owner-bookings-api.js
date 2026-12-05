(function () {
  "use strict";

  function list(pagination) {
    var options = pagination || {};
    var query = new URLSearchParams({
      offset: String(Number.isInteger(options.offset) && options.offset >= 0 ? options.offset : 0),
      limit: String(Number.isInteger(options.limit) && options.limit > 0 && options.limit <= 100 ? options.limit : 50)
    });
    ["q", "status", "date_from", "date_to"].forEach(function (key) {
      if (options[key]) query.set(key, String(options[key]));
    });
    return window.CourtApi.get("/api/v1/owner/bookings?" + query.toString());
  }

  function overdue() {
    return window.CourtApi.get("/api/v1/owner/overdue-bookings");
  }

  function detail(bookingId) {
    return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(bookingId));
  }

  function complete(bookingId) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/complete");
  }

  function reportIssue(bookingId, payload) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/issues", payload);
  }

  function cancel(bookingId) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/cancel");
  }

  function issueQr(bookingId) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/qr");
  }

  function createWalkIn(payload, idempotencyKey) {
    return window.CourtApi.post("/api/v1/owner/bookings/walk-in", payload, true, { "Idempotency-Key": idempotencyKey });
  }

  function recordWalkInPayment(bookingId, method, idempotencyKey) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/offline-payment",
      { method: method }, true, { "Idempotency-Key": idempotencyKey });
  }

  function payment(bookingId) {
    return window.CourtApi.get("/api/v1/payments/owner/by-booking/" + encodeURIComponent(bookingId));
  }

  function paymentList(filters) {
    var options = filters || {};
    var query = new URLSearchParams();
    ["venue_id", "date_from", "date_to", "status", "offset", "limit"].forEach(function (key) {
      if (options[key] !== undefined && options[key] !== null && options[key] !== "") query.set(key, String(options[key]));
    });
    return window.CourtApi.get("/api/v1/payments/owner/list?" + query.toString());
  }

  function revenue(filters) {
    var options = filters || {};
    var query = new URLSearchParams();
    ["venue_id", "date_from", "date_to"].forEach(function (key) {
      if (options[key] !== undefined && options[key] !== null && options[key] !== "") query.set(key, String(options[key]));
    });
    return window.CourtApi.get("/api/v1/payments/owner/revenue?" + query.toString());
  }

  window.OwnerBookingsApi = { list: list, overdue: overdue, detail: detail, complete: complete, reportIssue: reportIssue, cancel: cancel, issueQr: issueQr, payment: payment, paymentList: paymentList, revenue: revenue, createWalkIn: createWalkIn, recordWalkInPayment: recordWalkInPayment };
})();
