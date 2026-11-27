(function () {
  "use strict";

  function list(pagination) {
    var options = pagination || {};
    var query = new URLSearchParams({
      offset: String(Number.isInteger(options.offset) && options.offset >= 0 ? options.offset : 0),
      limit: String(Number.isInteger(options.limit) && options.limit > 0 && options.limit <= 100 ? options.limit : 50)
    });
    return window.CourtApi.get("/api/v1/owner/bookings?" + query.toString());
  }

  function detail(bookingId) {
    return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(bookingId));
  }

  window.OwnerBookingsApi = { list: list, detail: detail };
})();
