(function () {
  "use strict";

  function list(filters) {
    var query = new URLSearchParams({ offset: "0", limit: "100" });
    return window.CourtApi.get("/api/v1/owner/bookings?" + query.toString());
  }

  function detail(bookingId) {
    return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(bookingId));
  }

  function complete(bookingId) {
    return window.CourtApi.post("/api/v1/owner/bookings/" + encodeURIComponent(bookingId) + "/complete", undefined);
  }

  window.OwnerBookingsApi = { list: list, detail: detail, complete: complete };
})();
