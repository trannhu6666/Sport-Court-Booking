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
    var params = { offset: (pageNumber - 1) * size, limit: size + 1, q: f.q, status: f.status, date_from: f.date_from, date_to: f.date_to };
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
  function listOwners(offset, collected) {
    var start = Number.isInteger(offset) && offset >= 0 ? offset : 0;
    var rows = collected || [];
    return window.CourtApi.get("/api/v1/admin/owners?" + query({ offset: start, limit: 100 })).then(function (page) {
      if (!Array.isArray(page)) throw new Error("Auth Service returned an unexpected Owner list response.");
      var all = rows.concat(page);
      return page.length === 100 ? listOwners(start + page.length, all) : all;
    });
  }
  window.AdminManagementApi = {
    listUsers: function (filters) {
      var f = filters || {};
      var pageNumber = Math.max(1, Number(f.page) || 1);
      var pageSize = Math.max(1, Math.min(99, Number(f.page_size) || 25));
      var offset = (pageNumber - 1) * pageSize;
      var qs = query({
        offset: offset,
        // Request one extra row so the UI can tell whether another page exists.
        limit: Math.min(100, pageSize + 1),
        q: f.q,
        role: f.role,
        is_active: f.is_active
      });
      return window.CourtApi.get("/api/v1/admin/users?" + qs).then(function (users) {
        if (!Array.isArray(users)) throw new Error("Auth Service returned an unexpected user list response.");
        var hasNext = users.length > pageSize;
        var items = users.slice(0, pageSize);
        return {
          items: items,
          // The API returns a page, not a total count. Keep the count exact only
          // through the current page; pagination uses has_next for the next link.
          total: offset + items.length,
          page: pageNumber,
          page_size: pageSize,
          has_next: hasNext
        };
      });
    },
    getUser: function (id) { return window.CourtApi.get("/api/v1/admin/users/" + encodeURIComponent(id)); },
    listOwners: function () { return listOwners(0, []); },
    setUserActive: function (id, active) { return window.CourtApi.patch("/api/v1/admin/users/" + encodeURIComponent(id) + "/status", { is_active: !!active }); },
    setUserRole: function (id, role) { return window.CourtApi.patch("/api/v1/admin/users/" + encodeURIComponent(id) + "/role", { role: role }); },
    listBookings: listBookings,
    getBooking: function (id) { return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(id)); },
    listPayments: function (pagination) {
      var options = pagination || {};
      var offset = Math.max(0, Number(options.offset) || 0);
      var limit = Math.max(1, Math.min(100, Number(options.limit) || 100));
      return window.CourtApi.get("/api/v1/admin/payments?" + query({ offset: offset, limit: limit, booking_id: options.booking_id, date_from: options.date_from, date_to: options.date_to })).then(function (items) {
        if (!Array.isArray(items) || items.length > limit) throw new Error("Payment Service returned an unexpected list response.");
        return items;
      });
    },
    listCheckins: listCheckins
  };
})();
