(function () {
  "use strict";

  function query(values) {
    var params = new URLSearchParams();
    Object.keys(values || {}).forEach(function (key) {
      var value = values[key];
      if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
    });
    return params.toString();
  }
  function listBookings(filters) {
    var f = filters || {};
    var size = Math.max(1, Math.min(99, Number(f.page_size) || 25));
    var pageNumber = Math.max(1, Number(f.page) || 1);
    var params = { offset: (pageNumber - 1) * size, limit: size + 1 };
    return window.CourtApi.get("/api/v1/admin/bookings?" + query(params)).then(function (items) {
      if (!Array.isArray(items)) throw new Error("Booking Service returned an unexpected list response.");
      return {
        items: items.slice(0, size),
        page: pageNumber,
        page_size: size,
        has_next: items.length > size
      };
    });
  }
  function listCheckins(filters) {
    var f = filters || {};
    var size = Math.max(1, Math.min(99, Number(f.page_size) || 25));
    var qs = query({ offset: Math.max(0, ((Number(f.page) || 1) - 1) * size), limit: size + 1, result: f.result || "", date_from: f.date_from ? f.date_from + "T00:00:00" : "", date_to: f.date_to ? f.date_to + "T23:59:59" : "" });
    return window.CourtApi.get("/api/v1/admin/check-ins?" + qs).then(function (items) {
      if (!Array.isArray(items)) throw new Error("Booking Service returned an unexpected audit response.");
      var hasNext = items.length > size;
      var current = items.slice(0, size);
      return { items: current, page: Number(f.page) || 1, page_size: size, has_next: hasNext };
    });
  }
  window.AdminManagementApi = {
    listUsers: function (filters) {
      var f = filters || {}, qs = query(f);
      return window.CourtApi.get("/api/v1/admin/users" + (qs ? "?" + qs : ""));
    },
    getUser: function (id) { return window.CourtApi.get("/api/v1/admin/users/" + encodeURIComponent(id)); },
    setUserActive: function (id, active) { return window.CourtApi.patch("/api/v1/admin/users/" + encodeURIComponent(id) + "/status", { is_active: !!active }); },
    listBookings: listBookings,
    getBooking: function (id) { return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(id)); },
    listCheckins: listCheckins
  };
})();
