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
  function page(items, filters, predicate) {
    var filtered = predicate ? items.filter(predicate) : items;
    var number = Math.max(1, Number(filters && filters.page) || 1);
    var size = Math.max(1, Math.min(100, Number(filters && filters.page_size) || 25));
    return { items: filtered.slice((number - 1) * size, number * size), total: filtered.length, page: number, page_size: size };
  }
  function listBookings(filters) {
    var params = { offset: 0, limit: 100 };
    return window.CourtApi.get("/api/v1/admin/bookings?" + query(params)).then(function (items) {
      if (!Array.isArray(items)) throw new Error("Booking Service returned an unexpected list response.");
      var f = filters || {};
      return page(items, f, function (item) {
        var id = String(item.id || "");
        var customer = String(item.customer_id || "");
        var created = String(item.start_time || "").slice(0, 10);
        return (!f.booking_id || id.indexOf(String(f.booking_id)) >= 0) &&
          (!f.user_id || customer.indexOf(String(f.user_id)) >= 0) &&
          (!f.status || item.status === f.status) &&
          (!f.date_from || created >= f.date_from) && (!f.date_to || created <= f.date_to);
      });
    });
  }
  function listCheckins(filters) {
    var f = filters || {};
    var size = Math.min(99, Number(f.page_size) || 25);
    var qs = query({ offset: Math.max(0, ((Number(f.page) || 1) - 1) * size), limit: size + 1, result: f.result || "", date_from: f.date_from ? f.date_from + "T00:00:00" : "", date_to: f.date_to ? f.date_to + "T23:59:59" : "" });
    return window.CourtApi.get("/api/v1/admin/check-ins?" + qs).then(function (items) {
      if (!Array.isArray(items)) throw new Error("Booking Service returned an unexpected audit response.");
      var hasNext = items.length > size;
      var current = items.slice(0, size);
      var filtered = f.booking_id ? current.filter(function (item) { return String(item.booking_id || "").indexOf(String(f.booking_id)) >= 0; }) : current;
      return { items: filtered, total: 0, page: Number(f.page) || 1, page_size: size, has_next: hasNext };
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
    setUserActive: function (id, active) { return window.CourtApi.patch("/api/v1/admin/users/" + encodeURIComponent(id) + "/status", { is_active: !!active }); },
    setUserRole: function (id, role) { return window.CourtApi.patch("/api/v1/admin/users/" + encodeURIComponent(id) + "/role", { role: role }); },
    listBookings: listBookings,
    getBooking: function (id) { return window.CourtApi.get("/api/v1/bookings/" + encodeURIComponent(id)); },
    listCheckins: listCheckins
  };
})();
