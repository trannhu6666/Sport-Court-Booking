(function () {
  "use strict";
  var previewMode = document.documentElement.dataset.uiPreview === "true";
  var data = previewMode && window.BookingMockData ? window.BookingMockData : {};
  var authUtils = window.ManagementAuthUtils;
  var scheduleUtils = window.ScheduleUtils;
  var dataMode = previewMode ? "demo" : "api";
  var demoCourtData = previewMode && window.CourtDemoData ? window.CourtDemoData.create() : { sports: [], venues: [], courts: [], slots: [] };
  var demoBookings = previewMode && window.BookingDemoData ? window.BookingDemoData.create() : [];
  var bookingSearch = "";
  var bookingDate = "";
  var bookingDateFrom = "";
  var bookingDateTo = "";
  var walkInSlotsState = { status: "idle", data: [], error: "", courtId: "", date: "" };
  var walkInSubmitting = false;
  var walkInCreateKey = "";
  var walkInPaymentKey = "";
  var walkInVenueId = "";
  var walkInCourtId = "";
  var walkInDate = "";
  var walkInSelectedSlotIds = [];
  var walkInDraft = { name: "", phone: "", email: "", method: "" };
  var walkInModalOpen = false;
  var walkInPaymentReceived = false;
  var venueImageFile = null;
  var venueImagePreviewUrl = "";
  var courtMediaFile = null;
  var courtMediaPreviewUrl = "";
  var courtMediaPrimary = true;
  var crudSavePending = false;
  var crudSaveLabel = "";
  var bookingStatus = "";
  var bookingVenueId = "";
  var ownerBookingsState = { status: "idle", data: [], error: "", hasMore: false };
  var ownerOverdueState = { status: "idle", data: [], error: "" };
  var ownerBookingPayments = {};
  var ownerBookingsRequestId = 0;
  var ownerBookingSearchTimer = null;
  var ownerBookingPageSize = 50;
  var ownerCompletionPending = {};
  var ownerCancellationPending = {};
  var ownerWalkInPaymentKeys = {};
  var venueSearch = "";
  var courtSearch = "";
  var sportSearch = "";
  var registryTab = "venues";
  var registryFilters = { sportId: "", active: "", venueId: "" };
  var qrScanner = null;
  var scannerInstance = null;
  var scannerStarting = false;
  var scannerStartPromise = null;
  var scannerStopPromise = null;
  var scannerEpoch = 0;
  var scannerState = "idle";
  var scannerScanGate = window.QrScanGate.create();
  var ownerCheckinPending = false;
  var scanResult = null;
  var crudFormState = null;
  var courtResources = {
    sports: { status: "idle", data: [], error: "" },
    venues: { status: "idle", data: [], error: "" },
    courts: { status: "idle", data: [], error: "" },
    slots: { status: "idle", data: [], error: "" }
  };
  var scheduleState = { status: "idle", data: [], error: "" };
  var scheduleRefreshPromise = null;
  var courtLoadPromise = null;
  var adminCatalogueSummary = { status: "idle", data: null, error: "" };
  var adminCatalogueSummaryPromise = null;
  var adminUsersState = { status: "idle", data: null, error: "", requestId: 0 };
  var adminBookingsState = { status: "idle", data: null, error: "", requestId: 0 };
  var adminBookingCustomers = {};
  var adminBookingSearchTimer = null;
  var adminOwnerNames = {};
  var adminOwnerNamesState = "idle";
  var adminCheckinsState = { status: "idle", data: null, error: "", requestId: 0 };
  var adminOverviewState = { status: "idle", data: null, error: "", requestId: 0 };
  var adminRevenueState = { status: "idle", items: [], error: "", requestId: 0 };
  var adminRevenueFilters = { preset: "month", date_from: "", date_to: "" };
  var adminUsersFilters = { page: 1, page_size: 25, q: "", role: "", is_active: "" };
  var adminBookingsFilters = { page: 1, page_size: 25, q: "", status: "", date_from: "", date_to: "" };
  var adminCheckinsFilters = { page: 1, page_size: 25, result: "", date_from: "", date_to: "" };
  var revenueSummaryState = { status: "idle", data: null, error: "" };
  var revenueSummaryFilters = { venue_id: "all", date_from: "", date_to: "", preset: "month" };
  var ownerRevenueVenuesState = { status: "idle", items: [], error: "" };
  var ownerRevenuePaymentsState = { status: "idle", items: [], hasMore: false, error: "" };
  var authUser = null;
  var demoRole = previewMode && window.MANAGEMENT_PREVIEW_ROLE === "ADMIN" ? "ADMIN" : (previewMode ? "OWNER" : "");
  var authRestorePromise = null;
  var authMessage = "";
  var loginMode = "api";
  var loginWorkspace = "OWNER";
  var loginEmailValue = "";
  var scheduleFilters = { search: "", date: "", courtId: "", venueId: "", status: "" };
  var calendarViews = {};
  var calendarOpenIds = {};
  var ownerNav = [
    ["dashboard", "Dashboard", "bi-grid-1x2"],
    ["reviews", "Reviews", "bi-star-half"],
    ["venues", "Venue & Court", "bi-buildings"],
    ["schedule", "Schedule", "bi-calendar3"],
    ["owner-bookings", "Bookings", "bi-journal-check"],
    ["qr-checkin", "QR Check-in", "bi-qr-code-scan"],
    ["revenue", "Revenue", "bi-graph-up-arrow"],
    ["owner-profile", "Settings", "bi-gear"]
  ];
  var adminNav = [
    ["admin-dashboard", "Dashboard", "bi-grid-1x2"],
    ["admin-reviews", "Reviews", "bi-star-half"],
    ["people", "Users & Owners", "bi-people"],
    ["admin-venues", "Venues & Courts", "bi-buildings"],
    ["admin-schedule", "Time Slots", "bi-calendar3"],
    ["admin-bookings", "Bookings", "bi-journal-check"],
    ["checkins", "Check-ins", "bi-qr-code"],
    ["admin-revenue", "Revenue", "bi-graph-up-arrow"],
    ["admin-profile", "Settings", "bi-gear"]
  ];
  var info = {
    dashboard: ["Owner dashboard", "Welcome back", "Your venues, courts, and daily operations."],
    reviews: ["Customer feedback", "Reviews", "Read and respond to reviews for your venues."],
    "admin-reviews": ["Platform moderation", "Reviews", "Review customer feedback across all venues and moderate reported content."],
    venues: ["Venue management", "Venue & Court", "Manage your sports venues, courts, and availability."],
    schedule: ["Court operations", "Facility Schedule", "Review your court availability for this week."],
    "owner-bookings": ["Owner operations", "Bookings Management", "Manage court reservations across your venues."],
    "qr-checkin": ["Front desk", "QR Check-in", "Verify a booking before play begins."],
    revenue: ["Business overview", "Revenue & Payouts", "Review revenue information for your venues."],
    "owner-profile": ["Preferences", "Settings", "Account information and appearance."],
    "admin-dashboard": ["System overview", "Admin Dashboard", "Review the shared sports and venue catalogue."],
    people: ["Directory", "Users & Court Owners", "Account directory."],
    "admin-venues": ["Platform registry", "Venue & Court", "Review the sports, venue, and court catalogue."],
    "admin-schedule": ["Platform operations", "Time Slot Management", "Manage time slots across all venues."],
    "admin-bookings": ["Platform activity", "Global Bookings", "Review booking activity."],
    checkins: ["Platform activity", "Check-in Management", "Review recent booking check-ins."],
    "admin-profile": ["Preferences", "Settings", "Account information and appearance."],
    "admin-revenue": ["System reporting", "Revenue & Payments", "Review successful payment transactions."]
  };
  var statSets = {
    dashboard: [["bi-calendar-check", "Today’s bookings"], ["bi-people", "Active customers"], ["bi-building", "My venues"], ["bi-currency-exchange", "Revenue this month"]],
    "admin-dashboard": [["bi-people", "Accounts"], ["bi-person-badge", "Owners"], ["bi-buildings", "Venues"], ["bi-grid-3x3", "Courts"], ["bi-journal-check", "Bookings"], ["bi-currency-exchange", "Successful revenue"]],
    "admin-dashboard-demo": [["bi-people", "Users"], ["bi-buildings", "Owners"], ["bi-journal-check", "Bookings"], ["bi-currency-exchange", "Booking value"]],
    venues: [["bi-buildings", "My venues"], ["bi-grid-3x3", "Total courts"], ["bi-clock-history", "Available slots"], ["bi-check-circle", "Open venues"]],
    bookings: [["bi-journal-check", "Bookings today"], ["bi-currency-exchange", "Revenue today"], ["bi-check2-circle", "Checked in"], ["bi-hourglass-split", "Needs attention"]],
    revenue: [["bi-currency-exchange", "Revenue this month"], ["bi-graph-up-arrow", "Revenue this week"], ["bi-wallet2", "Pending payout"], ["bi-calendar2-check", "Paid out this month"]],
    people: [["bi-people", "Demo accounts"], ["bi-person-check", "User accounts"], ["bi-building-check", "Owner accounts"], ["bi-person-exclamation", "Pending accounts"]],
    "admin-venues": [["bi-buildings", "Total venues"], ["bi-grid-3x3", "Courts listed"], ["bi-check-circle", "Open venues"], ["bi-hourglass-split", "Needs review"]],
    checkins: [["bi-qr-code", "Check-ins today"], ["bi-shield-check", "Verified"], ["bi-building", "Active venues"], ["bi-exclamation-circle", "Manual reviews"]],
    "admin-bookings": [["bi-journal-check", "Sample bookings"], ["bi-currency-exchange", "Sample booking value"], ["bi-check2-circle", "Checked in"], ["bi-hourglass-split", "Pending"]],
    "court-overview": [["bi-trophy", "Sports"], ["bi-buildings", "Venues"], ["bi-grid-3x3", "Courts"], ["bi-clock-history", "Active slot records"]],
    "court-registry": [["bi-trophy", "Sports"], ["bi-buildings", "Venues"], ["bi-grid-3x3", "Courts"], ["bi-check-circle", "Active venues"]]
  };

  function currentRoute() {
    return (location.hash.replace(/^#\/?/, "") || "login").toLowerCase();
  }
  function readDemoRole() {
    return "";
  }
  function currentRole() {
    return (authUser && authUser.role) || demoRole || "";
  }
  function homeRouteForRole(role) {
    return authUtils.homeRouteForRole(role);
  }
  function clearSession() {
    window.CourtApi.clearAccessToken();
    try { window.sessionStorage.removeItem("managementDemoRole"); } catch (error) { /* storage may be unavailable */ }
    authUser = null;
    demoRole = "";
    authRestorePromise = null;
    courtResources = {
      sports: { status: "idle", data: [], error: "" },
      venues: { status: "idle", data: [], error: "" },
      courts: { status: "idle", data: [], error: "" },
      slots: { status: "idle", data: [], error: "" }
    };
    scheduleState = { status: "idle", data: [], error: "" };
    courtLoadPromise = null;
    scheduleRefreshPromise = null;
    adminOwnerNames = {};
    adminOwnerNamesState = "idle";
  }
  function currentResources(allowDemo) {
    if (!allowDemo || dataMode !== "demo") return courtResources;
    return {
      sports: { status: "loaded", data: demoCourtData.sports, error: "" },
      venues: { status: "loaded", data: demoCourtData.venues, error: "" },
      courts: { status: "loaded", data: demoCourtData.courts, error: "" },
      slots: { status: "loaded", data: demoCourtData.slots, error: "" }
    };
  }
  function recordsFor(resource) {
    return demoCourtData[resource];
  }
  function nextDemoId(records) {
    return records.reduce(function (max, item) { return Math.max(max, Number(item.id) || 0); }, 0) + 1;
  }
  function esc(value) {
    return String(value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }
  function clearVenueImageDraft() {
    if (venueImagePreviewUrl && window.URL && window.URL.revokeObjectURL) window.URL.revokeObjectURL(venueImagePreviewUrl);
    venueImageFile = null;
    venueImagePreviewUrl = "";
  }
  function clearCourtMediaDraft() {
    if (courtMediaPreviewUrl && window.URL && window.URL.revokeObjectURL) window.URL.revokeObjectURL(courtMediaPreviewUrl);
    courtMediaFile = null;
    courtMediaPreviewUrl = "";
    courtMediaPrimary = true;
  }
  function fetchCollection(path) {
    return window.CourtApi.get(path).then(function (items) {
      if (!Array.isArray(items)) throw new Error("The API returned an unexpected list response.");
      return items;
    });
  }
  function normalizeCourtRecord(resource, item) {
    var record = Object.assign({}, item);
    record.is_active = resource === "slots" ? record.status === "AVAILABLE" : record.status === "ACTIVE";
    if (resource === "courts") record.sport_id = record.sport_category_id;
    return record;
  }
  function currentScheduleDate() {
    var parsed = scheduleUtils.parseDateInput(scheduleFilters.date);
    return parsed.valid ? parsed.iso : scheduleUtils.businessDateTime().slice(0, 10);
  }
  function loadCourtResources(force) {
    if (courtLoadPromise) return force ? courtLoadPromise.then(function () { return loadCourtResources(true); }) : courtLoadPromise;
    if (!force && Object.keys(courtResources).every(function (key) { return courtResources[key].status !== "idle"; })) return Promise.resolve();
    var keys = ["sports", "venues", "courts", "slots"];
    keys.forEach(function (key) { courtResources[key] = { status: "loading", data: force ? courtResources[key].data : [], error: "" }; });
    render();
    var ownerView = authUser && authUser.role === "OWNER";
    var sportsPath = ownerView ? "/api/v1/sports" : "/api/v1/admin/sports";
    var venuesPath = ownerView ? "/api/v1/owner/venues" : "/api/v1/admin/venues";
    courtLoadPromise = Promise.all([fetchCollection(sportsPath), fetchCollection(venuesPath)]).then(function (result) {
      var sports = result[0].map(function (item) { return normalizeCourtRecord("sports", item); });
      var venues = result[1].map(function (item) { return normalizeCourtRecord("venues", item); });
      var courts = [].concat.apply([], result[1].map(function (venue) {
        return (venue.courts || []).map(function (court) { return normalizeCourtRecord("courts", court); });
      }));
      courtResources.sports = { status: "loaded", data: sports, error: "" };
      courtResources.venues = { status: "loaded", data: venues, error: "" };
      courtResources.courts = { status: "loaded", data: courts, error: "" };
      var activeCourts = courts.filter(function (court) {
        var venue = venues.find(function (item) { return String(item.id) === String(court.venue_id); });
        return court.status === "ACTIVE" && venue && venue.status === "ACTIVE";
      });
      return scheduleUtils.fetchTimeSlotsForCourts(activeCourts, fetchCollection, currentScheduleDate()).then(function (slots) {
        var normalizedSlots = slots.map(function (item) { return normalizeCourtRecord("slots", item); });
        courtResources.slots = { status: "loaded", data: normalizedSlots, error: "" };
        scheduleState = { status: "loaded", data: normalizedSlots, error: "" };
      }).catch(function (error) {
        courtResources.slots = { status: "error", data: [], error: error.message || "Could not load time slots." };
        scheduleState = { status: "error", data: [], error: error.message || "Could not load time slots." };
      });
    }).catch(function (error) {
      keys.forEach(function (key) {
        courtResources[key] = { status: "error", data: [], error: error.message || "Could not load Court Service data." };
      });
      scheduleState = { status: "error", data: [], error: error.message || "Could not load Court Service data." };
    }).finally(function () {
      courtLoadPromise = null;
      render();
    });
    return courtLoadPromise;
  }
  function loadAdminCatalogueSummary(force) {
    if (dataMode !== "api" || !authUser || authUser.role !== "ADMIN") return Promise.resolve();
    if (adminCatalogueSummaryPromise) return adminCatalogueSummaryPromise;
    if (!force && adminCatalogueSummary.status !== "idle") return Promise.resolve();
    adminCatalogueSummary = { status: "loading", data: adminCatalogueSummary.data, error: "" };
    adminCatalogueSummaryPromise = loadCourtResources(force).then(function () {
      if (["sports", "venues", "courts", "slots"].some(function (key) { return courtResources[key].status !== "loaded"; })) {
        throw new Error("Court catalogue totals are unavailable because one or more lists could not be loaded.");
      }
      function totals(items) {
        return { total: items.length, active: items.filter(function (item) { return item.is_active; }).length };
      }
      adminCatalogueSummary = {
        status: "loaded", data: {
          sports: totals(courtResources.sports.data), venues: totals(courtResources.venues.data),
          courts: totals(courtResources.courts.data), time_slots: totals(courtResources.slots.data)
        }, error: ""
      };
    }).catch(function (error) {
      adminCatalogueSummary = { status: "error", data: null, error: error.message || "Could not load catalogue summary." };
    }).finally(function () {
      adminCatalogueSummaryPromise = null;
      if (currentRoute() === "admin-dashboard" && dataMode === "api") render();
    });
    return adminCatalogueSummaryPromise;
  }
  function adminApiErrorMessage(error, context) {
    var status = error && error.status;
    if (status === 401) return "Your session expired or you are not signed in. Sign in again.";
    if (status === 403) return "This account does not have Admin permission.";
    if (status === 404) {
      if (context === "list" || (error && error.detail === "Not Found")) return "This Admin API is not available in the connected service yet.";
      return "The requested record was not found.";
    }
    if (status === 409) return context === "status" ? "The account status change conflicts with current Admin safeguards." : "This request conflicts with the current record state.";
    if (status === 422) return "The filters or request are invalid.";
    if (status === 0) return "Could not connect to the API Gateway. Check that the management services are running.";
    if (status >= 500) return "The management service returned a server error. Try again later.";
    return "Could not load Admin data. Try again.";
  }
  function loadAdminPage(kind, filters, focusElement) {
    if (dataMode !== "api" || !authUser || authUser.role !== "ADMIN" || !window.AdminManagementApi) return Promise.resolve();
    var states = { users: adminUsersState, bookings: adminBookingsState, checkins: adminCheckinsState };
    var state = states[kind];
    var requestId = state.requestId + 1;
    state.requestId = requestId;
    state.status = "loading";
    state.error = "";
    if (currentRoute() === (kind === "users" ? "people" : kind === "bookings" ? "admin-bookings" : "checkins")) {
      if (focusElement) renderKeepingFocus(focusElement); else render();
    }
    var load = kind === "users" ? window.AdminManagementApi.listUsers(filters)
      : (kind === "bookings" ? window.AdminManagementApi.listBookings(filters) : window.AdminManagementApi.listCheckins(filters));
    return load.then(function (result) {
      if (state.requestId !== requestId) return;
      if (kind !== "bookings" || !result.items.length) {
        state.status = "loaded";
        state.data = result;
        return;
      }
      var customerIds = Array.from(new Set(result.items.map(function (booking) { return booking.customer_id; }).filter(Boolean)));
      return Promise.all(customerIds.map(function (id) {
        return window.AdminManagementApi.getUser(id).then(function (user) { return [String(id), user]; }, function () { return [String(id), null]; });
      })).then(function (customers) {
        if (state.requestId !== requestId) return;
        adminBookingCustomers = {};
        customers.forEach(function (entry) { if (entry[1]) adminBookingCustomers[entry[0]] = entry[1]; });
        state.status = "loaded";
        state.data = result;
      });
    }).catch(function (error) {
      if (state.requestId !== requestId) return;
      state.status = "error";
      state.error = adminApiErrorMessage(error, "list");
    }).finally(function () {
      if (state.requestId === requestId && currentRoute() === (kind === "users" ? "people" : kind === "bookings" ? "admin-bookings" : "checkins")) {
        if (focusElement) renderKeepingFocus(focusElement); else render();
      }
    });
  }
  function adminPagination(kind, result) {
    if (!result) return "";
    var more = typeof result.has_next === "boolean" ? result.has_next : result.page < Math.max(1, Math.ceil((result.total || 0) / result.page_size));
    var pageSummary = typeof result.total === "number" ? " of " + Math.max(1, Math.ceil(result.total / result.page_size)) + " · " + result.total + " records" : "";
    return '<div class="d-flex justify-content-between align-items-center gap-2 flex-wrap mt-3"><small class="text-secondary">Page ' + result.page + pageSummary + '</small><div class="d-flex gap-2"><button class="btn btn-sm btn-outline-secondary" type="button" data-admin-page="' + kind + '" data-page="' + Math.max(1, result.page - 1) + '" ' + (result.page <= 1 ? "disabled" : "") + '>Previous</button><button class="btn btn-sm btn-outline-secondary" type="button" data-admin-page="' + kind + '" data-page="' + (result.page + 1) + '" ' + (!more ? "disabled" : "") + '>Next</button></div></div>';
  }
  function adminListState(state) {
    if (state.status === "idle" || state.status === "loading") return '<div class="panel-body text-secondary" role="status">Loading records...</div>';
    if (state.status === "error") return '<div class="panel-body"><div class="alert alert-warning mb-0" role="alert">' + esc(state.error) + ' <button class="btn btn-sm btn-outline-secondary ms-2" type="button" data-admin-retry>Retry</button></div></div>';
    if (!state.data || !state.data.items.length) return '<div class="panel-body text-secondary" role="status">No records found.</div>';
    return "";
  }
  function refreshSchedule() {
    if (dataMode === "demo") {
      showActionConfirmation("Reset Demo Schedule", "Reset the demo schedule to its original data? Your demo schedule changes will be lost.", "Reset Schedule", function () {
        scheduleUtils.refreshDemoSchedule(demoCourtData, true, window.CourtDemoData.create().slots);
        scheduleFilters = scheduleUtils.emptyFilters();
        calendarViews["schedule-filter"] = null;
        calendarOpenIds["schedule-filter"] = false;
        if (crudFormState && crudFormState.resource === "slots") crudFormState = null;
        render();
        toast("Demo schedule restored. Filters were cleared so all sample slots are visible.");
      });
      return;
    }
    if (scheduleRefreshPromise) return scheduleRefreshPromise;
    var currentSlots = scheduleState.data;
    if (courtResources.courts.status === "error") {
      toast("Could not refresh time slots: " + (courtResources.courts.error || "Court list is unavailable."));
      return;
    }
    var courts = courtResources.courts.data.filter(function (court) {
      var venue = courtResources.venues.data.find(function (item) { return String(item.id) === String(court.venue_id); });
      return court.status === "ACTIVE" && venue && venue.status === "ACTIVE";
    });
    scheduleState = { status: "loading", data: currentSlots, error: "" };
    render();
    scheduleRefreshPromise = scheduleUtils.fetchTimeSlotsForCourts(courts, fetchCollection, currentScheduleDate()).then(function (slots) {
      slots = slots.map(function (item) { return normalizeCourtRecord("slots", item); });
      courtResources.slots = { status: "loaded", data: slots, error: "" };
      scheduleState = { status: "loaded", data: slots, error: "" };
      toast("Time slots refreshed.");
    }).catch(function (error) {
      var message = error.message || "Could not load time slots.";
      scheduleState = { status: "error", data: currentSlots, error: message };
      courtResources.slots = { status: "error", data: currentSlots, error: message };
      toast("Could not refresh time slots: " + message);
    }).finally(function () {
      scheduleRefreshPromise = null;
      render();
    });
    return scheduleRefreshPromise;
  }
  function renderKeepingFocus(element) {
    var key = element && element.dataset ? element.dataset.focusKey : "";
    var supportsSelection = element && (element.type === "search" || element.type === "text");
    var start = supportsSelection && typeof element.selectionStart === "number" ? element.selectionStart : null;
    var end = supportsSelection && typeof element.selectionEnd === "number" ? element.selectionEnd : null;
    render();
    if (!key) return;
    var replacement = document.querySelector('[data-focus-key="' + key + '"]');
    if (!replacement) return;
    replacement.focus();
    if (start !== null && (replacement.type === "search" || replacement.type === "text") && typeof replacement.setSelectionRange === "function") replacement.setSelectionRange(start, end);
  }
  function getCalendarView(pickerId, selectedDate) {
    if (!calendarViews[pickerId]) {
      var initialDate = selectedDate || scheduleUtils.businessDateTime().slice(0, 10);
      var parsed = scheduleUtils.parseDateInput(initialDate);
      var parts = (parsed.valid ? parsed.iso : scheduleUtils.businessDateTime().slice(0, 10)).split("-");
      calendarViews[pickerId] = { year: Number(parts[0]), month: Number(parts[1]) - 1 };
    }
    return calendarViews[pickerId];
  }
  function calendarGridMarkup(view, selectedDate) {
    return scheduleUtils.calendarDays(view.year, view.month).map(function (day) {
      var classes = "calendar-day" + (day.inMonth ? "" : " is-outside") + (day.iso === selectedDate ? " is-selected" : "");
      return '<button type="button" class="' + classes + '" data-calendar-day="' + day.iso + '" aria-pressed="' + (day.iso === selectedDate) + '" aria-label="' + day.iso + '">' + day.day + '</button>';
    }).join("");
  }
  function calendarPickerMarkup(pickerId, label, value, options) {
    options = options || {};
    var parsed = scheduleUtils.parseDateInput(value);
    var selectedDate = parsed.valid ? parsed.iso : "";
    var view = getCalendarView(pickerId, selectedDate);
    var months = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
    var monthOptions = months.map(function (month, index) { return '<option value="' + index + '" ' + (index === view.month ? "selected" : "") + '>' + month + '</option>'; }).join("");
    var yearOptions = "";
    for (var year = 1900; year <= 2100; year += 1) yearOptions += '<option value="' + year + '" ' + (year === view.year ? "selected" : "") + '>' + year + '</option>';
    var displayDate = scheduleUtils.formatDateDisplay(selectedDate) || options.emptyLabel || "Choose date";
    var required = options.required ? ' <span class="required-mark" aria-label="required">*</span>' : "";
    var fieldLabel = options.label ? '<label class="form-label" for="calendar-trigger-' + esc(pickerId) + '">' + esc(label) + required + '</label>' : "";
    var hiddenValue = options.fieldName ? '<input type="hidden" name="' + esc(options.fieldName) + '" value="' + esc(selectedDate) + '" data-calendar-field>' : "";
    var filterAttribute = options.filterAttribute || (pickerId === "schedule-filter" ? " data-schedule-date" : (pickerId === "booking-filter" ? " data-booking-date" : ""));
    return '<div class="calendar-picker" data-calendar-picker data-calendar-id="' + esc(pickerId) + '" data-date-value="' + esc(selectedDate) + '">' + fieldLabel + hiddenValue +
      '<button type="button" class="form-control calendar-date-trigger' + (options.required ? ' calendar-date-required' : '') + '" id="calendar-trigger-' + esc(pickerId) + '" data-calendar-toggle data-date-value="' + esc(selectedDate) + '"' + filterAttribute + ' aria-haspopup="dialog" aria-expanded="false" aria-label="' + esc(label) + '"><span class="calendar-date-label">' + esc(displayDate) + '</span><i class="bi bi-calendar3" aria-hidden="true"></i></button>' +
      '<div class="calendar-popover" data-calendar-popover role="dialog" aria-label="Choose ' + esc(label.toLowerCase()) + '" hidden><div class="calendar-navigation"><button type="button" class="btn btn-sm btn-outline-secondary" data-calendar-previous aria-label="Previous month"><i class="bi bi-chevron-left"></i></button><select class="form-select" data-calendar-month aria-label="Calendar month">' + monthOptions + '</select><select class="form-select" data-calendar-year aria-label="Calendar year">' + yearOptions + '</select><button type="button" class="btn btn-sm btn-outline-secondary" data-calendar-next aria-label="Next month"><i class="bi bi-chevron-right"></i></button></div><div class="calendar-weekdays" aria-hidden="true"><span>Mon</span><span>Tue</span><span>Wed</span><span>Thu</span><span>Fri</span><span>Sat</span><span>Sun</span></div><div class="calendar-days" data-calendar-days>' + calendarGridMarkup(view, selectedDate) + '</div></div></div>';
  }
  function updateCalendarGrid(picker) {
    if (!picker) return;
    var pickerId = picker.dataset.calendarId;
    var selectedDate = picker.dataset.dateValue || "";
    var view = getCalendarView(pickerId, selectedDate);
    var dayButtons = picker.querySelectorAll("[data-calendar-day]");
    var dayValues = scheduleUtils.calendarDays(view.year, view.month);
    dayButtons.forEach(function (button, index) {
      var day = dayValues[index];
      if (!day) return;
      var selected = day.iso === selectedDate;
      button.dataset.calendarDay = day.iso;
      button.textContent = day.day;
      button.className = "calendar-day" + (day.inMonth ? "" : " is-outside") + (selected ? " is-selected" : "");
      button.setAttribute("aria-pressed", String(selected));
      button.setAttribute("aria-label", day.iso);
    });
    var month = picker.querySelector("[data-calendar-month]");
    var year = picker.querySelector("[data-calendar-year]");
    if (month) month.value = String(view.month);
    if (year) year.value = String(view.year);
  }
  function setCalendarDate(picker, value) {
    var parsed = scheduleUtils.parseDateInput(value);
    if (!picker || (value && !parsed.valid)) return false;
    var selectedDate = parsed.valid ? parsed.iso : "";
    var pickerId = picker.dataset.calendarId;
    picker.dataset.dateValue = selectedDate;
    var label = picker.querySelector(".calendar-date-label");
    var hidden = picker.querySelector("[data-calendar-field]");
    var toggle = picker.querySelector("[data-calendar-toggle]");
    if (toggle) toggle.dataset.dateValue = selectedDate;
    if (label) label.textContent = scheduleUtils.formatDateDisplay(selectedDate) || "Choose date";
    if (hidden) hidden.value = selectedDate;
    var parts = selectedDate.split("-");
    if (parts.length === 3) calendarViews[pickerId] = { year: Number(parts[0]), month: Number(parts[1]) - 1 };
    updateCalendarGrid(picker);
    return true;
  }
  function shiftCalendarMonth(picker, delta) {
    var view = getCalendarView(picker.dataset.calendarId, picker.dataset.dateValue);
    var shifted = new Date(Date.UTC(view.year, view.month + delta, 1));
    calendarViews[picker.dataset.calendarId] = { year: shifted.getUTCFullYear(), month: shifted.getUTCMonth() };
    updateCalendarGrid(picker);
  }
  function closeCalendarPicker(picker, restoreFocus) {
    if (!picker) picker = document.querySelector('[data-calendar-picker][data-calendar-open="true"]');
    if (!picker) return;
    var calendar = picker.querySelector("[data-calendar-popover]");
    var toggle = picker.querySelector("[data-calendar-toggle]");
    if (!calendar) return;
    if (calendar.hidden) {
      picker.dataset.calendarOpen = "false";
      calendarOpenIds[picker.dataset.calendarId] = false;
      return;
    }
    calendar.hidden = true;
    picker.dataset.calendarOpen = "false";
    calendarOpenIds[picker.dataset.calendarId] = false;
    if (toggle) {
      toggle.setAttribute("aria-expanded", "false");
      if (restoreFocus) toggle.focus();
    }
  }
  function wireCalendarPicker(picker) {
    var toggle = picker.querySelector("[data-calendar-toggle]");
    var calendar = picker.querySelector("[data-calendar-popover]");
    var pickerId = picker.dataset.calendarId;
    if (!toggle || !calendar) return;
    toggle.addEventListener("click", function () {
      if (!calendar.hidden) { closeCalendarPicker(picker, false); return; }
      getCalendarView(pickerId, picker.dataset.dateValue);
      updateCalendarGrid(picker);
      calendar.hidden = false;
      picker.dataset.calendarOpen = "true";
      calendarOpenIds[pickerId] = true;
      toggle.setAttribute("aria-expanded", "true");
    });
    var monthSelect = picker.querySelector("[data-calendar-month]");
    var yearSelect = picker.querySelector("[data-calendar-year]");
    if (monthSelect) monthSelect.addEventListener("change", function () {
      calendarViews[pickerId].month = Number(monthSelect.value);
      updateCalendarGrid(picker);
    });
    if (yearSelect) yearSelect.addEventListener("change", function () {
      calendarViews[pickerId].year = Number(yearSelect.value);
      updateCalendarGrid(picker);
    });
    var previousMonth = picker.querySelector("[data-calendar-previous]");
    var nextMonth = picker.querySelector("[data-calendar-next]");
    if (previousMonth) previousMonth.addEventListener("click", function () { shiftCalendarMonth(picker, -1); });
    if (nextMonth) nextMonth.addEventListener("click", function () { shiftCalendarMonth(picker, 1); });
    picker.addEventListener("click", function (event) {
      var dayButton = event.target.closest("[data-calendar-day]");
      if (!dayButton) return;
      var selectedDate = dayButton.dataset.calendarDay;
      if (!scheduleUtils.parseDateInput(selectedDate).valid) return;
      if (pickerId === "schedule-filter") {
        var selectedFilters = scheduleUtils.selectScheduleDate(scheduleFilters, selectedDate);
        if (!selectedFilters) return;
        scheduleFilters = selectedFilters;
        setCalendarDate(picker, selectedDate);
        calendarOpenIds[pickerId] = false;
        render();
        if (dataMode !== "demo") refreshSchedule();
      } else if (pickerId === "booking-filter") {
        bookingDate = selectedDate;
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        if (dataMode === "demo") applyBookingFilters();
        else loadOwnerBookings();
      } else if (pickerId.indexOf("admin-checkins-") === 0) {
        var adminFilters = adminCheckinsFilters;
        adminFilters[pickerId.slice(pickerId.lastIndexOf("-") + 1) === "from" ? "date_from" : "date_to"] = selectedDate;
        adminFilters.page = 1;
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        loadAdminPage("checkins", adminFilters);
      } else if (pickerId.indexOf("owner-booking-") === 0) {
        var bookingDateKey = pickerId.slice("owner-booking-".length);
        if (bookingDateKey === "from") bookingDateFrom = selectedDate;
        else bookingDateTo = selectedDate;
        if (bookingDateFrom && bookingDateTo && bookingDateTo < bookingDateFrom) { toast("Choose a valid date range."); return; }
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        loadOwnerBookings(false);
      } else if (pickerId.indexOf("owner-revenue-") === 0) {
        var revenueDateKey = pickerId.slice("owner-revenue-".length);
        if (revenueDateKey === "from") revenueSummaryFilters.date_from = selectedDate;
        else revenueSummaryFilters.date_to = selectedDate;
        revenueSummaryFilters.preset = "custom";
        if (revenueSummaryFilters.date_from && revenueSummaryFilters.date_to && revenueSummaryFilters.date_to < revenueSummaryFilters.date_from) { toast("Choose a valid date range."); return; }
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        loadOwnerRevenueReport();
      } else if (pickerId.indexOf("admin-bookings-") === 0) {
        var bookingFilterKey = pickerId.slice("admin-bookings-".length) === "from" ? "date_from" : "date_to";
        adminBookingsFilters[bookingFilterKey] = selectedDate;
        adminBookingsFilters.page = 1;
        if (adminBookingsFilters.date_from && adminBookingsFilters.date_to && adminBookingsFilters.date_to < adminBookingsFilters.date_from) { toast("Choose a valid date range."); return; }
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        loadAdminPage("bookings", adminBookingsFilters);
      } else if (pickerId.indexOf("admin-revenue-") === 0) {
        var revenueFilterKey = pickerId.slice("admin-revenue-".length) === "from" ? "date_from" : "date_to";
        adminRevenueFilters.preset = "custom";
        adminRevenueFilters[revenueFilterKey] = selectedDate;
        if (adminRevenueFilters.date_from && adminRevenueFilters.date_to && adminRevenueFilters.date_to < adminRevenueFilters.date_from) { toast("Choose a valid date range."); return; }
        setCalendarDate(picker, selectedDate);
        closeCalendarPicker(picker, false);
        loadAdminRevenue();
      } else {
        setCalendarDate(picker, selectedDate);
        var error = picker.closest("form") && picker.closest("form").querySelector('[data-field-error="slot_date"]');
        if (error) error.textContent = "";
        var trigger = picker.querySelector("[data-calendar-toggle]");
        if (trigger) { trigger.classList.remove("is-invalid"); trigger.removeAttribute("aria-invalid"); }
        closeCalendarPicker(picker, false);
      }
    });
  }
  function retryButton() {
    return '<button class="btn btn-sm btn-outline-secondary" data-court-retry>Retry</button>';
  }
  function pendingWriteNotice() {
    if (dataMode === "demo") {
      return '<div class="alert alert-info py-2 small" role="status"><strong>Demo Mode:</strong> Changes affect only the in-memory sample data. Reload the page to restore the starter data.</div>';
    }
    if (authUser && authUser.role === "OWNER") return '<div class="alert alert-info py-2 small" role="status">You can create and update your venues and courts, and generate time slots. The service does not provide delete actions.</div>';
    if (authUser && authUser.role === "ADMIN") return '<div class="alert alert-info py-2 small" role="status">You can manage sports and change venue or court status. Other Court catalogue records are read-only here.</div>';
    return '<div class="alert alert-warning py-2 small" role="status">This catalogue is currently read-only.</div>';
  }
  function demoNotice(message) {
    return '<div class="alert alert-info py-2 small" role="status"><strong>Demo:</strong> ' + esc(message) + '</div>';
  }
  function courtStatus(active) {
    return badge(active ? "Active" : "Inactive");
  }
  function apiTime(value) {
    return esc(window.ManagementDateTime.formatBusinessTime(value) || "Unavailable");
  }

  function bookingApiTime(value) {
    var raw = String(value || "").trim();
    if (!raw) return "Unavailable";

    if (/^\d{2}:\d{2}(?::\d{2})?$/.test(raw)) {
      return apiTime(raw);
    }

    var milliseconds =
      window.ManagementDateTime.parseInstantMilliseconds(raw);

    if (!Number.isFinite(milliseconds)) return "Unavailable";

    return esc(
      new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Ho_Chi_Minh",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23"
      }).format(new Date(milliseconds))
    );
  }

  function bookingApiDate(value) {
    var raw = String(value || "").trim();
    if (!raw) return "Unavailable";

    if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
      return apiDate(raw);
    }

    var milliseconds =
      window.ManagementDateTime.parseInstantMilliseconds(raw);

    if (!Number.isFinite(milliseconds)) return "Unavailable";

    return esc(
      new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Ho_Chi_Minh",
        day: "2-digit",
        month: "2-digit",
        year: "numeric"
      }).format(new Date(milliseconds))
    );
  }

  function apiDate(value) {
    return esc(window.ManagementDateTime.formatBusinessDate(value) || "Unavailable");
  }
  function formatInstant(value) { return esc(window.ManagementDateTime.formatInstant(value) || "Unavailable"); }
  function isAvailableSlot(slot) { return dataMode === "demo" ? !!slot.is_active : slot.status === "AVAILABLE"; }
  function courtDisplayName(booking) {
    if (booking && typeof booking.court_name === "string" && booking.court_name.trim()) return booking.court_name.trim();
    var courts = courtResources.courts && courtResources.courts.data || [];
    var court = courts.find(function (item) { return String(item.id) === String(booking && booking.court_id); });
    return court && court.name ? court.name : "Court details unavailable";
  }
  function ownerDisplayName(ownerId) {
    if (authUser && String(authUser.id) === String(ownerId)) return "You";
    return adminOwnerNames[String(ownerId)] || (adminOwnerNamesState === "error" ? "Owner information unavailable" : "Loading Owner name…");
  }
  function loadAdminOwnerNames() {
    if (adminOwnerNamesState !== "idle" || !window.AdminManagementApi || typeof window.AdminManagementApi.listOwners !== "function") return;
    adminOwnerNamesState = "loading";
    window.AdminManagementApi.listOwners().then(function (owners) {
      var names = {};
      owners.forEach(function (owner) { if (owner && owner.id !== undefined && owner.full_name) names[String(owner.id)] = owner.full_name; });
      adminOwnerNames = names;
      adminOwnerNamesState = "loaded";
    }).catch(function () { adminOwnerNamesState = "error"; }).finally(function () {
      if (currentRoute() === "admin-venues") render();
    });
  }
  function formatPriceVnd(value) {
    var parts = String(value === null || value === undefined ? "" : value).split(".");
    var whole = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    var fraction = (parts[1] || "").replace(/0+$/, "");
    return esc(whole + (fraction ? "," + fraction : "") + " VND/hour");
  }
  function resourceError(label, error) {
    var gatewayOffline = /failed to fetch|networkerror|connection refused|load failed/i.test(String(error || ""));
    return '<div class="alert alert-danger d-flex justify-content-between align-items-center gap-2" role="alert"><span>' + (gatewayOffline ? "Could not load the latest information. Check your connection and try again." : "Could not load " + esc(label) + ". " + esc(error || "Please try again.")) + '</span>' + retryButton() + "</div>";
  }
  function crudOpenButton(resource, id, label, style) {
    return '<button type="button" class="btn btn-sm ' + (style || "btn-outline-secondary") + '" data-crud-open="' + esc(resource) + '" data-crud-id="' + esc(id === undefined ? "" : id) + '">' + esc(label) + "</button>";
  }
  function canAddApiResource(resource) {
    return !!authUser && ((authUser.role === "OWNER" && ["venues", "courts", "slots"].indexOf(resource) >= 0) || (authUser.role === "ADMIN" && ["sports", "venues", "courts"].indexOf(resource) >= 0));
  }
  function canEditApiResource(resource) {
    return !!authUser && ((authUser.role === "OWNER" && ["venues", "courts", "slots"].indexOf(resource) >= 0) || (authUser.role === "ADMIN" && ["sports", "venues", "courts"].indexOf(resource) >= 0));
  }
  function courtStatusActionButton(resource, record) {
    var status = record.status || (record.is_active ? "ACTIVE" : "INACTIVE");
    var next = resource === "courts" ? (status === "ACTIVE" ? "MAINTENANCE" : "ACTIVE") : (status === "ACTIVE" ? "INACTIVE" : "ACTIVE");
    var label = next === "ACTIVE" ? "Reactivate" : (next === "MAINTENANCE" ? "Set maintenance" : "Deactivate");
    var style = next === "ACTIVE" ? "btn-outline-success" : "btn-outline-danger";
    return '<button type="button" class="btn btn-sm ' + style + '" data-court-status-resource="' + resource + '" data-court-status-id="' + esc(record.id) + '" data-court-status-next="' + next + '">' + label + '</button>';
  }
  function timeSlotStatusActionButton(slot) {
    if (!slot || (slot.status !== "AVAILABLE" && slot.status !== "INACTIVE")) return "";
    var next = slot.status === "AVAILABLE" ? "INACTIVE" : "AVAILABLE";
    var label = next === "INACTIVE" ? "Deactivate" : "Reactivate";
    var style = next === "INACTIVE" ? "btn-outline-danger" : "btn-outline-success";
    return '<button type="button" class="btn btn-sm ' + style + '" data-slot-status data-slot-id="' + esc(slot.id) + '" data-slot-status-next="' + next + '">' + label + '</button>';
  }
  function crudDeleteButton(resource, id) {
    if (dataMode !== "demo") return "";
    var enabled = dataMode === "demo" || (authUser && ((authUser.role === "ADMIN" && ["sports", "venues", "courts", "slots"].indexOf(resource) >= 0) || (authUser.role === "OWNER" && resource !== "sports")));
    return '<button type="button" class="btn btn-sm btn-outline-danger" data-crud-delete="' + esc(resource) + '" data-crud-id="' + esc(id) + '" ' + (!enabled ? 'disabled title="This action is not available for this account"' : "") + '>Delete</button>';
  }
  function formInput(label, name, value, type, attributes, full) {
    var required = /\brequired\b/.test(attributes || "");
    return '<div class="' + (full ? "crud-field-full" : "") + '"><label class="form-label" for="crud-' + name + '">' + label + (required ? ' <span class="required-mark" aria-label="required">*</span>' : "") +
      '</label><input class="form-control" id="crud-' + name + '" name="' + name + '" type="' + (type || "text") + '" value="' + esc(value === null || value === undefined ? "" : value) + '" ' + (attributes || "") + (required ? ' aria-required="true"' : "") + '><div class="field-error" data-field-error="' + name + '" aria-live="polite"></div></div>';
  }
  function formTextarea(label, name, value, attributes) {
    return '<div class="crud-field-full"><label class="form-label" for="crud-' + name + '">' + label +
      '</label><textarea class="form-control" id="crud-' + name + '" name="' + name + '" ' + (attributes || "") + '>' + esc(value || "") + "</textarea><div class=\"field-error\" data-field-error=\"" + name + "\" aria-live=\"polite\"></div></div>";
  }
  function formSelect(label, name, items, selected, textFor) {
    var options = items.map(function (item) {
      return '<option value="' + esc(item.id) + '" ' + (String(item.id) === String(selected) ? "selected" : "") + '>' + esc(textFor(item)) + "</option>";
    }).join("");
    return '<div><label class="form-label" for="crud-' + name + '">' + label + ' <span class="required-mark" aria-label="required">*</span></label><select class="form-select" id="crud-' + name + '" name="' + name + '" required aria-required="true"><option value="">Choose ' + label.toLowerCase() + "</option>" + options + "</select><div class=\"field-error\" data-field-error=\"" + name + "\" aria-live=\"polite\"></div></div>";
  }
  function timeSelect(label, name, value) {
    var selected = value ? apiTime(value) : "";
    var options = '<option value="">Choose ' + label.toLowerCase() + '</option>';
    for (var minutes = 0; minutes < 24 * 60; minutes += 30) {
      var hour = String(Math.floor(minutes / 60)).padStart(2, "0");
      var minute = String(minutes % 60).padStart(2, "0");
      var timeValue = hour + ":" + minute;
      options += '<option value="' + timeValue + '" ' + (selected === timeValue ? "selected" : "") + '>' + timeValue + '</option>';
    }
    return '<div><label class="form-label" for="crud-' + name + '">' + label + ' <span class="required-mark" aria-label="required">*</span></label><select class="form-select" id="crud-' + name + '" name="' + name + '" required aria-required="true">' + options + '</select><div class="field-error" data-field-error="' + name + '" aria-live="polite"></div></div>';
  }
  function apiTimeInput(label, name, value) {
    return '<div><label class="form-label" for="crud-' + name + '">' + label + ' <span class="required-mark" aria-label="required">*</span></label><input class="form-control" type="time" id="crud-' + name + '" name="' + name + '" value="' + apiTime(value) + '" required><div class="field-error" data-field-error="' + name + '" aria-live="polite"></div></div>';
  }
  function formActiveField(active) {
    return '<label class="crud-field-full form-check"><input class="form-check-input" type="checkbox" name="is_active" ' + (active ? "checked" : "") + '><span class="form-check-label">Active</span></label>';
  }
  function formStatusSelect(label, name, values, selected) {
    var options = values.map(function (value) {
      return '<option value="' + esc(value) + '" ' + (String(selected || values[0]) === value ? "selected" : "") + '>' + esc(value.replace("_", " ")) + '</option>';
    }).join("");
    return '<div><label class="form-label" for="crud-' + name + '">' + label + '</label><select class="form-select" id="crud-' + name + '" name="' + name + '">' + options + '</select></div>';
  }
  function crudFormMarkup(resource, resources) {
    if (!crudFormState || crudFormState.resource !== resource) return "";
    var records = dataMode === "demo" ? recordsFor(resource) : resources[resource].data;
    var record = crudFormState.record || (crudFormState.id === null ? null : records.find(function (item) { return String(item.id) === String(crudFormState.id); }));
    var editing = !!record;
    var title = (editing ? "Edit " : "Add ") + ({ sports: "Sport", venues: "Venue", courts: "Court", slots: "Time Slot" }[resource]);
    var fields = "";
    if (dataMode === "api" && resource === "sports") {
      fields = formInput("Name", "name", record && record.name, "text", 'maxlength="50" required') + formStatusSelect("Status", "status", ["ACTIVE", "INACTIVE"], record && record.status);
    } else if (dataMode === "api" && resource === "venues") {
      var adminCreatingVenue = authUser && authUser.role === "ADMIN";
      fields = adminCreatingVenue
        ? (editing ? '<div class="crud-field-full small text-secondary">Assigned Owner: #' + esc(record.owner_id) + '</div>' : formInput("Owner account ID", "owner_id", "", "number", 'min="1" step="1" required'))
        : '<div class="crud-field-full small text-secondary">Owner identity is taken from your authenticated account by Court Service.</div>';
      fields +=
        formInput("Name", "name", record && record.name, "text", 'maxlength="100" required') +
        formInput("Address", "address", record && record.address, "text", 'maxlength="255" required', true) +
        formStatusSelect("Status", "status", ["ACTIVE", "INACTIVE"], record && record.status);
      if (authUser && ["OWNER", "ADMIN"].indexOf(authUser.role) >= 0) {
        var venueImageSource = venueImagePreviewUrl || (record && record.image_url) || "";
        fields += '<div class="crud-field-full venue-image-manager"><h4 class="fs-6">Venue image</h4>' + (venueImageSource ? '<img class="venue-image-preview" src="' + esc(venueImageSource) + '" alt="Venue image preview" data-venue-image-preview>' : '<div class="venue-image-empty" data-venue-image-empty>No Venue image has been saved.</div>') + '<label class="form-label mt-3" for="venue-image-file">Choose image</label><input class="form-control" id="venue-image-file" type="file" accept="image/jpeg,image/png,image/webp,image/gif" data-venue-image-file><small class="d-block text-secondary mt-2">JPEG, PNG, WEBP, or GIF; maximum 20 MB. Save the Venue to upload a new image to Cloudinary. Selecting a replacement does not change the saved image until upload succeeds.</small>' + (venueImageFile ? '<small class="d-block text-success mt-1" role="status" data-venue-image-selection>Selected: ' + esc(venueImageFile.name) + ' (preview only)</small>' : '') + '</div>';
      }
    } else if (dataMode === "api" && resource === "courts") {
      fields = (editing ? '<div class="crud-field-full small text-secondary">Venue cannot be changed for an existing court.</div>' : formSelect("Venue", "venue_id", resources.venues.data, "", function (item) { return item.name; })) +
        formSelect("Sport", "sport_category_id", resources.sports.data, record && record.sport_category_id, function (item) { return item.name; }) +
        formInput("Name", "name", record && record.name, "text", 'maxlength="50" required') +
        formInput("Price per hour (VND)", "price_per_hour", record && record.price_per_hour, "number", 'min="0.01" step="0.01" required') +
        formStatusSelect("Status", "status", ["ACTIVE", "MAINTENANCE"], record && record.status);
      if (authUser && ["OWNER", "ADMIN"].indexOf(authUser.role) >= 0) {
        fields += '<div class="crud-field-full court-media-manager"><h4 class="fs-6">Court media</h4>' + (editing ? courtMediaGalleryMarkup(record.media) : '<p class="small text-secondary">Choose an image or video now; it will upload after the Court is saved.</p>') + courtMediaPreviewMarkup() + '<label class="form-label mt-3" for="court-media-file">Choose image or video</label><input class="form-control" id="court-media-file" type="file" accept="image/jpeg,image/png,image/webp,image/gif,video/mp4,video/webm" data-court-media-file><div class="form-check mt-2"><input class="form-check-input" id="court-media-primary" type="checkbox" ' + (courtMediaPrimary ? 'checked' : '') + ' data-court-media-primary><label class="form-check-label" for="court-media-primary">Set as primary media</label></div>' + (editing ? '<button class="btn btn-sm btn-outline-primary mt-3" type="button" data-court-media-upload data-court-id="' + esc(record.id) + '">Upload media</button>' : '') + '<small class="d-block text-secondary mt-2">JPEG, PNG, WEBP, GIF, MP4, or WEBM; maximum 20 MB. The Court Service saves uploaded media through its configured Cloudinary account.</small></div>';
      }
    } else if (dataMode === "api" && resource === "slots") {
      var slotCourt = record && resources.courts.data.find(function (item) { return String(item.id) === String(record.court_id); });
      var selectedVenueId = slotCourt ? slotCourt.venue_id : "";
      var filteredCourts = selectedVenueId ? scheduleUtils.courtsForVenue(resources.courts.data, selectedVenueId).filter(function (item) { return item.status === "ACTIVE"; }) : [];
      fields = (editing
        ? '<div class="crud-field-full small text-secondary">Venue: ' + esc((resources.venues.data.find(function (venue) { return String(venue.id) === String(selectedVenueId); }) || {}).name || "Unavailable") + ' · Court: ' + esc(slotCourt ? slotCourt.name : "Unavailable") + '</div><input type="hidden" name="venue_id" value="' + esc(selectedVenueId) + '"><input type="hidden" name="court_id" value="' + esc(record.court_id) + '"><div class="crud-field-full small text-secondary">Only unheld AVAILABLE slots can be edited. Slot status cannot be changed here.</div>'
        : '<div><label class="form-label" for="crud-venue_id">Venue</label><select class="form-select" id="crud-venue_id" name="venue_id" required><option value="">Choose venue</option>' + resources.venues.data.filter(function (venue) { return venue.status === "ACTIVE"; }).map(function (venue) { return '<option value="' + esc(venue.id) + '" ' + (String(venue.id) === String(selectedVenueId) ? "selected" : "") + '>' + esc(venue.name) + '</option>'; }).join("") + '</select></div>' +
        '<div><label class="form-label" for="crud-court_id">Court</label><select class="form-select" id="crud-court_id" name="court_id" data-slot-court required><option value="">Choose court</option>' + filteredCourts.map(function (court) { return '<option value="' + esc(court.id) + '" ' + (record && String(court.id) === String(record.court_id) ? "selected" : "") + '>' + esc(court.name) + '</option>'; }).join("") + '</select></div>') +
        calendarPickerMarkup("slot-date", "Date", record && record.slot_date, { fieldName: "slot_date", required: true, label: true }) +
        apiTimeInput("Start time", "start_time", record && record.start_time) + apiTimeInput("End time", "end_time", record && record.end_time);
    } else if (resource === "sports") {
      fields = formInput("Name", "name", record && record.name, "text", 'maxlength="100" required') +
        formTextarea("Description", "description", record && record.description, "") + formActiveField(!record || record.is_active);
    } else if (resource === "venues") {
      if (dataMode === "api" && authUser && authUser.role === "ADMIN") fields += formInput("Owner user ID", "owner_id", record && record.owner_id, "number", 'min="1" step="1" required');
      else if (dataMode === "api") fields += '<div class="crud-field-full small text-secondary">Owner ID: ' + esc(authUser ? authUser.id : "Unavailable") + ' (taken from your authenticated account)</div>';
      else fields += '<div class="crud-field-full small text-secondary">Owner: Demo preview, not linked to an account</div>';
      fields += formInput("Name", "name", record && record.name, "text", 'maxlength="200" required') +
        formInput("Address", "address", record && record.address, "text", 'maxlength="255" required', true) +
        formTextarea("Description", "description", record && record.description, "") +
        formInput("Phone", "phone", record && record.phone, "tel", 'maxlength="20"') + formActiveField(!record || record.is_active);
    } else if (resource === "courts") {
      fields = formSelect("Venue", "venue_id", resources.venues.data, record && record.venue_id, function (item) { return item.name; }) +
        formSelect("Sport", "sport_id", resources.sports.data, record && record.sport_id, function (item) { return item.name; }) +
        formInput("Name", "name", record && record.name, "text", 'maxlength="100" required') +
        formInput("Price per hour (VND)", "price_per_hour", record && record.price_per_hour, "text", 'inputmode="decimal" placeholder="120000.00" required') +
        formTextarea("Description", "description", record && record.description, "") + formActiveField(!record || record.is_active);
    } else {
      var slotCourt = record && resources.courts.data.find(function (item) { return String(item.id) === String(record.court_id); });
      var selectedVenueId = slotCourt ? slotCourt.venue_id : "";
      var filteredCourts = selectedVenueId ? scheduleUtils.courtsForVenue(resources.courts.data, selectedVenueId) : [];
      var courtPlaceholder = selectedVenueId ? (filteredCourts.length ? "Choose court" : "No courts for this venue") : "Choose a venue first";
      var courtOptions = filteredCourts.map(function (item) {
        return '<option value="' + esc(item.id) + '" ' + (record && String(item.id) === String(record.court_id) ? "selected" : "") + '>' + esc(item.name) + '</option>';
      }).join("");
      fields = formSelect("Venue", "venue_id", resources.venues.data, selectedVenueId, function (item) { return item.name; }) +
        '<div><label class="form-label" for="crud-court_id">Court <span class="required-mark" aria-label="required">*</span></label><select class="form-select" id="crud-court_id" name="court_id" data-slot-court required aria-required="true"><option value="">' + courtPlaceholder + '</option>' + courtOptions + '</select><div class="field-error" data-field-error="court_id" aria-live="polite"></div></div>' +
        calendarPickerMarkup("slot-date", "Date", record && record.slot_date, { fieldName: "slot_date", required: true, label: true }) +
        timeSelect("Start time", "start_time", record && record.start_time) +
        timeSelect("End time", "end_time", record && record.end_time) + formActiveField(!record || record.is_active);
    }
    var prerequisiteNotice = "";
    if (dataMode === "api" && resource === "courts" && resources.sports.status === "loaded" && !resources.sports.data.length) {
      prerequisiteNotice = '<div class="crud-field-full alert alert-warning py-2 small" role="status">No Sports are available. An ADMIN must create a Sport before Court creation.</div>';
    }
    if (dataMode === "api" && resource === "slots" && resources.courts.status === "loaded" && !resources.courts.data.length) {
      prerequisiteNotice = '<div class="crud-field-full alert alert-warning py-2 small" role="status">No Courts are available. Create a Venue and Court with an existing Sport before adding Time Slots.</div>';
    }
    var apiWritable = dataMode === "api" && authUser && ((authUser.role === "ADMIN" && resource === "sports") || (authUser.role === "OWNER" && ["venues", "courts", "slots"].indexOf(resource) >= 0));
    var canSave = dataMode === "demo" || apiWritable;
    var save = dataMode === "demo"
      ? '<button type="submit" class="btn btn-success">Save in Demo Mode</button>'
      : '<button type="submit" class="btn btn-success" ' + (canSave && !crudSavePending ? "" : "disabled") + '>' + (crudSavePending ? esc(crudSaveLabel || "Saving...") : (canSave ? "Save changes" : "View only")) + '</button>';
    return '<form class="crud-form-card" data-crud-form data-crud-resource="' + resource + '" data-crud-id="' + (record ? esc(record.id) : "") + '" novalidate><div class="d-flex justify-content-between align-items-center"><h3>' + title +
      '</h3><span class="badge-soft ' + (dataMode === "demo" || apiWritable ? "" : "warning") + '">' + (dataMode === "demo" ? "Demo only" : (apiWritable ? (authUser.role === "ADMIN" ? "Admin access" : "Owner access") : "View only")) + '</span></div><div class="crud-grid">' + prerequisiteNotice + fields +
      '</div><div class="crud-form-footer">' +
      '<button type="button" class="btn btn-outline-secondary" data-crud-cancel ' + (crudSavePending ? "disabled" : "") + '>Cancel</button>' + save + '</div></form>';
  }
  function validateDemoForm(resource, values, id) {
    if (resource === "sports") {
      if (!values.name || values.name.length > 100) return { field: "name", message: "Enter a sport name with at most 100 characters." };
      if (demoCourtData.sports.some(function (item) { return String(item.id) !== String(id) && item.name.toLowerCase() === values.name.toLowerCase(); })) return { field: "name", message: "A sport with this name already exists." };
    }
    if (resource === "venues") {
      if (!values.name || values.name.length > 200) return { field: "name", message: "Enter a venue name with at most 200 characters." };
      if (!values.address || values.address.length > 255) return { field: "address", message: "Enter a venue address with at most 255 characters." };
      if (values.phone && values.phone.length > 20) return { field: "phone", message: "Phone must be at most 20 characters." };
    }
    if (resource === "courts") {
      if (!values.name || values.name.length > 100) return { field: "name", message: "Enter a court name with at most 100 characters." };
      if (!demoCourtData.venues.some(function (item) { return String(item.id) === String(values.venue_id); })) return { field: "venue_id", message: "Choose a valid venue." };
      if (!demoCourtData.sports.some(function (item) { return String(item.id) === String(values.sport_id); })) return { field: "sport_id", message: "Choose a valid sport." };
      if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(values.price_per_hour) || /^0+(?:\.0{1,2})?$/.test(values.price_per_hour)) return { field: "price_per_hour", message: "Price must be greater than zero with at most 2 decimal places." };
    }
    if (resource === "slots") {
      if (!demoCourtData.courts.some(function (item) { return String(item.id) === String(values.court_id); })) return { field: "court_id", message: "Choose a valid court." };
      var chosenCourt = demoCourtData.courts.find(function (item) { return String(item.id) === String(values.court_id); });
      if (!chosenCourt || String(chosenCourt.venue_id) !== String(values.venue_id)) return { field: "court_id", message: "Choose a court that belongs to the selected venue." };
      if (!scheduleUtils.parseDateInput(values.slot_date).valid) return { field: "slot_date", message: "Enter a valid date as dd/MM/yyyy, for example 23/10/2026." };
      if (!values.start_time || !values.end_time || values.start_time.slice(0, 5) >= values.end_time.slice(0, 5)) return { field: "end_time", message: "Ensure start time is earlier than end time." };
      var halfHourTime = /^(?:[01]\d|2[0-3]):(?:00|30)$/;
      if (!halfHourTime.test(values.start_time.slice(0, 5)) || !halfHourTime.test(values.end_time.slice(0, 5))) return { field: "start_time", message: "Choose start and end times in 30-minute increments." };
      var existingSlot = id ? demoCourtData.slots.find(function (item) { return String(item.id) === String(id); }) : null;
      var futureError = scheduleUtils.validateFutureStart(values, existingSlot);
      if (futureError) return { field: "start_time", message: futureError };
      if (scheduleUtils.hasTimeSlotOverlap(demoCourtData.slots, values, id)) return { field: "start_time", message: "This time range duplicates or overlaps another slot for the selected court." };
    }
    return null;
  }
  function demoFormValues(form, resource) {
    var values = Object.fromEntries(new FormData(form).entries());
    values.is_active = form.elements.is_active.checked;
    ["name", "address", "description", "phone", "price_per_hour"].forEach(function (key) {
      if (values[key] === undefined || values[key] === null) values[key] = "";
    });
    ["name", "address", "description", "phone", "price_per_hour"].forEach(function (key) {
      if (values[key] !== undefined) values[key] = values[key].trim();
    });
    if (resource === "courts") {
      values.venue_id = Number(values.venue_id);
      values.sport_id = Number(values.sport_id);
      values.price_per_hour = values.price_per_hour;
      if (!values.description) values.description = null;
    }
    if (resource === "venues") {
      if (!values.description) values.description = null;
      if (!values.phone) values.phone = null;
      values.owner_id = null;
      values.created_at = null;
    }
    if (resource === "sports" && !values.description) values.description = null;
    if (resource === "slots") {
      values.venue_id = Number(values.venue_id);
      values.court_id = Number(values.court_id);
      var date = scheduleUtils.parseDateInput(values.slot_date);
      if (date.valid) values.slot_date = date.iso;
      values.start_time += ":00";
      values.end_time += ":00";
    }
    return values;
  }
  function detailButton(resource, id, label) {
    return '<button class="btn btn-sm btn-outline-secondary" data-resource-detail="' + esc(resource) + '" data-resource-id="' + esc(id) + '">' + esc(label || "Details") + "</button>";
  }
  function courtMediaGalleryMarkup(media) {
    var items = Array.isArray(media) ? media : [];
    if (!items.length) return '<p class="small text-secondary">No Court media uploaded.</p>';
    return '<div class="court-media-gallery">' + items.map(function (item) {
      var rawUrl = String(item.media_url || "");
      if (!/^https:\/\//i.test(rawUrl)) return '<figure class="court-media-item"><figcaption>Media URL is not a secure HTTPS address.</figcaption></figure>';
      var url = esc(rawUrl);
      var preview = item.media_type === "IMAGE"
        ? '<img src="' + url + '" alt="Court image" loading="lazy">'
        : '<video src="' + url + '" controls preload="metadata" aria-label="Court video"></video>';
      return '<figure class="court-media-item">' + preview + '<figcaption><a href="' + url + '" target="_blank" rel="noopener noreferrer">Open ' + esc(String(item.media_type || "media").toLowerCase()) + '</a>' + (item.is_primary ? ' <span class="badge-soft">Primary</span>' : "") + '</figcaption></figure>';
    }).join("") + '</div>';
  }
  function courtMediaPreviewMarkup() {
    if (!courtMediaFile) return "";
    var preview = courtMediaPreviewUrl && /^image\//.test(courtMediaFile.type)
      ? '<img class="venue-image-preview" src="' + esc(courtMediaPreviewUrl) + '" alt="Selected Court image preview">'
      : '<p class="small text-secondary mb-1">Preview is unavailable for this video format.</p>';
    return '<div class="mt-2" data-court-media-selection>' + preview + '<small class="d-block text-success mt-1" role="status">Selected: ' + esc(courtMediaFile.name) + ' (not uploaded yet)</small></div>';
  }
  function showResourceDetails(resource, item) {
    var fields = {
      sports: [["id", "ID"], ["name", "Name"], ["status", "Status"]],
      venues: [["id", "ID"], ["owner_id", authUser && authUser.role === "ADMIN" ? "Owner" : "Owner account"], ["name", "Name"], ["address", "Address"], ["status", "Status"], ["created_at", "Created"]],
      courts: [["id", "ID"], ["venue_id", "Venue"], ["sport_category_id", "Sport"], ["name", "Court"], ["price_per_hour", "Price/hour"], ["status", "Status"]],
      "time-slots": [["id", "ID"], ["court_id", "Court"], ["venue_id", "Venue"], ["slot_date", "Date"], ["start_time", "Start"], ["end_time", "End"], ["status", "Status"]]
    }[resource] || [];
    if (resource === "courts" && authUser && authUser.role === "ADMIN") fields.splice(2, 0, ["owner_id", "Owner"]);
    var title = { sports: "Sport details", venues: "Venue details", courts: "Court details", "time-slots": "Time slot details" }[resource] || "Details";
    var rows = fields.filter(function (field) {
      return field[0] === "venue_id" && (resource === "time-slots" || resource === "courts")
        ? (resource === "courts" ? item.venue_id !== null && item.venue_id !== undefined : item.court_id !== null && item.court_id !== undefined)
        : field[0] === "owner_id" && resource === "courts"
          ? true
          : item[field[0]] !== null && item[field[0]] !== undefined && item[field[0]] !== "";
    }).map(function (field) {
      var value = item[field[0]];
      if (resource === "courts" && field[0] === "venue_id") {
        var courtVenue = currentResources(true).venues.data.find(function (venue) { return String(venue.id) === String(item.venue_id); });
        value = courtVenue ? courtVenue.name : "Venue information unavailable";
      }
      if (resource === "courts" && field[0] === "owner_id") {
        var ownerVenue = currentResources(true).venues.data.find(function (venue) { return String(venue.id) === String(item.venue_id); });
        value = ownerVenue ? ownerDisplayName(ownerVenue.owner_id) : "Owner information unavailable";
      }
      if (resource === "venues" && field[0] === "owner_id") value = ownerDisplayName(value);
      else if (resource === "venues" && field[0] === "created_at") value = window.ManagementDateTime.formatInstant(value) || "Unavailable";
      else if (resource === "time-slots" && field[0] === "court_id") {
        var detailResources = currentResources(true);
        var detailCourt = detailResources.courts.data.find(function (court) { return String(court.id) === String(item.court_id); });
        value = detailCourt ? detailCourt.name : "Court information unavailable";
      }
      if (resource === "time-slots" && field[0] === "venue_id") {
        var venueResources = currentResources(true);
        var slotCourt = venueResources.courts.data.find(function (court) { return String(court.id) === String(item.court_id); });
        var detailVenue = slotCourt && venueResources.venues.data.find(function (venue) { return String(venue.id) === String(slotCourt.venue_id); });
        value = detailVenue ? detailVenue.name : "Venue information unavailable";
      }
      if (field[0] === "is_active") value = value ? "Active" : "Inactive";
      if (field[0] === "price_per_hour") value = formatPriceVnd(value);
      else if (field[0] === "start_time" || field[0] === "end_time") value = apiTime(value);
      else value = esc(value === null || value === undefined || value === "" ? "—" : value);
      var nowrap = ["Date", "Start", "End"].indexOf(field[1]) >= 0 ? " detail-value--nowrap" : "";
      return '<div class="detail-row"><span>' + field[1] + '</span><strong class="detail-value' + nowrap + '">' + value + "</strong></div>";
    }).join("");
    var host = document.getElementById("api-detail-modal-host");
    if (!host) {
      host = document.createElement("div");
      host.id = "api-detail-modal-host";
      document.body.appendChild(host);
    }
    host.innerHTML = '<div class="modal fade" id="api-detail-modal" tabindex="-1" aria-labelledby="api-detail-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered modal-dialog-scrollable resource-detail-modal"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-6" id="api-detail-title">' + title + '</h2><button type="button" class="btn-close" data-modal-close aria-label="Close"></button></div><div class="modal-body"><div class="resource-details-grid">' + rows + '</div>' + (resource === "courts" ? courtMediaGalleryMarkup(item.media) : "") + '</div><div class="modal-footer"><button type="button" class="btn btn-outline-secondary" data-modal-close>Close</button></div></div></div></div>';
    var modal = document.getElementById("api-detail-modal");
    showManagedModal(modal, host);
  }
  function routeLink(id) { return "#/" + id; }
  function navMarkup(items, active) {
    return items.map(function (item) {
      return '<a class="side-link ' + (active === item[0] ? "active" : "") + '" href="' + routeLink(item[0]) + '"><i class="bi ' + item[2] + '"></i><span>' + item[1] + "</span></a>";
    }).join("");
  }
  function renderLogin() {
    document.title = "Sign in | Sports Court Booking";
    var isApiMode = true;
    document.getElementById("app").innerHTML =
      '<main class="login-page"><section class="login-art">' +
      '<div class="login-brand brand p-0"><span class="brand-mark"><i class="bi bi-trophy"></i></span><span>Courtbook<small>Sports Court Booking</small></span></div>' +
      '<div class="login-message"><p class="eyebrow">Management workspace</p><h1>Run your courts.<br>Keep the game moving.</h1><p>Manage venues, schedules, reservations, and check-ins.</p></div>' +
      '<div class="login-art-foot">Sports Court Booking | Management</div></section>' +
      '<section class="login-form-side"><form class="login-card" id="login-form" novalidate><p class="eyebrow">Welcome back</p><h2>Sign in to your account</h2><p>Access your management workspace.</p>' +
      '<div class="login-mode-note" role="status">Sign in with your account. Your role opens the matching workspace.</div>' +
      '<label class="form-label" for="login-email">Email address</label><input class="form-control" id="login-email" type="email" autocomplete="username" value="' + esc(loginEmailValue) + '" placeholder="name@example.com" ' + (isApiMode ? "required" : "") + '>' +
      '<label class="form-label" for="login-password">Password</label><input class="form-control" id="login-password" type="password" autocomplete="current-password" ' + (isApiMode ? "required" : "") + ' placeholder="' + (isApiMode ? "Enter your password" : "Optional in Demo Mode") + '">' +
      '<button class="btn btn-success w-100" type="submit" data-login-submit>' + (isApiMode ? 'Sign in' : 'Open workspace') + ' <i class="bi bi-arrow-right ms-1"></i></button>' +
      (authMessage ? '<div class="alert alert-danger mt-3" role="alert">' + esc(authMessage) + '</div>' : '') +
      '<div class="login-footnote">' + (isApiMode ? 'Your sign-in stays in the live workspace.' : 'Sample data stays separate from your account.') + '</div></form></section></main>';

    document.querySelectorAll("[data-login-mode]").forEach(function (button) {
      button.addEventListener("click", function () {
        loginEmailValue = document.getElementById("login-email").value.trim();
        loginMode = authUtils.normalizeMode(button.dataset.loginMode);
        authMessage = "";
        renderLogin();
      });
    });
    var emailInput = document.getElementById("login-email");
    emailInput.addEventListener("input", function () { loginEmailValue = emailInput.value; });
    var workspaceInput = document.getElementById("login-workspace");
    if (workspaceInput) workspaceInput.addEventListener("change", function () { loginWorkspace = workspaceInput.value; });
    document.getElementById("login-form").addEventListener("submit", function (event) {
      event.preventDefault();
      var email = emailInput.value.trim();
      var password = document.getElementById("login-password").value;
      var plan = authUtils.loginPlan(loginMode, loginWorkspace, email, password);
      if (!plan.valid) {
        authMessage = plan.message;
        renderLogin();
        return;
      }
      authMessage = "";
      if (plan.mode === "demo") {
        clearSession();
        demoRole = plan.role;
        try { window.sessionStorage.setItem("managementDemoRole", demoRole); } catch (error) { /* storage may be unavailable */ }
        dataMode = "demo";
        loginEmailValue = "";
        location.hash = "#" + homeRouteForRole(demoRole);
        return;
      }

      clearSession();
      dataMode = "api";
      var button = document.querySelector("[data-login-submit]");
      if (button) { button.disabled = true; button.textContent = "Signing in..."; }
      window.CourtApi.login(email, password).then(function (result) {
        if (!result || !result.access_token) throw new Error("The Auth Service did not return an access token.");
        window.CourtApi.setAccessToken(result.access_token, result.user, result.expires_in);
        return window.CourtApi.get("/api/v1/users/me");
      }).then(function (user) {
        var role = String(user && user.role || "").toUpperCase();
        var route = authUtils.homeRouteForRole(role);
        if (!route) throw new Error("This Management Web is available to OWNER and ADMIN accounts only.");
        authUser = user;
        demoRole = "";
        dataMode = "api";
        authMessage = "";
        loginEmailValue = "";
        location.hash = "#" + route;
      }).catch(function (error) {
        window.CourtApi.clearAccessToken();
        authUser = null;
        demoRole = "";
        if (error.status === 401) authMessage = "Email or password is incorrect, or the account is inactive.";
        else if (error.status === 0) authMessage = "Could not connect. Check your connection and try again.";
        else if (error.status === 502 || error.status === 503) authMessage = "Sign-in is temporarily unavailable. Please try again.";
        else authMessage = error.message || "Could not sign in.";
        renderLogin();
      });
    });
  }
  function renderShell(content, admin, active) {
    var nav = admin ? adminNav : ownerNav;
    var name = authUser ? (authUser.full_name || authUser.email || (admin ? "Administrator" : "Court Owner")) : (demoRole === "ADMIN" ? "Demo Administrator" : "Demo Owner");
    var email = authUser && authUser.email ? authUser.email : (demoRole ? "Demo account" : "");
    var initials = name.split(/\s+/).map(function (part) { return part.charAt(0); }).join("").slice(0, 2).toUpperCase();
    document.title = info[active][1] + " | Courtbook";
    document.getElementById("app").innerHTML =
      '<div class="app-shell"><aside class="sidebar" id="sidebar"><a class="brand text-decoration-none" href="' + routeLink(admin ? "admin-dashboard" : "dashboard") + '">' +
      '<span class="brand-mark"><i class="bi bi-trophy"></i></span><span>Courtbook<small>Management</small></span></a><div class="side-label">' +
      (admin ? "Administration" : "Operations") + '</div><nav class="side-nav">' + navMarkup(nav, active) + '</nav><div class="side-spacer"></div>' +
      '<a class="side-link side-logout" href="#/login" data-logout><i class="bi bi-box-arrow-left"></i><span>Sign out</span></a></aside><button class="mobile-backdrop" id="mobile-backdrop" aria-label="Close navigation"></button>' +
      '<div class="main-column"><header class="topbar"><button class="icon-button mobile-menu" id="menu-toggle" aria-label="Open navigation"><i class="bi bi-list"></i></button>' +
      '<div class="top-user"><span class="avatar">' + esc(initials) + '</span><div><strong>' + esc(name) + "</strong><small>" +
      esc(authUser ? (authUser.role + " account") : (admin ? "Demo Administrator" : "Demo Owner account")) + '</small></div></header><main class="page-content">' + content +
      '<footer class="page-footer">Sports Court Booking · Management workspace</footer></main></div></div>';
    if (previewMode) {
      document.querySelectorAll("[data-crud-delete], [data-court-status-resource], [data-booking-complete], [data-admin-user-status], [data-scanner-start], [data-scanner-stop], [data-owner-qr-submit], [data-demo-qr-submit], [data-confirm-action]").forEach(function (control) {
        control.disabled = true;
        control.title = "Disabled in UI Preview";
      });
      document.querySelectorAll("[data-crud-form] button[type=submit], [data-revenue-form] button[type=submit]").forEach(function (control) {
        control.disabled = true;
        control.title = "Preview only — changes are not saved";
      });
    }
    document.getElementById("menu-toggle").addEventListener("click", function () { toggleMenu(true); });
    document.getElementById("mobile-backdrop").addEventListener("click", function () { toggleMenu(false); });
    var logout = document.querySelector("[data-logout]");
    if (logout) logout.addEventListener("click", function (event) {
      event.preventDefault();
      if (previewMode) { toast("UI Preview only. Use the role switch to explore another workspace."); return; }
      function finishLogout() {
        clearSession();
        dataMode = "api";
        loginMode = "api";
        authMessage = "";
        location.hash = "#/login";
      }
      if (currentRoute() === "qr-checkin" && (qrScanner || scannerInstance || scannerStarting)) {
        stopQrScanner().then(function (stopped) {
          if (stopped) finishLogout();
          else toast("Camera cleanup failed. Stop the camera before signing out.");
        });
      } else finishLogout();
    });
  }
  function toggleMenu(open) {
    document.getElementById("sidebar").classList.toggle("open", open);
    document.getElementById("mobile-backdrop").classList.toggle("open", open);
  }
  function heading(active, action) {
    var item = info[active];
    var title = active === "dashboard" && authUser && authUser.full_name ? "Welcome back, " + authUser.full_name : item[1];
    var headingClass = active === "owner-bookings" ? " page-heading--bookings" : "";
    return '<div class="page-heading' + headingClass + '"><div><p class="eyebrow">' + item[0] + "</p><h1>" + esc(title) + "</h1><p>" + item[2] + "</p></div>" + (action || "") + "</div>";
  }
  function actionButton(label, icon, message, outline) {
    return '<button class="btn ' + (outline ? "btn-outline-secondary" : "btn-success") + '" data-toast="' + message + '"><i class="bi ' + icon + ' me-1"></i><span class="desktop-button-text">' + label + "</span></button>";
  }
  function stats(type, values, live, unavailable) {
    var set = statSets[type] || statSets.dashboard;
    var gridClass = "stat-grid" + (type === "admin-dashboard" ? " admin-overview-grid" : "");
    var ownerDemo = live && dataMode === "demo" && ["dashboard", "venues", "schedule"].indexOf(currentRoute()) >= 0;
    return '<div class="' + gridClass + '">' + values.map(function (value, i) {
      var unavailableNote = Array.isArray(unavailable) ? unavailable[i] : (unavailable ? "Not available yet" : "");
      var note = unavailableNote || (ownerDemo || dataMode === "demo" ? "Demo data" : (live ? "Current catalogue" : "Demo data"));
      var highlighted = (type === "admin-dashboard" && i === 5) || (type === "admin-dashboard-demo" && i === 3);
      return '<article class="stat-card ' + (highlighted ? "admin-highlight" : "") + '"><div class="stat-top"><span>' +
        esc(set[i][1]) + '</span><span class="stat-icon"><i class="bi ' + set[i][0] + '"></i></span></div><div class="stat-value">' + esc(value) +
        '</div><div class="stat-note">' + esc(note) + '</div></article>';
    }).join("") + "</div>";
  }
  function demoAccountStats() {
    var accounts = data.people;
    return [
      accounts.length,
      accounts.filter(function (row) { return row[3] === "User"; }).length,
      accounts.filter(function (row) { return row[3] === "Court Owner"; }).length,
      accounts.filter(function (row) { return row[5] === "Pending"; }).length
    ];
  }
  function demoBookingStats() {
    var bookings = data.adminBookings;
    var amount = bookings.reduce(function (total, row) {
      return total + Number(String(row[5]).replace(/[^0-9]/g, ""));
    }, 0);
    return [bookings.length, amount.toLocaleString("en-US") + " VND", bookings.filter(function (row) { return row[6] === "Checked in"; }).length, bookings.filter(function (row) { return row[6] === "Pending"; }).length];
  }
  function badge(status) {
    var value = String(status).toLowerCase(), style = "neutral";
    if (["confirmed", "checked in", "completed", "active", "open", "verified"].indexOf(value) >= 0) style = "";
    if (["pending", "review", "manual"].indexOf(value) >= 0) style = "warning";
    if (["cancelled", "inactive", "suspended"].indexOf(value) >= 0) style = "danger";
    return '<span class="badge-soft ' + style + '">' + esc(status) + "</span>";
  }
  function table(headers, rows) {
    var header = headers.map(function (value) { return "<th>" + value + "</th>"; }).join("");
    var body = rows.map(function (row) {
      return "<tr>" + row.map(function (cell, index) {
        return index === row.length - 1 ? "<td>" + badge(cell) + "</td>" : '<td class="' + (index === 0 ? "table-primary-text" : "") + '">' + esc(cell) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return '<div class="table-wrap"><table class="table"><thead><tr>' + header + "</tr></thead><tbody>" + body + "</tbody></table></div>";
  }
  function panel(title, body, subtitle, action, extraClass) {
    return '<section class="panel-card' + (extraClass ? " " + extraClass : "") + '"><div class="panel-head"><div><h2>' + title + "</h2>" + (subtitle ? "<p>" + subtitle + "</p>" : "") + "</div>" + (action || "") + "</div>" + body + "</section>";
  }
  function bookingRows(admin) { return admin ? data.adminBookings : data.ownerBookings; }
  function dashboard(active) {
    var resources = currentResources(active !== "admin-dashboard" || dataMode === "demo");
    var sports = resources.sports;
    var venues = resources.venues;
    var courts = resources.courts;
    var slots = resources.slots;
    if (active === "admin-dashboard") {
      var activeSlots = slots.status === "loaded" ? slots.data.filter(isAvailableSlot).length : "?";
      var accountStats = dataMode === "demo" ? demoAccountStats() : [];
      var bookingStats = dataMode === "demo" ? demoBookingStats() : [];
      var overview = adminOverviewState.data;
      var dashboardValues = dataMode === "demo"
        ? [accountStats[0], accountStats[2], bookingStats[0], bookingStats[1]]
        : overview ? [overview.accounts, overview.owners, overview.venues, overview.courts, overview.bookings, formatPaymentTotal(overview.successfulRevenue)]
          : ["—", "—", "—", "—", "—", "—"];
      var dashboardNotes = dataMode === "demo" ? false : Array(6).fill(adminOverviewState.status === "loading" || adminOverviewState.status === "idle" ? "Loading live services" : (adminOverviewState.status === "error" ? "Unavailable" : "Live service data"));
      var catalogueSummaryBody;
      if (dataMode === "demo") {
        catalogueSummaryBody = '<div class="panel-body"><p class="mb-2">Sports: ' + sports.data.length + '</p><p class="mb-2">Venues: ' + venues.data.length + '</p><p class="mb-2">Courts: ' + courts.data.length + '</p><p class="mb-0">Active time slots: ' + activeSlots + '</p></div>';
      } else if (adminCatalogueSummary.status === "loading" || adminCatalogueSummary.status === "idle") {
        catalogueSummaryBody = '<div class="panel-body text-secondary" role="status">Loading catalogue summary...</div>';
      } else if (adminCatalogueSummary.status === "error") {
        catalogueSummaryBody = '<div class="panel-body"><div class="alert alert-warning mb-0" role="status">Catalogue totals are unavailable. ' + esc(adminCatalogueSummary.error) + '</div></div>';
      } else {
        var summary = adminCatalogueSummary.data;
        catalogueSummaryBody = '<div class="panel-body"><p class="mb-2">Sports: ' + summary.sports.total + ' (' + summary.sports.active + ' active)</p><p class="mb-2">Venues: ' + summary.venues.total + ' (' + summary.venues.active + ' active)</p><p class="mb-2">Courts: ' + summary.courts.total + ' (' + summary.courts.active + ' active)</p><p class="mb-0">Slots on ' + apiDate(currentScheduleDate()) + ': ' + summary.time_slots.total + ' listed, ' + summary.time_slots.active + ' available</p><small class="text-secondary">Slot counts cover active venues and courts only.</small></div>';
      }
      return heading(active, '<button class="btn btn-outline-secondary" data-court-refresh><i class="bi bi-arrow-clockwise me-1"></i>Refresh</button>') +
        (dataMode === "demo" ? demoNotice("Dashboard figures are sample data. The catalogue below reflects the selected data source.") : adminOverviewState.status === "error" ? '<div class="alert alert-warning" role="alert">System totals are unavailable: ' + esc(adminOverviewState.error) + ' <button class="btn btn-sm btn-outline-secondary ms-2" type="button" data-admin-overview-retry>Retry</button></div>' : '<p class="text-secondary small">Account and booking totals come from Auth, Court, Booking and Payment APIs. Revenue includes Payment records marked SUCCESS.</p>') +
        stats(dataMode === "demo" ? "admin-dashboard-demo" : "admin-dashboard", dashboardValues, false, dashboardNotes) +
        (dataMode === "demo" ? '<p class="text-secondary small">Sample totals: ' + accountStats[1] + ' users, ' + accountStats[3] + ' owners pending review, ' + bookingStats[2] + ' checked-in bookings, ' + bookingStats[3] + ' pending bookings.</p>' : "") +
        (anyAdminDataError(resources) ? resourceError("catalogue information", "One or more lists could not be loaded.") : "") +
        '<div class="content-grid">' + panel("Court catalogue", catalogueSummaryBody, dataMode === "demo" ? "Demo catalogue" : "Current catalogue") +
        '</div><div class="mt-3 d-flex gap-2"><a class="btn btn-outline-secondary btn-sm" href="#/admin-venues">Open venue registry</a><a class="btn btn-outline-secondary btn-sm" href="#/admin-bookings">Open bookings</a></div>';
    }
    var activeSlots = slots.status === "loaded" ? slots.data.filter(isAvailableSlot).length : "?";
    var values = [
      sports.status === "loaded" ? sports.data.length : "?",
      venues.status === "loaded" ? venues.data.length : "?",
      courts.status === "loaded" ? courts.data.length : "?",
      activeSlots
    ];
    var venueBody;
    if (venues.status === "loading" || venues.status === "idle") venueBody = '<div class="panel-body">Loading venue data...</div>';
    else if (venues.status === "error") venueBody = '<div class="panel-body">' + resourceError("venues", venues.error) + "</div>";
    else if (!venues.data.length) venueBody = '<div class="panel-body text-secondary">No venues found.</div>';
    else {
      venueBody = '<div class="table-wrap"><table class="table"><thead><tr><th>Venue</th><th>Address</th><th>Courts</th><th>Status</th><th></th></tr></thead><tbody>' +
        venues.data.slice(0, 6).map(function (venue) {
          var linkedCourts = courts.status === "loaded" ? courts.data.filter(function (court) { return court.venue_id === venue.id; }).length : "?";
          return '<tr><td class="table-primary-text">' + esc(venue.name) + '</td><td>' + esc(venue.address) + '</td><td>' + esc(linkedCourts) + '</td><td>' + courtStatus(venue.is_active) + '</td><td>' + detailButton("venues", venue.id) + '</td></tr>';
        }).join("") + '</tbody></table></div>';
    }
    var anyError = Object.keys(resources).some(function (key) { return resources[key].status === "error"; });
    var gatewayError = anyError && Object.keys(resources).some(function (key) { return resources[key].status === "error" && /failed to fetch|networkerror|connection refused|load failed/i.test(resources[key].error); });
    return heading(active, '<button class="btn btn-outline-secondary" data-court-refresh><i class="bi bi-arrow-clockwise me-1"></i>Refresh</button>') +
      stats("court-overview", values, true) +
      '<p class="text-secondary small">' + (dataMode === "demo" ? "Sample counts are for preview only. Active slots are sample schedule entries." : "Slot counts show availability for today on active venues and courts. Court Service remains authoritative for holds and bookings.") + '</p>' +
      (anyError ? (gatewayError ? resourceError("catalogue information", "Could not load the latest information.") : resourceError("catalogue information", "One or more lists could not be loaded.")) : "") +
      '<div class="content-grid">' + panel("Venue catalogue", venueBody, dataMode === "demo" ? "Demo data" : "Your venues") +
      panel("Court data", '<div class="panel-body"><p class="mb-2">Sports: ' + (sports.status === "loaded" ? sports.data.length : "?") + '</p><p class="mb-2">Venues: ' + (venues.status === "loaded" ? venues.data.length : "?") + '</p><p class="mb-2">Courts: ' + (courts.status === "loaded" ? courts.data.length : "?") + '</p><p class="mb-0">Active time slots: ' + activeSlots + '</p></div>', "Sports, venues, courts, and schedules") +
      '</div><div class="mt-3 d-flex gap-2"><a class="btn btn-outline-secondary btn-sm" href="#/venues">Open venues and courts</a><a class="btn btn-outline-secondary btn-sm" href="#/schedule">Open schedule</a></div>';
  }
  function anyAdminDataError(resources) {
    return Object.keys(resources).some(function (key) { return resources[key].status === "error"; });
  }
  function bookingPage(active, admin) {
    if (admin) {
      if (dataMode !== "demo") {
        var filters = '<div class="toolbar admin-filter-toolbar admin-booking-filter-toolbar" data-admin-booking-filter-form><label class="visually-hidden" for="admin-booking-q">Search bookings</label><input class="form-control" id="admin-booking-q" data-focus-key="admin-booking-q" type="search" maxlength="100" value="' + esc(adminBookingsFilters.q || "") + '" placeholder="Search booking, customer, venue or court" aria-label="Search bookings"><label class="visually-hidden" for="admin-booking-status">Booking status</label><select class="form-select" id="admin-booking-status" aria-label="Filter by status"><option value="">All statuses</option>' + ["PENDING_PAYMENT", "CONFIRMATION_PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED", "CANCELLED", "EXPIRED"].map(function (status) { return '<option value="' + status + '" ' + (adminBookingsFilters.status === status ? "selected" : "") + '>' + status.replace(/_/g, " ") + '</option>'; }).join("") + '</select>' + calendarPickerMarkup("admin-bookings-from", "Booking date from", adminBookingsFilters.date_from, { emptyLabel: "Date from" }) + calendarPickerMarkup("admin-bookings-to", "Booking date to", adminBookingsFilters.date_to, { emptyLabel: "Date to" }) + '<button class="btn btn-outline-secondary" type="button" data-admin-filter-clear="bookings">Reset</button></div>';
        var content = adminListState(adminBookingsState);
        if (adminBookingsState.status === "loaded" && adminBookingsState.data.items.length) {
          var rows = adminBookingsState.data.items.map(function (booking) {
            var slots = Array.isArray(booking.slots) ? booking.slots : [];
            var dateLabel = slots.length ? apiDate(slots[0].slot_date) : apiDate(booking.start_time);
            var timeLabel = slots.length ? slots.map(function (slot) { return '<div class="text-nowrap">' + apiTime(slot.start_time) + ' - ' + apiTime(slot.end_time) + '</div>'; }).join("") : apiTime(booking.start_time) + ' - ' + apiTime(booking.end_time);
            var customer = booking.customer_id ? adminBookingCustomers[String(booking.customer_id)] : null;
            var customerName = booking.guest_name || (customer && customer.full_name) || (booking.customer_id ? "Customer name unavailable" : "Guest");
            var customerPhone = booking.guest_phone || (customer && customer.phone) || "";
            var courtName = courtDisplayName(booking);
            return '<tr><td class="table-primary-text" title="#' + esc(booking.id) + '">' + esc(booking.booking_code || booking.id) + '</td><td>' + esc(customerName) + (customerPhone ? '<small class="d-block text-secondary">' + esc(customerPhone) + '</small>' : '') + '</td><td title="' + esc(ownerVenueName(booking.venue_id)) + '">' + esc(ownerVenueName(booking.venue_id)) + '</td><td title="' + esc(courtName) + '">' + esc(courtName) + '</td><td class="text-nowrap">' + dateLabel + '</td><td>' + timeLabel + '</td><td>' + statusBadge(booking.status) + '</td><td class="text-nowrap">' + esc(formatBookingAmount(Number(booking.total_amount))) + '</td><td class="table-actions"><button class="btn btn-sm btn-outline-secondary" type="button" data-admin-booking-detail="' + esc(booking.id) + '">Details</button></td></tr>';
          }).join("");
          content = '<div class="table-wrap"><table class="table admin-data-table"><thead><tr><th>Booking</th><th>Customer / Guest</th><th>Venue</th><th>Court</th><th>Date</th><th>Selected times</th><th>Status</th><th>Amount</th><th></th></tr></thead><tbody>' + rows + '</tbody></table></div>' + adminPagination("bookings", adminBookingsState.data);
        }
        return heading(active) + panel("Bookings", filters + content, "System-wide booking records · read-only");
      }
      var adminRows = bookingRows(true);
      return heading(active, actionButton("Export bookings", "bi-download", "Sample booking list exported.", true)) + demoNotice("Sample bookings are shown for preview only.") +
        stats("admin-bookings", demoBookingStats()) + panel("All bookings", '<div class="toolbar admin-filter-toolbar" data-filter-toolbar><input class="form-control" type="search" data-table-search data-admin-search placeholder="Search booking, customer or venue" aria-label="Search bookings"><select class="form-select" data-status-filter aria-label="Filter booking status"><option value="">All statuses</option><option>Confirmed</option><option>Checked in</option><option>Pending</option><option>Completed</option><option>Cancelled</option></select><button class="btn btn-outline-secondary" type="button" data-filter-reset>Reset filters</button></div>' + table(["Booking ID", "Customer", "Venue", "Court", "Start time", "Amount", "Status"], adminRows) + '<div class="table-foot" data-filter-count>Showing ' + adminRows.length + ' records</div>', "Admin sample screen; search and status filters affect only these fictional rows");
    }
    if (dataMode !== "demo") {
      var apiToolbar = '<form class="toolbar booking-filter-toolbar owner-booking-filter-form" data-owner-booking-filter-form><label class="visually-hidden" for="owner-booking-search">Search bookings</label><input id="owner-booking-search" class="form-control" type="search" data-booking-search value="' + esc(bookingSearch) + '" placeholder="Search booking code, guest or ID" aria-label="Search booking details"><select class="form-select" data-booking-status aria-label="Filter by booking status"><option value="">All statuses</option>' + ["PENDING_PAYMENT", "CONFIRMATION_PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED", "CANCELLED", "EXPIRED"].map(function (status) { return '<option value="' + status + '" ' + (bookingStatus === status ? "selected" : "") + '>' + status.replace(/_/g, " ") + '</option>'; }).join("") + '</select>' + calendarPickerMarkup("owner-booking-from", "Date from", bookingDateFrom, { emptyLabel: "Date from" }) + calendarPickerMarkup("owner-booking-to", "Date to", bookingDateTo, { emptyLabel: "Date to" }) + '<button class="btn btn-outline-secondary" type="button" data-booking-clear>Clear filters</button></form>';
      var bookingRefreshAction = '<button class="btn btn-outline-secondary" type="button" data-booking-retry ' + (ownerBookingsState.status === "loading" ? "disabled" : "") + '><i class="bi bi-arrow-clockwise me-1"></i>Refresh</button>';
      var apiContent = "";
      if (ownerBookingsState.status === "idle" || ownerBookingsState.status === "loading") {
        apiContent = '<div class="panel-body text-secondary" role="status">Loading bookings...</div>';
      } else if (ownerBookingsState.status === "error") {
        apiContent = '<div class="panel-body"><div class="alert alert-danger mb-0" role="alert">' + esc(ownerBookingErrorMessage(ownerBookingsState.error)) + ' <button class="btn btn-sm btn-outline-danger ms-2" type="button" data-booking-retry>Retry</button></div></div>';
      } else {
        var apiBookings = filteredOwnerBookings();
        if (!apiBookings.length) {
          apiContent = '<div class="panel-body text-secondary" role="status">' + (ownerBookingsState.data.length ? "No bookings match your search." : "No bookings are available for your venues.") + '</div>';
        } else apiContent = '<div class="table-wrap booking-list-table-wrap"><table class="table booking-list-table"><thead><tr><th>Booking ID</th><th>Customer / Guest</th><th>Venue</th><th>Court</th><th>Date</th><th>Time</th><th>Total amount</th><th>Payment</th><th>Booking status</th><th>Actions</th></tr></thead><tbody id="owner-booking-rows" aria-live="polite">' + ownerBookingRowsMarkup(apiBookings) + '</tbody></table></div><div class="table-foot" data-booking-count>Showing ' + apiBookings.length + ' loaded bookings</div>' + (ownerBookingsState.hasMore ? '<div class="panel-body text-center"><button class="btn btn-outline-secondary" type="button" data-booking-load-more>Load more bookings</button></div>' : '');
      }
      var walkInAction = '<button class="btn btn-success" type="button" data-walkin-open ' + (walkInSubmitting ? "disabled" : "") + '><i class="bi bi-plus-lg me-1"></i>Add Walk-in Booking</button>';
      var walkInModal = walkInModalOpen ? '<div class="modal fade show d-block" role="dialog" aria-modal="true" aria-labelledby="walkin-modal-title" tabindex="-1" data-walkin-modal><div class="modal-dialog modal-dialog-centered modal-dialog-scrollable modal-lg"><div class="modal-content"><div class="modal-header"><div><p class="eyebrow mb-1">Owner booking</p><h2 class="modal-title fs-6" id="walkin-modal-title">Add Walk-in Booking</h2></div><button type="button" class="btn-close" data-walkin-close aria-label="Close"></button></div><div class="modal-body">' + walkInFormMarkup() + '</div></div></div></div><div class="modal-backdrop fade show" data-walkin-backdrop></div>' : "";
      return heading(active, '<div class="page-heading-actions">' + walkInAction + bookingRefreshAction + '</div>') + bookingModeNotice() + overdueOwnerBookingsPanel() + panel("Owner bookings", apiToolbar + apiContent, "Search, filter, review payments and manage reservations for your venues.", "", "calendar-panel-card") + walkInModal;
    }
    var filtered = filteredDemoBookings();
    var body = '<div class="toolbar booking-filter-toolbar"><input class="form-control" type="search" data-booking-search value="' + esc(bookingSearch) + '" placeholder="Search booking ID or customer" aria-label="Search booking ID or customer">' +
      calendarPickerMarkup("booking-filter", "Filter booking date", bookingDate) + '<select class="form-select" data-booking-status aria-label="Filter booking status"><option value="">All statuses</option>' +
      ["PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED", "CANCELLED", "EXPIRED"].map(function (status) { return '<option value="' + status + '" ' + (bookingStatus === status ? "selected" : "") + '>' + status + '</option>'; }).join("") +
      '</select><button class="btn btn-outline-secondary" data-booking-clear>Clear filters</button></div><div class="table-wrap booking-list-table-wrap"><table class="table booking-list-table"><thead><tr><th>Booking ID</th><th>Customer</th><th>Venue</th><th>Court</th><th>Date</th><th>Time</th><th>Total Amount</th><th>Status</th><th>Actions</th></tr></thead><tbody id="owner-booking-rows" aria-live="polite">' +
      bookingRowsMarkup(filtered) + '</tbody></table></div><div class="table-foot" data-booking-count>Showing ' + filtered.length + ' of ' + demoBookings.length + ' Demo bookings - newest first</div>';
    return heading(active) + bookingModeNotice() + demoNotice("Sample booking information is fictional and remains in browser memory only.") + panel("Owner bookings", body, "Filter bookings and open a booking for details", "", "calendar-panel-card");
  }
  function filteredDemoBookings() {
    var query = bookingSearch.trim().toLowerCase();
    return demoBookings.slice().sort(function (a, b) { return b.created_at.localeCompare(a.created_at); }).filter(function (booking) {
      return (!query || booking.id.toLowerCase().indexOf(query) >= 0 || booking.customer.name.toLowerCase().indexOf(query) >= 0) &&
        (!bookingDate || booking.date === bookingDate) && (!bookingStatus || booking.status === bookingStatus);
    });
  }
  function loadOwnerBookings(loadMore) {
    if (dataMode === "demo" || !authUser || authUser.role !== "OWNER") return Promise.resolve([]);
    loadOwnerOverdueBookings();
    var append = loadMore === true;
    var requestId = ++ownerBookingsRequestId;
    var offset = append ? ownerBookingsState.data.length : 0;
    ownerBookingsState = { status: "loading", data: append ? ownerBookingsState.data : [], error: "", hasMore: append && ownerBookingsState.hasMore };
    render();
    return window.OwnerBookingsApi.list({ offset: offset, limit: ownerBookingPageSize, q: bookingSearch, status: bookingStatus, date_from: bookingDateFrom, date_to: bookingDateTo }).then(function (bookings) {
      if (!Array.isArray(bookings)) throw new Error("The booking list could not be read.");
      if (requestId !== ownerBookingsRequestId) return [];
      ownerBookingsState = { status: "loaded", data: append ? ownerBookingsState.data.concat(bookings) : bookings, error: "", hasMore: bookings.length === ownerBookingPageSize };
      bookings.forEach(function (booking) { ownerBookingPayments[String(booking.id)] = { status: "loading", payment: null }; });
      render();
      loadOwnerBookingPaymentStatuses(bookings, requestId);
      return ownerBookingsState.data;
    }).catch(function (error) {
      if (requestId === ownerBookingsRequestId) {
        ownerBookingsState = { status: "error", data: ownerBookingsState.data, error: error, hasMore: ownerBookingsState.hasMore };
        render();
      }
      return [];
    });
  }

  function loadOwnerOverdueBookings() {
    if (dataMode === "demo" || !authUser || authUser.role !== "OWNER") return Promise.resolve([]);
    ownerOverdueState = { status: "loading", data: ownerOverdueState.data, error: "" };
    return window.OwnerBookingsApi.overdue().then(function (items) {
      if (!Array.isArray(items)) throw new Error("The overdue booking list could not be read.");
      ownerOverdueState = { status: "loaded", data: items, error: "" };
      if (currentRoute() === "owner-bookings") render();
      return items;
    }).catch(function (error) {
      ownerOverdueState = { status: "error", data: [], error: error };
      if (currentRoute() === "owner-bookings") render();
      return [];
    });
  }

  function overdueOwnerBookingsPanel() {
    var body;
    if (ownerOverdueState.status === "idle" || ownerOverdueState.status === "loading") {
      body = '<div class="panel-body text-secondary" role="status">Checking for bookings awaiting completion…</div>';
    } else if (ownerOverdueState.status === "error") {
      body = '<div class="panel-body"><div class="alert alert-danger mb-0" role="alert">Could not load overdue bookings. <button class="btn btn-sm btn-outline-danger ms-2" type="button" data-overdue-retry>Retry</button></div></div>';
    } else if (!ownerOverdueState.data.length) {
      body = '<div class="panel-body text-secondary" role="status">No bookings are awaiting completion.</div>';
    } else {
      var rows = ownerOverdueState.data.map(function (item) {
        var booking = item.booking || {};
        var customer = booking.guest_name || booking.customer_name || "Customer";
        var slots = Array.isArray(booking.slots) ? booking.slots.filter(function (slot) { return slot.status === "CONFIRMED"; }) : [];

        var timing = slots.length
          ? slots.map(function (slot) {
            return '<div class="text-nowrap">' +
              apiDate(slot.slot_date) + ' · ' +
              bookingApiTime(slot.start_time) + '–' +
              bookingApiTime(slot.end_time) +
              '</div>';
          }).join("")
          : '<div>' +
          bookingApiDate(booking.start_time) + ' · ' +
          bookingApiTime(booking.start_time) + '–' +
          bookingApiTime(booking.end_time) +
          '</div>';

        var elapsed = Math.max(0, Number(item.overdue_minutes) || 0);
        var duration = elapsed >= 60 ? Math.floor(elapsed / 60) + 'h ' + (elapsed % 60) + 'm' : elapsed + 'm';
        var complete = booking.status === "CHECKED_IN"
          ? '<button class="btn btn-sm btn-outline-success" type="button" data-overdue-complete="' + esc(booking.id) + '">Mark completed</button>' : '';
        return '<tr><td>' + esc(booking.booking_code || booking.id) + '</td><td>' + esc(customer) + '<div class="small text-secondary">' + esc(booking.guest_phone || booking.customer_phone || "") + '</div></td><td>' + esc(ownerVenueName(booking.venue_id)) + '</td><td>' + esc(courtDisplayName(booking)) + '</td><td>' + timing + '</td><td>' + statusBadge(item.payment_status) + '</td><td>' + statusBadge(item.check_in_status) + '</td><td>' + statusBadge(booking.status) + '</td><td class="text-nowrap">' + esc(duration) + '</td><td class="table-actions"><div class="table-action-group"><button class="btn btn-sm btn-outline-secondary" type="button" data-overdue-detail="' + esc(booking.id) + '">Details</button><button class="btn btn-sm btn-outline-warning" type="button" data-overdue-issue="' + esc(booking.id) + '">Report issue</button>' + complete + '</div></td></tr>';
      }).join("");
      body = '<div class="table-wrap"><table class="table owner-overdue-table"><thead><tr><th>Booking</th><th>Customer</th><th>Venue</th><th>Court</th><th>Reserved time</th><th>Payment</th><th>Check-in</th><th>Status</th><th>Overdue</th><th>Actions</th></tr></thead><tbody id="owner-overdue-rows">' + rows + '</tbody></table></div>';
    }
    return panel("Awaiting completion", body, "A reminder appears 15 minutes after the final reserved slot ends.", "", "calendar-panel-card owner-overdue-panel");
  }
  function loadOwnerBookingPaymentStatuses(bookings, requestId) {
    var next = 0;
    var workers = Array.from({ length: Math.min(5, bookings.length) }, function () {
      return (function run() {
        var booking = bookings[next++];
        if (!booking) return Promise.resolve();
        return window.OwnerBookingsApi.payment(booking.id).then(function (payment) {
          ownerBookingPayments[String(booking.id)] = { status: "loaded", payment: payment };
        }).catch(function (error) {
          ownerBookingPayments[String(booking.id)] = error && error.status === 404
            ? { status: "none", payment: null }
            : { status: "error", payment: null };
        }).then(run);
      })();
    });
    return Promise.all(workers).then(function () {
      if (requestId === ownerBookingsRequestId && currentRoute() === "owner-bookings") render();
    });
  }
  function ownerVenueName(venueId) {
    var venue = courtResources.venues.data.find(function (item) { return String(item.id) === String(venueId); });
    return venue ? venue.name : "Venue unavailable";
  }
  function filteredOwnerBookings() {
    var query = bookingSearch.trim().toLowerCase();
    return ownerBookingsState.data.filter(function (booking) {
      var text = [booking.id, booking.booking_code, booking.customer_id, booking.customer_name, booking.customer_phone, booking.guest_name, booking.guest_phone, booking.venue_id, booking.court_id, booking.slot_id, booking.court_name].join(" ").toLowerCase();
      return !query || text.indexOf(query) >= 0;
    });
  }
  function ownerBookingRowsMarkup(bookings) {
    if (!bookings.length) return '<tr><td colspan="10" class="text-secondary">No bookings match this search.</td></tr>';
    return bookings.map(function (booking) {
      var slots = Array.isArray(booking.slots) ? booking.slots : [];

      var dateLabel = slots.length
        ? apiDate(slots[0].slot_date)
        : bookingApiDate(booking.start_time);

      var timeLabel = slots.length
        ? slots.map(function (slot) {
          return '<div class="text-nowrap">' +
            bookingApiTime(slot.start_time) + ' - ' +
            bookingApiTime(slot.end_time) +
            '</div>';
        }).join("")
        : bookingApiTime(booking.start_time) + ' - ' +
        bookingApiTime(booking.end_time);

      var completeAction = booking.status === "CHECKED_IN"
        ? '<button class="btn btn-sm btn-outline-success" type="button" data-booking-complete="' + esc(booking.id) + '" ' + (ownerCompletionPending[booking.id] ? "disabled" : "") + '>' + (ownerCompletionPending[booking.id] ? "Completing..." : "Complete") + '</button>'
        : "";
      var customerLabel = booking.customer_id === null || booking.customer_id === undefined
        ? (booking.guest_name || "Guest details unavailable")
        : (booking.customer_name || "Customer name unavailable");
      var customerPhone = booking.guest_phone || booking.customer_phone || "";
      var contactTitle = customerLabel + (customerPhone ? " · " + customerPhone : "");
      var guestLabel = '<div class="booking-contact-cell">' + (booking.customer_id === null || booking.customer_id === undefined ? '<span class="badge-soft neutral">Walk-in</span>' : '') + '<span class="booking-cell-ellipsis" title="' + esc(contactTitle) + '">' + esc(contactTitle || "Contact details unavailable") + '</span></div>';
      var paymentAction = booking.customer_id === null && booking.status === "PENDING_PAYMENT"
        ? '<button class="btn btn-sm btn-outline-primary" type="button" data-record-walkin-payment="' + esc(booking.id) + '">Record payment</button>' : "";
      var qrAction = booking.status === "CONFIRMED"
        ? '<button class="btn btn-sm btn-outline-primary" type="button" data-booking-qr="' + esc(booking.id) + '">Issue QR</button>' : "";
      var cancelAction = booking.status === "CONFIRMED" && booking.paid_at && !booking.checked_in_at
        ? '<button class="btn btn-sm btn-outline-danger" type="button" data-booking-cancel="' + esc(booking.id) + '" ' + (ownerCancellationPending[booking.id] ? "disabled" : "") + '>' + (ownerCancellationPending[booking.id] ? "Cancelling…" : "Cancel") + '</button>' : "";
      var paymentInfo = ownerBookingPayments[String(booking.id)] || { status: "loading" };
      var paymentCell = paymentInfo.status === "loaded" ? statusBadge(paymentInfo.payment.status)
        : paymentInfo.status === "none" ? '<span class="badge-soft neutral">Not paid</span>'
          : paymentInfo.status === "error" ? '<span class="badge-soft neutral" title="Payment status could not be verified">Unavailable</span>'
            : '<span class="text-secondary small">Loading…</span>';
      var venueName = ownerVenueName(booking.venue_id);
      var courtName = courtDisplayName(booking);
      return '<tr><td class="table-primary-text" title="' + esc(booking.booking_code || "Booking " + booking.id) + '"><span class="booking-cell-ellipsis">' + esc(booking.booking_code || "Booking " + booking.id) + '</span></td><td>' + guestLabel + '</td><td title="' + esc(venueName) + '"><span class="booking-cell-ellipsis">' + esc(venueName) + '</span></td><td title="' + esc(courtName) + '"><span class="booking-cell-ellipsis">' + esc(courtName) + '</span></td><td class="text-nowrap">' + dateLabel + '</td><td>' + timeLabel + '</td><td class="text-nowrap">' + esc(formatBookingAmount(Number(booking.total_amount))) + '</td><td>' + paymentCell + '</td><td>' + statusBadge(booking.status) + '</td><td class="table-actions"><div class="table-action-group"><button class="btn btn-sm btn-outline-secondary" type="button" data-booking-detail="' + esc(booking.id) + '">Details</button>' + paymentAction + qrAction + cancelAction + completeAction + '</div></td></tr>';
    }).join("");
  }
  function bookingRowsMarkup(bookings) {
    if (!bookings.length) return '<tr><td colspan="9" class="text-secondary">No bookings match these filters.</td></tr>';
    return bookings.map(function (booking) {
      return '<tr><td class="table-primary-text">' + esc(booking.id) + '</td><td>' + esc(booking.customer.name) + '</td><td>' + esc(booking.venue) + '</td><td>' + esc(booking.court) + '</td><td>' + apiDate(booking.date) + '</td><td>' + esc(booking.start_time + " - " + booking.end_time) + '</td><td>' + esc(formatBookingAmount(booking.total_amount)) + '</td><td>' + statusBadge(booking.status) + '</td><td class="table-actions"><div class="table-action-group"><button class="btn btn-sm btn-outline-secondary" data-booking-detail="' + esc(booking.id) + '">Details</button>' +
        (booking.status === "CHECKED_IN" ? '<button class="btn btn-sm btn-success" data-booking-complete="' + esc(booking.id) + '">Complete Booking</button>' : "") + '</div></td></tr>';
    }).join("");
  }
  function applyBookingFilters() {
    var rows = document.getElementById("owner-booking-rows");
    if (!rows) return;
    bookingSearch = (document.querySelector("[data-booking-search]") || {}).value || "";
    if (dataMode !== "demo") {
      var apiBookings = filteredOwnerBookings();
      rows.innerHTML = ownerBookingRowsMarkup(apiBookings);
      var apiCount = document.querySelector("[data-booking-count]");
      if (apiCount) apiCount.textContent = "Showing " + apiBookings.length + " of " + ownerBookingsState.data.length + " bookings";
      return;
    }
    var bookingDateInput = document.querySelector("[data-booking-date]");
    bookingDate = bookingDateInput ? bookingDateInput.dataset.dateValue || "" : "";
    bookingStatus = (document.querySelector("[data-booking-status]") || {}).value || "";
    var filtered = filteredDemoBookings();
    rows.innerHTML = bookingRowsMarkup(filtered);
    var count = document.querySelector("[data-booking-count]");
    if (count) count.textContent = "Showing " + filtered.length + " of " + demoBookings.length + " Demo bookings - newest first";
  }
  function bookingModeNotice() {
    return dataMode === "demo"
      ? '<div class="alert alert-warning py-2 small" role="status"><strong>Demo:</strong> Sample bookings are shown for preview.</div>'
      : '<div class="alert alert-info py-2 small" role="status">Manage court reservations.</div>';
  }
  function walkInIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return "owner-walkin-" + window.crypto.randomUUID();
    return "owner-walkin-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
  }
  function walkInCourts(venueId) {
    return courtResources.courts.data.filter(function (court) {
      return court.status === "ACTIVE" && String(court.venue_id) === String(venueId);
    });
  }
  function walkInSlotAmount(slot, court) {
    var start = String(slot.start_time || "").slice(0, 5).split(":").map(Number);
    var end = String(slot.end_time || "").slice(0, 5).split(":").map(Number);
    if (start.length !== 2 || end.length !== 2 || !Number.isFinite(Number(court.price_per_hour))) return 0;
    var minutes = end[0] * 60 + end[1] - (start[0] * 60 + start[1]);
    return Math.max(0, Number(court.price_per_hour) * minutes / 60);
  }
  function walkInFormMarkup() {
    if (courtResources.venues.status === "loading" || courtResources.venues.status === "idle") return '<div class="panel-body text-secondary" role="status">Loading your venues and courts…</div>';
    if (courtResources.venues.status === "error" || courtResources.courts.status === "error") return '<div class="panel-body"><div class="alert alert-warning mb-0" role="alert">Court resources are unavailable. Refresh the booking page and try again.</div></div>';
    var venues = courtResources.venues.data.filter(function (venue) { return venue.status === "ACTIVE"; });
    var venueSelect = '<option value="">Choose a managed venue</option>' + venues.map(function (venue) { return '<option value="' + esc(venue.id) + '" ' + (String(venue.id) === String(walkInVenueId) ? "selected" : "") + '>' + esc(venue.name) + '</option>'; }).join("");
    var venueValue = walkInVenueId || "";
    var courts = walkInCourts(venueValue);
    var courtSelect = '<option value="">Choose a court</option>' + courts.map(function (court) { return '<option value="' + esc(court.id) + '" ' + (String(court.id) === String(walkInCourtId) ? "selected" : "") + '>' + esc(court.name) + '</option>'; }).join("");
    var dateValue = walkInDate || scheduleUtils.businessDateTime().slice(0, 10);
    var slots = walkInSlotsState.courtId === String(walkInCourtId) && walkInSlotsState.date === dateValue ? walkInSlotsState.data : [];
    var slotContent = walkInSlotsState.status === "loading" ? '<p class="small text-secondary" role="status">Loading available slots…</p>'
      : walkInSlotsState.status === "error" ? '<div class="alert alert-warning py-2" role="alert">' + esc(walkInSlotsState.error) + ' <button class="btn btn-sm btn-outline-secondary" type="button" data-walkin-retry>Retry</button></div>'
        : !walkInCourtId ? '<p class="small text-secondary">Choose a venue and court to find available slots.</p>'
          : !slots.length ? '<p class="small text-secondary" role="status">No available future slots for this court and date.</p>'
            : '<div class="walkin-slot-list">' + slots.filter(function (slot) { return slot.status === "AVAILABLE" && !scheduleUtils.validateFutureStart(slot); }).map(function (slot) {
              return '<label class="walkin-slot-option"><input class="form-check-input" type="checkbox" data-walkin-slot value="' + esc(slot.id) + '" ' + (walkInSelectedSlotIds.indexOf(Number(slot.id)) >= 0 ? "checked" : "") + '><span>' + esc(String(slot.start_time).slice(0, 5) + "–" + String(slot.end_time).slice(0, 5)) + '</span></label>';
            }).join("") + '</div>';
    var selectedSlots = slots.filter(function (slot) { return walkInSelectedSlotIds.indexOf(Number(slot.id)) >= 0 && slot.status === "AVAILABLE"; });
    var selectedCourt = courts.find(function (court) { return String(court.id) === String(walkInCourtId); });
    var estimate = selectedCourt ? selectedSlots.reduce(function (sum, slot) { return sum + walkInSlotAmount(slot, selectedCourt); }, 0) : 0;
    return '<div class="panel-body"><form data-walkin-form><div class="row g-3"><div class="col-md-4"><label class="form-label" for="walkin-venue">Venue</label><select class="form-select" id="walkin-venue" required>' + venueSelect + '</select></div><div class="col-md-4"><label class="form-label" for="walkin-court">Court</label><select class="form-select" id="walkin-court" required>' + courtSelect + '</select></div><div class="col-md-4"><label class="form-label" for="walkin-date">Date (Vietnam)</label><input class="form-control" id="walkin-date" type="date" min="' + esc(scheduleUtils.businessDateTime().slice(0, 10)) + '" value="' + esc(dateValue) + '" required></div><div class="col-12"><label class="form-label">Available slots</label>' + slotContent + '<div class="small text-secondary mt-2">Selected ' + selectedSlots.length + ' · estimated total ' + esc(formatBookingAmount(estimate)) + '. Final amount is calculated by Court Service.</div></div><div class="col-md-4"><label class="form-label" for="walkin-name">Guest name</label><input class="form-control" id="walkin-name" maxlength="120" value="' + esc(walkInDraft.name) + '" required></div><div class="col-md-4"><label class="form-label" for="walkin-phone">Guest phone</label><input class="form-control" id="walkin-phone" type="tel" minlength="7" maxlength="32" value="' + esc(walkInDraft.phone) + '" required></div><div class="col-md-4"><label class="form-label" for="walkin-email">Guest email (optional)</label><input class="form-control" id="walkin-email" type="email" maxlength="255" value="' + esc(walkInDraft.email) + '"></div><div class="col-md-5"><label class="form-label" for="walkin-payment-method">Payment method</label><select class="form-select" id="walkin-payment-method"><option value="" ' + (!walkInDraft.method ? "selected" : "") + '>Not paid yet</option><option value="CASH" ' + (walkInDraft.method === "CASH" ? "selected" : "") + '>Cash received</option><option value="BANK_TRANSFER" ' + (walkInDraft.method === "BANK_TRANSFER" ? "selected" : "") + '>Bank transfer received</option></select></div><div class="col-md-7 d-flex align-items-end"><label class="form-check small mb-2"><input class="form-check-input" id="walkin-payment-received" type="checkbox" ' + (walkInPaymentReceived ? "checked" : "") + '> I have already received this payment</label></div><div class="col-12"><p class="small text-secondary mb-0">Choosing CASH or BANK_TRANSFER records a real SUCCESS Payment. Do so only after money is received; otherwise leave “Not paid yet”.</p></div><div class="col-12"><button class="btn btn-success" type="submit" ' + (walkInSubmitting || !selectedSlots.length ? "disabled" : "") + '>' + (walkInSubmitting ? "Creating booking…" : "Create walk-in booking") + '</button></div></div></form></div>';
  }
  function loadWalkInSlots() {
    var dateValue = document.getElementById("walkin-date") ? document.getElementById("walkin-date").value : walkInDate;
    walkInDate = dateValue || "";
    if (!walkInCourtId || !dateValue) return Promise.resolve([]);
    walkInSlotsState = { status: "loading", data: [], error: "", courtId: String(walkInCourtId), date: dateValue };
    render();
    return window.CourtApi.get("/api/v1/courts/" + encodeURIComponent(walkInCourtId) + "/slots?date=" + encodeURIComponent(dateValue)).then(function (slots) {
      if (!Array.isArray(slots)) throw new Error("Court returned an unexpected slot list.");
      walkInSlotsState = { status: "loaded", data: slots, error: "", courtId: String(walkInCourtId), date: dateValue };
      walkInSelectedSlotIds = walkInSelectedSlotIds.filter(function (id) { return slots.some(function (slot) { return Number(slot.id) === id && slot.status === "AVAILABLE"; }); });
    }).catch(function () {
      walkInSlotsState = { status: "error", data: [], error: "Could not load slots. Check the selected court and date.", courtId: String(walkInCourtId), date: dateValue };
    }).finally(render);
  }
  function ownerBookingErrorMessage(error) {
    var status = error && error.status;
    if (status === 401) return "Your session expired or you are not signed in. Sign in again.";
    if (status === 403) return "This account does not have Owner permission to view these bookings.";
    if (status === 404) return "Booking was not found or is outside your Owner access.";
    if (status === 409) return "Booking is no longer in a state that allows this action.";
    if (status === 422) return "The booking filters or request are invalid. Check them and try again.";
    if (status === 503 && /ownership/i.test(String(error.detail || ""))) return "Owner booking access is pending server-side venue ownership integration. The Booking Service has not enabled this view yet.";
    if (status === 503) return "Booking information is temporarily unavailable.";
    if (status === 504) return "This request took too long. Try again.";
    if (status === 0) return "Could not connect. Try again in a moment.";
    return "Could not complete this request. Try again.";
  }
  function loadOwnerBookingDetail(bookingId) {
    toast("Loading booking details...");
    return Promise.all([
      window.OwnerBookingsApi.detail(bookingId),
      window.OwnerBookingsApi.payment(bookingId).catch(function (error) { return error && error.status === 404 ? null : { unavailable: true }; })
    ]).then(function (results) {
      bookingDetail(results[0], { payment: results[1] && !results[1].unavailable ? results[1] : null, paymentError: !!(results[1] && results[1].unavailable) });
    }).catch(function (error) {
      toast(ownerBookingErrorMessage(error));
    });
  }
  function completeOwnerBooking(bookingId) {
    if (!authUser || authUser.role !== "OWNER" || ownerCompletionPending[bookingId]) return;
    var booking = ownerBookingsState.data.find(function (item) { return String(item.id) === String(bookingId); });
    if (!booking || booking.status !== "CHECKED_IN") {
      toast("Only a checked-in booking can be completed.");
      return;
    }
    showActionConfirmation("Complete booking", "Mark this checked-in booking as completed? This action will be recorded by Booking Service.", "Complete booking", function () {
      ownerCompletionPending[bookingId] = true;
      render();
      window.OwnerBookingsApi.complete(bookingId).then(function (updated) {
        if (!updated || updated.status !== "COMPLETED" || !updated.completed_at) throw new Error("Booking Service did not confirm completion.");
        delete ownerCompletionPending[bookingId];
        return loadOwnerBookings().then(function () { toast("Booking completed."); });
      }).catch(function (error) {
        delete ownerCompletionPending[bookingId];
        render();
        toast(ownerBookingErrorMessage(error));
      });
    });
  }
  function cancelOwnerBooking(bookingId) {
    if (!authUser || authUser.role !== "OWNER" || ownerCancellationPending[bookingId]) return;
    var booking = ownerBookingsState.data.find(function (item) { return String(item.id) === String(bookingId); });
    if (!booking || booking.status !== "CONFIRMED" || !booking.paid_at || booking.checked_in_at) {
      toast("Only an eligible, paid, confirmed booking can be cancelled.");
      return;
    }
    showActionConfirmation("Cancel booking", "Cancel this confirmed booking? Court will release its confirmed slots. No refund will be issued automatically.", "Cancel booking", function () {
      ownerCancellationPending[bookingId] = true;
      render();
      window.OwnerBookingsApi.cancel(bookingId).then(function (result) {
        if (!result || !result.booking || result.booking.status !== "CANCELLED" || result.refund_issued !== false) {
          throw new Error("Booking Service did not confirm cancellation.");
        }
        delete ownerCancellationPending[bookingId];
        return loadOwnerBookings().then(function () { toast("Booking cancelled. No refund was issued."); });
      }).catch(function (error) {
        delete ownerCancellationPending[bookingId];
        render();
        toast(ownerBookingErrorMessage(error));
      });
    });
  }
  function issueOwnerBookingQr(bookingId) {
    if (!authUser || authUser.role !== "OWNER") return;
    if (typeof window.QRCode !== "function") { toast("QR display is unavailable because the QR generator did not load."); return; }
    window.OwnerBookingsApi.issueQr(bookingId).then(function (result) {
      if (!result || String(result.booking_id) !== String(bookingId) || typeof result.qr_payload !== "string" || !result.qr_payload) {
        throw new Error("Booking Service returned an invalid QR response.");
      }
      var host = document.getElementById("owner-booking-qr-modal-host");
      if (!host) { host = document.createElement("div"); host.id = "owner-booking-qr-modal-host"; document.body.appendChild(host); }
      host.innerHTML = '<div class="modal fade" id="owner-booking-qr-modal" tabindex="-1" aria-labelledby="owner-booking-qr-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered"><div class="modal-content"><div class="modal-header"><div><p class="eyebrow mb-1">Confirmed booking</p><h2 class="modal-title fs-6" id="owner-booking-qr-title">Booking #' + esc(bookingId) + ' check-in QR</h2></div><button type="button" class="btn-close" data-modal-close aria-label="Close"></button></div><div class="modal-body text-center"><div class="d-flex justify-content-center mb-3" data-owner-booking-qr-code></div><p class="small text-secondary mb-0">Show this one-time QR to the guest. The token is stored as a hash and is not shown again after closing.</p></div></div></div></div>';
      var modal = document.getElementById("owner-booking-qr-modal");
      showManagedModal(modal, host);
      new window.QRCode(modal.querySelector("[data-owner-booking-qr-code]"), { text: result.qr_payload, width: 220, height: 220, correctLevel: window.QRCode.CorrectLevel.M });
    }).catch(function (error) { toast(ownerBookingErrorMessage(error)); });
  }
  function formatBookingAmount(value) {
    return new Intl.NumberFormat("en-US", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(value);
  }
  function statusBadge(status) {
    var styles = { PENDING_PAYMENT: "warning", CONFIRMATION_PENDING: "warning", CONFIRMED: "", CHECKED_IN: "", COMPLETED: "", CANCELLED: "danger", EXPIRED: "danger", SUCCESS: "", FAILED: "danger" };
    var value = status || "UNKNOWN";
    return '<span class="badge-soft ' + (styles[value] || "neutral") + '" aria-label="Booking status: ' + esc(value.replace(/_/g, " ")) + '">' + esc(value.replace(/_/g, " ")) + '</span>';
  }
  function bookingSlotDetailRows(booking) {
    var slots = Array.isArray(booking.slots) ? booking.slots : [];

    function durationLabel(startValue, endValue) {
      var startMs =
        window.ManagementDateTime.parseInstantMilliseconds(startValue);
      var endMs =
        window.ManagementDateTime.parseInstantMilliseconds(endValue);

      var duration = Number.isFinite(startMs) && Number.isFinite(endMs)
        ? Math.round((endMs - startMs) / 60000)
        : NaN;

      if (!Number.isFinite(duration)) {
        function minutes(value) {
          var match = /^(\d{2}):(\d{2})/.exec(String(value || ""));
          return match
            ? Number(match[1]) * 60 + Number(match[2])
            : NaN;
        }

        duration = minutes(endValue) - minutes(startValue);
      }

      if (!Number.isFinite(duration) || duration <= 0) {
        return "Duration unavailable";
      }

      var hours = Math.floor(duration / 60);
      var remainder = duration % 60;

      return (hours ? hours + " h" : "") +
        (hours && remainder ? " " : "") +
        (remainder ? remainder + " min" : "") ||
        "< 1 min";
    }

    if (!slots.length) {

      return [[
        "Slot " + booking.slot_id,
        bookingApiDate(booking.start_time) + " · " +
        bookingApiTime(booking.start_time) + " - " +
        bookingApiTime(booking.end_time) + " · " +
        durationLabel(booking.start_time, booking.end_time) +
        " · " +
        formatBookingAmount(Number(booking.total_amount))
      ]];

    }
    return slots.map(function (slot, index) {
      return [
        "Slot " + (index + 1) + " · " + (slot.status || ""),
        apiDate(slot.slot_date) + " · " +
        bookingApiTime(slot.start_time) + " - " +
        bookingApiTime(slot.end_time) + " · " +
        durationLabel(slot.start_time, slot.end_time) + " · " +
        formatPriceVnd(slot.price_per_hour) + " · " +
        formatBookingAmount(Number(slot.total_amount))
      ];
    });
  }
  function bookingDetail(booking, related) {
    related = related || {};
    var apiBooking = dataMode !== "demo";
    var customerRows = apiBooking ? [["Customer ID", booking.customer_id]] : [["Name", booking.customer.name]];
    if (apiBooking && booking.customer_id === null) {
      customerRows = [["Booking type", "Walk-in guest"], ["Guest name", booking.guest_name || "Guest details unavailable"]];
      if (booking.guest_phone) customerRows.push(["Guest phone", booking.guest_phone]);
      if (booking.guest_email) customerRows.push(["Guest email", booking.guest_email]);
    }
    if (!apiBooking && booking.customer.email) customerRows.push(["Email", booking.customer.email]);
    if (!apiBooking && booking.customer.phone) customerRows.push(["Phone", booking.customer.phone]);
    var statusRows = [];
    if (apiBooking && related.customer) {
      customerRows.push(["Name", related.customer.full_name || "Unavailable"]);
      if (related.customer.phone) customerRows.push(["Phone", related.customer.phone]);
      if (related.customer.email) customerRows.push(["Email", related.customer.email]);
    } else if (apiBooking && booking.customer_id !== null) {
      if (booking.customer_name) customerRows.push(["Name", booking.customer_name]);
      if (booking.customer_phone) customerRows.push(["Phone", booking.customer_phone]);
    }
    if (apiBooking && related.payment) {
      statusRows.push(["Payment status", related.payment.status]);
      statusRows.push(["Payment method", related.payment.method]);
      if (related.payment.paid_at) statusRows.push(["Payment received at (Vietnam)", paymentVietnamDateTime(related.payment.paid_at)]);
    } else if (apiBooking && related.paymentError) statusRows.push(["Payment details", "Could not load payment information"]);
    var bookingRows = apiBooking
      ? [["Booking ID", booking.id], ["Booking code", booking.booking_code], ["Venue", ownerVenueName(booking.venue_id)], ["Court", courtDisplayName(booking)], ["Total amount", formatBookingAmount(Number(booking.total_amount))]]
      : [["Venue", booking.venue], ["Court", booking.court], ["Date", apiDate(booking.date)], ["Time", booking.start_time + " - " + booking.end_time], ["Total amount", formatBookingAmount(booking.total_amount)]];
    if (apiBooking && booking.hold_expires_at) bookingRows.push(["Payment hold expires (Vietnam)", paymentVietnamDateTime(booking.hold_expires_at)]);
    if (apiBooking && booking.paid_at) statusRows.push(["Paid at (Vietnam)", paymentVietnamDateTime(booking.paid_at)]);
    if (apiBooking && booking.confirmed_at) statusRows.push(["Confirmed at (Vietnam)", paymentVietnamDateTime(booking.confirmed_at)]);
    if (apiBooking && booking.checked_in_at) statusRows.push(["Checked in at (Vietnam)", paymentVietnamDateTime(booking.checked_in_at)]);
    if (apiBooking && booking.completed_at) statusRows.push(["Completed at (Vietnam)", paymentVietnamDateTime(booking.completed_at)]);
    if (!apiBooking && booking.payment_status) statusRows.push(["Payment", booking.payment_status]);
    if (!apiBooking && booking.checkin_status) statusRows.push(["QR check-in", booking.checkin_status]);
    function detailSection(title, rows) {
      return '<section class="booking-detail-section"><h3>' + title + '</h3><div class="booking-detail-grid">' + rows.map(function (row) {
        var nowrap = ["Date", "Time"].indexOf(row[0]) >= 0 ? " detail-value--nowrap" : "";
        return '<div class="detail-row"><span>' + esc(row[0]) + '</span><strong class="detail-value' + nowrap + '">' + esc(row[1]) + '</strong></div>';
      }).join("") + '</div></section>';
    }
    var host = document.getElementById("booking-detail-modal-host");
    if (!host) { host = document.createElement("div"); host.id = "booking-detail-modal-host"; document.body.appendChild(host); }
    host.innerHTML = '<div class="modal fade" id="booking-detail-modal" tabindex="-1" aria-labelledby="booking-detail-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered modal-dialog-scrollable booking-detail-modal"><div class="modal-content"><div class="modal-header align-items-start"><div><p class="eyebrow mb-1">Booking details</p><h2 class="modal-title fs-6" id="booking-detail-title">' + esc(booking.booking_code || booking.id) + '</h2></div><div class="d-flex align-items-center gap-2">' + statusBadge(booking.status) + '<button type="button" class="btn-close ms-2" data-modal-close aria-label="Close"></button></div></div><div class="modal-body">' + detailSection("Customer", customerRows) + detailSection("Court and booking", bookingRows) + (apiBooking ? detailSection("Selected slots", bookingSlotDetailRows(booking)) : "") + (statusRows.length ? detailSection("Payment and check-in", statusRows) : "") + '</div><div class="modal-footer"></div></div></div></div>';
    var modal = document.getElementById("booking-detail-modal");
    showManagedModal(modal, host);
  }
  function showManagedModal(modal, host) {
    modal.addEventListener("hidden.bs.modal", function () { host.innerHTML = ""; }, { once: true });
    modal.addEventListener("click", function (event) {
      var target = event.target;
      if (!(target instanceof Element)) return;
      if (target === modal || target.closest("[data-modal-close]")) {
        event.preventDefault();
        closeManagedModal(modal);
      }
    });
    modal.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeManagedModal(modal);
      }
    });
    if (window.bootstrap && window.bootstrap.Modal) {
      window.bootstrap.Modal.getOrCreateInstance(modal).show();
      modal.focus();
      return;
    }
    modal.classList.add("show");
    modal.style.display = "block";
    modal.setAttribute("role", "dialog");
    modal.setAttribute("aria-modal", "true");
    modal.removeAttribute("aria-hidden");
    modal.focus();
  }
  function showAccountDetails(account) {
    var host = document.getElementById("admin-account-modal-host");
    if (!host) {
      host = document.createElement("div");
      host.id = "admin-account-modal-host";
      document.body.appendChild(host);
    }
    host.innerHTML = '<div class="modal fade" id="admin-account-modal" tabindex="-1" aria-labelledby="admin-account-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered modal-dialog-scrollable admin-account-detail-modal"><div class="modal-content"><div class="modal-header"><div><p class="eyebrow mb-1">Demo account details</p><h2 class="modal-title fs-6" id="admin-account-title">' + esc(account[1]) + '</h2></div><button type="button" class="btn-close" data-modal-close aria-label="Close"></button></div><div class="modal-body"><div class="record-details-grid"><div class="detail-row"><span>Account ID</span><strong>' + esc(account[0]) + '</strong></div><div class="detail-row"><span>Email</span><strong>' + esc(account[2]) + '</strong></div><div class="detail-row"><span>Role</span><strong>' + esc(account[3]) + '</strong></div><div class="detail-row"><span>Joined</span><strong>' + esc(account[4]) + '</strong></div><div class="detail-row"><span>Status</span><strong>' + esc(account[5]) + '</strong></div></div></div></div></div></div>';
    showManagedModal(document.getElementById("admin-account-modal"), host);
  }
  function showAdminRecordDetails(title, record, fields) {
    var host = document.getElementById("admin-record-modal-host");
    if (!host) { host = document.createElement("div"); host.id = "admin-record-modal-host"; document.body.appendChild(host); }
    var rows = fields.filter(function (field) { return record[field[0]] !== undefined && record[field[0]] !== null; }).map(function (field) {
      var nowrap = /date|time|^start$|^end$/i.test(field[1]) ? " detail-value--nowrap" : "";
      var display = /_at$/.test(field[0]) ? (window.ManagementDateTime.formatInstant(record[field[0]]) || "Unavailable") : record[field[0]];
      return '<div class="detail-row"><span>' + esc(field[1]) + '</span><strong class="detail-value' + nowrap + '">' + esc(display) + '</strong></div>';
    }).join("");
    host.innerHTML = '<div class="modal fade" id="admin-record-modal" tabindex="-1" aria-labelledby="admin-record-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered modal-dialog-scrollable admin-record-detail-modal"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-6" id="admin-record-title">' + esc(title) + '</h2><button type="button" class="btn-close" data-modal-close aria-label="Close"></button></div><div class="modal-body"><div class="record-details-grid">' + rows + '</div></div></div></div></div>';
    showManagedModal(document.getElementById("admin-record-modal"), host);
  }
  function closeManagedModal(modal) {
    if (window.bootstrap && window.bootstrap.Modal) {
      var instance = window.bootstrap.Modal.getInstance(modal);
      if (instance) instance.hide();
      return;
    }
    modal.classList.remove("show");
    modal.style.display = "none";
    modal.setAttribute("aria-hidden", "true");
    if (modal.parentElement) modal.parentElement.innerHTML = "";
  }
  function completeDemoBooking(id) {
    var booking = demoBookings.find(function (item) { return item.id === id; });
    if (!booking || booking.status !== "CHECKED_IN") { toast("Only CHECKED_IN bookings can be completed."); return; }
    if (dataMode !== "demo") { toast("Live check-in is not available here. No request was sent."); return; }
    if (!window.confirm("Complete booking " + booking.id + "?")) return;
    var modal = document.getElementById("booking-detail-modal");
    if (modal) closeManagedModal(modal);
    booking.status = "COMPLETED";
    render();
    toast("Demo booking completed. No API request was sent.");
  }
  function venuePage(active, admin) {
    var editable = !admin;
    var canManageDemo = editable && dataMode === "demo";
    var canManageApi = dataMode === "api" && authUser && window.CourtApi.hasAccessToken();
    var resources = currentResources(editable || dataMode === "demo");
    var venues = resources.venues;
    var courts = resources.courts;
    var sports = resources.sports;
    var sportCount = sports.status === "loaded" ? sports.data.length : "?";
    var venueCount = venues.status === "loaded" ? venues.data.length : "?";
    var courtCount = courts.status === "loaded" ? courts.data.length : "?";
    var activeVenueCount = venues.status === "loaded" ? venues.data.filter(function (venue) { return venue.is_active; }).length : "?";
    var tabs = [["sports", "Sports", sportCount], ["venues", "Venues", venueCount], ["courts", "Courts", courtCount]];
    var tabMarkup = '<div class="registry-tabs" role="tablist" aria-label="Sports, venues, and courts">' + tabs.map(function (tab) {
      return '<button type="button" class="registry-tab ' + (registryTab === tab[0] ? "active" : "") + '" role="tab" id="registry-tab-' + tab[0] + '" aria-selected="' + String(registryTab === tab[0]) + '" aria-controls="registry-panel" data-registry-tab="' + tab[0] + '">' + esc(tab[1]) + ' <span>' + esc(tab[2]) + '</span></button>';
    }).join("") + '</div>';
    var searchValue = registryTab === "sports" ? sportSearch : (registryTab === "venues" ? venueSearch : courtSearch);
    var searchPlaceholder = { sports: "Search sports", venues: "Search venues or addresses", courts: "Search courts, venues or sports" }[registryTab];
    var filters = "";
    if (registryTab === "sports") {
      filters = '<select class="form-select" data-registry-status data-focus-key="registry-status"><option value="">All statuses</option><option value="true" ' + (registryFilters.active === "true" ? "selected" : "") + '>Active</option><option value="false" ' + (registryFilters.active === "false" ? "selected" : "") + '>Inactive</option></select>';
    } else if (registryTab === "venues") {
      filters = '<select class="form-select" data-registry-sport-filter data-focus-key="registry-sport"><option value="">All sports</option>' + sports.data.map(function (sport) { return '<option value="' + esc(sport.id) + '" ' + (registryFilters.sportId === String(sport.id) ? "selected" : "") + '>' + esc(sport.name) + '</option>'; }).join("") + '</select><select class="form-select" data-registry-active-filter data-focus-key="registry-active"><option value="">All statuses</option><option value="true" ' + (registryFilters.active === "true" ? "selected" : "") + '>Active</option><option value="false" ' + (registryFilters.active === "false" ? "selected" : "") + '>Inactive</option></select>';
    } else {
      filters = '<select class="form-select" data-registry-sport-filter data-focus-key="registry-sport"><option value="">All sports</option>' + sports.data.map(function (sport) { return '<option value="' + esc(sport.id) + '" ' + (registryFilters.sportId === String(sport.id) ? "selected" : "") + '>' + esc(sport.name) + '</option>'; }).join("") + '</select><select class="form-select" data-registry-active-filter data-focus-key="registry-active"><option value="">All statuses</option><option value="true" ' + (registryFilters.active === "true" ? "selected" : "") + '>Active</option><option value="false" ' + (registryFilters.active === "false" ? "selected" : "") + '>Inactive</option></select><select class="form-select" data-registry-venue-filter data-focus-key="registry-venue"><option value="">All venues</option>' + venues.data.map(function (venue) { return '<option value="' + esc(venue.id) + '" ' + (registryFilters.venueId === String(venue.id) ? "selected" : "") + '>' + esc(venue.name) + '</option>'; }).join("") + '</select>';
    }
    var canManageRegistry = canManageDemo || (canManageApi && (authUser.role === "ADMIN" || (editable && authUser.role === "OWNER" && registryTab !== "sports")));
    var canAddRegistry = canManageDemo || (dataMode === "api" && canAddApiResource(registryTab));
    var addButton = canAddRegistry ? crudOpenButton(registryTab, null, "Add " + registryTab.slice(0, -1), "btn-success") : "";
    var controls = '<div class="registry-toolbar registry-toolbar--' + registryTab + '"><div class="input-group registry-search"><span class="input-group-text bg-white border-end-0"><i class="bi bi-search"></i></span><input class="form-control border-start-0" data-registry-search data-focus-key="registry-search" type="search" value="' + esc(searchValue) + '" placeholder="' + esc(searchPlaceholder) + '" aria-label="' + esc(searchPlaceholder) + '"></div>' + filters + addButton + '</div>';
    var form = canManageRegistry ? crudFormMarkup(registryTab, resources) : "";
    var content;
    if (registryTab === "sports") {
      var sportRows = sports.data.map(function (sport) {
        var actions = '<div class="table-action-group">' + detailButton("sports", sport.id);
        if (canManageDemo || (dataMode === "api" && canEditApiResource("sports"))) actions += '<div class="crud-actions">' + crudOpenButton("sports", sport.id, "Edit") + (dataMode === "demo" ? crudDeleteButton("sports", sport.id) : "") + '</div>';
        if (dataMode === "api" && authUser && authUser.role === "ADMIN") actions += '<div class="crud-actions">' + courtStatusActionButton("sports", sport) + '</div>';
        actions += '</div>';
        return '<tr data-registry-row data-kind="sports" data-search="' + esc((sport.name + " " + (sport.description || "")).toLowerCase()) + '" data-active="' + String(!!sport.is_active) + '"><td class="table-primary-text">' + esc(sport.name) + '</td><td>' + esc(sport.description || "—") + '</td><td>' + courtStatus(sport.is_active) + '</td><td class="table-actions">' + actions + '</td></tr>';
      }).join("");
      content = '<div class="table-wrap"><table class="table"><thead><tr><th>Sport</th><th>Description</th><th>Status</th><th>Actions</th></tr></thead><tbody>' + (sportRows || '<tr><td colspan="4" class="text-secondary">No sports are listed.</td></tr>') + '</tbody></table></div>';
    } else if (registryTab === "venues") {
      var venueCards = venues.data.map(function (venue) {
        var linkedCourts = courts.status === "loaded" ? courts.data.filter(function (court) { return court.venue_id === venue.id; }) : [];
        var sportNames = [];
        linkedCourts.forEach(function (court) {
          var sport = sports.data.find(function (item) { return item.id === court.sport_id; });
          if (sport && sportNames.indexOf(sport.name) < 0) sportNames.push(sport.name);
        });
        var ownerLabel = dataMode === "demo" && editable ? "Demo session" : (venue.owner_id ? ownerDisplayName(venue.owner_id) : "Owner information unavailable");
        var actions = '<div class="table-action-group">' + detailButton("venues", venue.id, "Details");
        if (canManageDemo || (dataMode === "api" && authUser && canEditApiResource("venues"))) actions += '<div class="crud-actions">' + crudOpenButton("venues", venue.id, "Edit") + (dataMode === "demo" ? crudDeleteButton("venues", venue.id) : "") + '</div>';
        if (dataMode === "api" && authUser && (authUser.role === "ADMIN" || authUser.role === "OWNER")) actions += '<div class="crud-actions">' + courtStatusActionButton("venues", venue) + '</div>';
        actions += '</div>';
        return '<article class="venue-card" data-registry-row data-kind="venues" data-search="' + esc((venue.name + " " + venue.address).toLowerCase()) + '" data-sport-ids="' + esc(linkedCourts.map(function (court) { return "|" + court.sport_id + "|"; }).join("")) + '" data-active="' + String(!!venue.is_active) + '"><div class="venue-cover"><span class="venue-cover-icon"><i class="bi bi-building"></i></span>' + courtStatus(venue.is_active) + '</div><div class="venue-body"><h3>' + esc(venue.name) + '</h3><p><i class="bi bi-geo-alt me-1"></i>' + esc(venue.address) + '</p><div class="venue-meta"><span><strong>' + linkedCourts.length + '</strong> courts</span><span>' + esc(sportNames.join(", ") || "No linked sports") + '</span></div><div class="detail-row"><span>Owner</span><strong>' + esc(ownerLabel) + '</strong></div><div class="registry-row-actions">' + actions + '</div></div></article>';
      }).join("");
      content = '<div class="venue-grid">' + (venueCards || '<p class="panel-body text-secondary">No venues are available in this data source.</p>') + '</div>';
    } else {
      var courtRows = courts.data.map(function (court) {
        var venue = venues.data.find(function (item) { return item.id === court.venue_id; });
        var sport = sports.data.find(function (item) { return item.id === court.sport_id; });
        var searchText = [court.name, venue && venue.name, sport && sport.name].filter(Boolean).join(" ").toLowerCase();
        var actions = '<div class="table-action-group">' + detailButton("courts", court.id);
        if (canManageDemo || (dataMode === "api" && authUser && canEditApiResource("courts"))) actions += '<div class="crud-actions">' + crudOpenButton("courts", court.id, "Edit") + (dataMode === "demo" ? crudDeleteButton("courts", court.id) : "") + '</div>';
        if (dataMode === "api" && authUser && (authUser.role === "ADMIN" || authUser.role === "OWNER")) actions += '<div class="crud-actions">' + courtStatusActionButton("courts", court) + '</div>';
        actions += '</div>';
        var ownerName = authUser && authUser.role === "ADMIN" ? (venue ? ownerDisplayName(venue.owner_id) : "Owner information unavailable") : "";
        return '<tr data-registry-row data-kind="courts" data-search="' + esc(searchText) + '" data-venue-id="' + esc(court.venue_id) + '" data-sport-id="' + esc(court.sport_id) + '" data-active="' + String(!!court.is_active) + '"><td class="table-primary-text">' + esc(court.name) + '</td><td>' + esc(venue ? venue.name : "Venue information unavailable") + '</td>' + (authUser && authUser.role === "ADMIN" ? '<td>' + esc(ownerName) + '</td>' : '') + '<td>' + esc(sport ? sport.name : "Sport information unavailable") + '</td><td>' + formatPriceVnd(court.price_per_hour) + '</td><td>' + (dataMode === "demo" ? courtStatus(court.is_active) : statusBadge(court.status)) + '</td><td class="table-actions">' + actions + '</td></tr>';
      }).join("");
      content = '<div class="table-wrap"><table class="table admin-data-table"><thead><tr><th>Court</th><th>Venue</th>' + (authUser && authUser.role === "ADMIN" ? '<th>Owner</th>' : '') + '<th>Sport</th><th>Price per hour</th><th>Status</th><th>Actions</th></tr></thead><tbody>' + (courtRows || '<tr><td colspan="' + (authUser && authUser.role === "ADMIN" ? "7" : "6") + '" class="text-secondary">No courts are available in this data source.</td></tr>') + '</tbody></table></div>';
    }
    var stateText = dataMode === "demo" ? "Demo data" : (authUser && authUser.role === "ADMIN" ? "Manage the shared catalogue" : "Sports information");
    var modeNotice = editable || (dataMode === "api" && authUser && authUser.role === "ADMIN")
      ? pendingWriteNotice()
      : (dataMode === "demo" ? demoNotice("Court catalogue is fictional in Demo Mode. Admin catalogue is read-only.") : "");
    var registryErrors = ["sports", "venues", "courts"].filter(function (key) { return resources[key].status === "error"; }).map(function (key) { return resourceError(key, resources[key].error); }).join("");
    return heading(active, '<button class="btn btn-outline-secondary" data-court-refresh><i class="bi bi-arrow-clockwise me-1"></i>Refresh</button>') +
      modeNotice + stats("court-registry", [sportCount, venueCount, courtCount, activeVenueCount], dataMode !== "demo") + registryErrors + tabMarkup +
      '<section class="panel-card registry-panel" id="registry-panel" role="tabpanel" aria-labelledby="registry-tab-' + registryTab + '"><div class="panel-head"><div><h2>' + (registryTab === "sports" ? "Sports" : registryTab === "venues" ? "Venues" : "Courts") + '</h2><p>' + stateText + '</p></div></div>' + controls + form + '<div class="registry-content">' + content + '</div><div class="registry-empty alert alert-light" data-registry-empty hidden>No records match these filters.</div></section>';
  }
  function schedulePage(adminView) {
    var resources = currentResources(true);
    var courts = resources.courts;
    var venues = resources.venues;
    var slotsState = dataMode === "demo" ? resources.slots : scheduleState;
    var canManageApi = dataMode === "api" && authUser && (authUser.role === "OWNER" || (adminView && authUser.role === "ADMIN")) && window.CourtApi.hasAccessToken();
    var rows = "";
    var statusBlock = "";
    if (slotsState.status === "loading" || slotsState.status === "idle") statusBlock = '<div class="panel-body">Loading time slots...</div>';
    else if (slotsState.status === "error") statusBlock = '<div class="panel-body">' + resourceError("time slots", slotsState.error) + "</div>";
    else {
      var filteredSlots = slotsState.data.filter(function (slot) {
        var court = courts.data.find(function (item) { return item.id === slot.court_id; });
        var venue = court && venues.data.find(function (item) { return item.id === court.venue_id; });
        var sport = court && resources.sports.data.find(function (item) { return item.id === court.sport_id; });
        return scheduleUtils.matchesScheduleFilters(slot, {
          venueId: court && court.venue_id,
          venueName: venue && venue.name,
          courtName: court && court.name,
          sportName: sport && sport.name
        }, scheduleFilters);
      });
      var visibleSlots = scheduleUtils.sortScheduleSlots(filteredSlots, courts.data, venues.data);
      if (!visibleSlots.length) statusBlock = '<div class="panel-body text-secondary" role="status">' + (slotsState.data.length ? "No time slots match this filter." : "No time slots are available yet. Add one after a Court is configured.") + ' The active flag does not indicate booking availability.</div>';
      else {
        rows = visibleSlots.map(function (slot) {
          var court = courts.data.find(function (item) { return item.id === slot.court_id; });
          var venue = court && venues.data.find(function (item) { return item.id === court.venue_id; });
          var sport = court && resources.sports.data.find(function (item) { return item.id === court.sport_id; });
          var actions = '<div class="table-action-group">' + detailButton("time-slots", slot.id);
          if (dataMode === "demo") actions += '<div class="crud-actions">' + crudOpenButton("slots", slot.id, "Edit") + crudDeleteButton("slots", slot.id) + "</div>";
          else if (!adminView && authUser && authUser.role === "OWNER") {
            if (slot.status === "AVAILABLE") actions += '<div class="crud-actions">' + crudOpenButton("slots", slot.id, "Edit") + timeSlotStatusActionButton(slot) + "</div>";
            else if (slot.status === "INACTIVE") actions += '<div class="crud-actions">' + timeSlotStatusActionButton(slot) + "</div>";
          }
          actions += '</div>';
          return '<tr><td>' + apiDate(slot.slot_date) + '</td><td>' + esc(venue ? venue.name : "Venue information unavailable") + '</td><td>' + esc(court ? court.name : "Court information unavailable") + '</td><td>' + esc(sport ? sport.name : "Sport information unavailable") + '</td><td>' + apiTime(slot.start_time) + ' - ' + apiTime(slot.end_time) + '</td><td>' + (dataMode === "demo" ? courtStatus(slot.is_active) : statusBadge(slot.status)) + '</td><td class="table-actions">' + actions + '</td></tr>';
        }).join("");
        statusBlock = '<div class="table-wrap"><table class="table"><thead><tr><th>Date</th><th>Venue</th><th>Court</th><th>Sport</th><th>Time</th><th>Status</th><th>Actions</th></tr></thead><tbody>' + rows + '</tbody></table></div><div class="table-foot">Court Service status values show actual slot availability and hold state.</div>';
      }
    }
    var courtOptions = courts.data.map(function (court) {
      var venue = venues.data.find(function (item) { return item.id === court.venue_id; });
      return '<option value="' + esc(court.id) + '" ' + (String(court.id) === String(scheduleFilters.courtId) ? "selected" : "") + '>' + esc((venue ? venue.name + " - " : "") + court.name) + '</option>';
    }).join("");
    var venueOptions = venues.data.map(function (venue) {
      return '<option value="' + esc(venue.id) + '" ' + (String(venue.id) === String(scheduleFilters.venueId) ? "selected" : "") + '>' + esc(venue.name) + '</option>';
    }).join("");
    var activeSlots = resources.slots.status === "loaded" ? resources.slots.data.filter(isAvailableSlot).length : "?";
    var relationErrors = ["venues", "courts", "sports"].filter(function (key) { return resources[key].status === "error"; }).map(function (key) { return resourceError(key, resources[key].error); }).join("");
    var refreshing = dataMode !== "demo" && slotsState.status === "loading";
    var scheduleActions = '<div class="page-heading-actions schedule-heading-actions"><button class="btn btn-outline-secondary" type="button" data-schedule-retry ' + (refreshing ? 'disabled aria-busy="true"' : '') + '><i class="bi bi-arrow-clockwise me-1"></i>' + (refreshing ? "Loading..." : "Refresh") + '</button>' +
      ((dataMode === "demo" || (authUser && authUser.role === "OWNER" && canManageApi)) ? crudOpenButton("slots", null, "Add time slot", "btn-success") : "") + '</div>';
    return relationErrors + heading(adminView ? "admin-schedule" : "schedule", scheduleActions) + pendingWriteNotice() +
      stats("court-overview", [resources.sports.status === "loaded" ? resources.sports.data.length : "?", venues.status === "loaded" ? venues.data.length : "?", courts.status === "loaded" ? courts.data.length : "?", activeSlots], true) +
      '<p class="small text-secondary mt-2">Times follow the venue schedule?s local clock.</p>' +
      panel(adminView ? "Time slots" : "Court schedule",
        '<div class="toolbar schedule-toolbar"><input class="form-control schedule-search" type="search" data-schedule-search data-focus-key="schedule-search" value="' + esc(scheduleFilters.search) + '" placeholder="Search venue, court, sport, time, or date (e.g. 23/10)" aria-label="Search schedule details or a date">' +
        calendarPickerMarkup("schedule-filter", "Filter date", scheduleFilters.date) +
        '<select class="form-select" data-schedule-venue data-focus-key="schedule-venue" aria-label="Filter by venue"><option value="">All venues</option>' + venueOptions + '</select>' +
        '<select class="form-select" data-schedule-court data-focus-key="schedule-court" aria-label="Filter by court"><option value="">All courts</option>' + courtOptions + '</select>' +
        '<select class="form-select" data-schedule-status data-focus-key="schedule-status" aria-label="Filter by status"><option value="">All statuses</option>' + (dataMode === "demo" ? '<option value="true" ' + (scheduleFilters.status === "true" ? "selected" : "") + '>Active</option><option value="false" ' + (scheduleFilters.status === "false" ? "selected" : "") + '>Inactive</option>' : ["AVAILABLE", "HOLD", "CONFIRMED", "INACTIVE"].map(function (status) { return '<option value="' + status + '" ' + (scheduleFilters.status === status ? "selected" : "") + '>' + status.replace("_", " ") + '</option>'; }).join("")) + '</select>' +
        '<button class="btn btn-outline-secondary" type="button" data-schedule-reset>Reset filters</button></div>' +
        ((dataMode === "demo" || (authUser && authUser.role === "OWNER" && canManageApi)) ? crudFormMarkup("slots", resources) : "") + statusBlock,
        dataMode === "demo" ? "Demo refresh restores the sample Time Slots." : "Slot availability is controlled by Court Service.",
        "", "calendar-panel-card");
  }
  function checkinPage(active, admin) {
    if (admin) {
      if (dataMode !== "demo") {
        var filters = '<div class="toolbar admin-filter-toolbar admin-checkin-filter-toolbar"><select class="form-select" data-admin-checkin-result aria-label="Filter result"><option value="">All results</option><option value="SUCCESS" ' + (adminCheckinsFilters.result === "SUCCESS" ? "selected" : "") + '>Success</option><option value="FAILED" ' + (adminCheckinsFilters.result === "FAILED" ? "selected" : "") + '>Failed</option></select>' + calendarPickerMarkup("admin-checkins-from", "Date from", adminCheckinsFilters.date_from, { emptyLabel: "Date from", filterAttribute: ' data-admin-date-filter="checkins" data-admin-date-field="date_from"' }) + calendarPickerMarkup("admin-checkins-to", "Date to", adminCheckinsFilters.date_to, { emptyLabel: "Date to", filterAttribute: ' data-admin-date-filter="checkins" data-admin-date-field="date_to"' }) + '<button class="btn btn-outline-secondary" type="button" data-admin-filter-clear="checkins">Clear filters</button></div>';
        var content = adminListState(adminCheckinsState);
        if (adminCheckinsState.status === "loaded" && adminCheckinsState.data.items.length) {
          var rows = adminCheckinsState.data.items.map(function (item) {
            return '<tr><td class="table-primary-text">' + esc(item.booking_id || "—") + '</td><td>' + esc(ownerVenueName(item.venue_id)) + '</td><td>' + statusBadge(item.result) + '</td><td>' + esc(item.reason || "—") + '</td><td class="text-nowrap">' + esc(formatInstant(item.checked_at) || "Unavailable") + '</td></tr>';
          }).join("");
          content = '<div class="table-wrap"><table class="table admin-data-table"><thead><tr><th>Booking</th><th>Venue</th><th>Result</th><th>Reason</th><th>Checked at (Vietnam)</th></tr></thead><tbody>' + rows + '</tbody></table></div>' + adminPagination("checkins", adminCheckinsState.data);
        }
        return heading(active) + panel("Check-ins", filters + content, "History recorded on bookings · read-only");
      }
      var adminRows = data.checkins;
      return heading(active) + demoNotice("Sample check-ins are shown for preview only.") + panel("Recent check-ins", '<div class="toolbar admin-filter-toolbar" data-filter-toolbar><input class="form-control" type="search" data-table-search data-admin-search placeholder="Search check-in, booking or customer" aria-label="Search check-ins"><select class="form-select" data-status-filter aria-label="Filter check-in status"><option value="">All statuses</option><option>Verified</option><option>Manual</option></select><button class="btn btn-outline-secondary" type="button" data-filter-reset>Reset filters</button></div>' + table(["Check-in ID", "Booking", "Customer", "Venue / court", "Check-in time", "Status"], adminRows) + '<div class="table-foot" data-filter-count>Showing ' + adminRows.length + ' records</div>', "Demo records only");
    }
    var demo = dataMode === "demo";
    var statusLabel = { idle: "IDLE", loading: "STARTING", scanning: "SCANNING", stopping: "STOPPING", success: "SUCCESS", error: "ERROR" }[scannerState] || "IDLE";
    var cameraFrameClass = ["idle", "success", "error"].indexOf(scannerState) >= 0 && !scannerInstance ? "qr-camera-frame--idle" : "qr-camera-frame--active";
    var result = scanResult ? '<div class="alert ' + (scanResult.ok ? "alert-success" : "alert-danger") + '" role="status"><strong>' + esc(scanResult.title) + '</strong><p class="mb-1 mt-2">' + esc(scanResult.message) + '</p>' + scanResultBookingMarkup() + '</div>' : '<p class="text-secondary small" data-scan-result>No QR result yet.</p>';
    var scannerBusy = scannerStarting || ["loading", "scanning", "stopping"].indexOf(scannerState) >= 0;
    var controls = '<div class="qr-camera-controls"><button class="btn btn-success" data-scanner-start ' + (scannerBusy || ownerCheckinPending ? "disabled" : "") + '>Start Camera</button><button class="btn btn-outline-secondary" data-scanner-stop ' + (scannerState === "stopping" || (!scannerInstance && !qrScanner && !scannerStarting) ? "disabled" : "") + '>Stop Camera</button></div>';
    var cameraPanel = '<div class="scanner-frame qr-camera-frame ' + cameraFrameClass + '"><div id="qr-reader" aria-label="Camera preview"></div>' + (scannerState === "idle" ? '<div class="qr-camera-placeholder"><i class="bi bi-qr-code-scan"></i><strong>Camera preview</strong><small>Start the camera when you are ready to scan.</small></div>' : "") + '</div><div class="qr-scanner-footer"><div class="qr-scanner-toolbar"><div class="qr-scanner-status qr-scanner-status--' + scannerState + '" role="status" data-scanner-status>' + statusLabel + '</div>' + controls + '</div><div class="qr-scanner-result" data-scanner-result-host>' + result + '</div></div>';
    var notice = demo ? demoNotice("Demo Only: scan one of the QR tokens from this page or enter it manually below. No real booking token is shown or accepted.") : '<div class="alert alert-info py-2 small" role="status">Scan a booking QR code or enter its code to check in.</div>';
    var ownerVenueOptions = courtResources.venues.data.map(function (venue, index) { return '<option value="' + esc(venue.id) + '" ' + (index === 0 ? "selected" : "") + '>' + esc(venue.name) + '</option>'; }).join("");
    var ownerVenuePicker = courtResources.venues.status === "loading" || courtResources.venues.status === "idle"
      ? '<select class="form-select mb-3" disabled aria-label="Managed venue"><option>Loading your venues…</option></select>'
      : courtResources.venues.status === "error"
        ? '<div class="alert alert-warning py-2" role="alert">Your venues could not be loaded. Refresh and retry check-in.</div>'
        : '<label class="form-label" for="owner-checkin-venue">Venue</label><select class="form-select mb-3" id="owner-checkin-venue" aria-label="Venue for check-in">' + ownerVenueOptions + '</select>';
    var manual = demo ? '<div class="panel-body"><label class="form-label" for="demo-qr-token">Demo QR token input</label><div class="input-group"><input class="form-control" id="demo-qr-token" autocomplete="off" placeholder="Enter a Demo Only QR token"><button class="btn btn-outline-secondary" data-demo-qr-submit>Check token</button></div><small class="text-secondary">Manual input is for Demo Mode testing only.</small></div>' : '<div class="panel-body">' + ownerVenuePicker + '<label class="form-label" for="owner-qr-token">QR token</label><div class="input-group"><input class="form-control" id="owner-qr-token" autocomplete="off" placeholder="Scan a booking QR or enter its token"><button class="btn btn-outline-primary" type="button" data-owner-qr-submit ' + (courtResources.venues.status !== "loaded" || !courtResources.venues.data.length ? "disabled" : "") + '>Check in</button></div><small class="text-secondary">Your signed-in account is checked against the selected venue. The QR token is not shown in the result.</small></div>';
    var examples = demo ? '<div class="panel-body"><p class="small text-secondary mb-2">Demo Only test tokens</p><div class="qr-demo-token-list">' + demoBookings.map(function (booking) { return '<div class="qr-demo-token"><span><small>' + esc(booking.status) + '</small><br><code>' + esc(booking.qr_token) + '</code></span><button class="btn btn-sm btn-outline-secondary" type="button" data-copy-qr="' + esc(booking.qr_token) + '">Copy</button></div>'; }).join("") + '<div class="qr-demo-token"><span><small>INVALID</small><br><code>demo-qr-invalid</code></span><button class="btn btn-sm btn-outline-secondary" type="button" data-copy-qr="demo-qr-invalid">Copy</button></div></div></div>' : '<div class="panel-body text-secondary">Use a booking QR code or enter its code to check in.</div>';
    return heading(active) + notice + '<div class="scanner-layout mb-3">' + panel("QR Check-in", cameraPanel, "Camera access starts only after you press Start Camera") + panel("Check-in result", manual + examples, demo ? "Demo Only" : "Booking check-in") + '</div>';
  }
  function checkDemoQr(token) {
    if (dataMode !== "demo") {
      setScanResult(false, "Not available", "Live check-in is not available here. No request was sent.");
      return;
    }
    var booking = demoBookings.find(function (item) { return item.qr_token === token; });
    if (!booking) { setScanResult(false, "Invalid QR", "This token does not match a Demo booking."); return; }
    if (booking.owner_id !== "demo-owner") { setScanResult(false, "Access Denied", "This Demo booking belongs to another Owner.", booking); return; }
    if (booking.status === "CHECKED_IN") { setScanResult(false, "Already Checked In", "This booking has already been checked in.", booking); return; }
    if (booking.status === "COMPLETED") { setScanResult(false, "Booking Already Completed", "Completed bookings cannot be checked in.", booking); return; }
    if (booking.status === "CANCELLED") { setScanResult(false, "Booking Cancelled", "Cancelled bookings cannot be checked in.", booking); return; }
    if (booking.status === "EXPIRED") { setScanResult(false, "Booking Expired", "Expired bookings cannot be checked in.", booking); return; }
    if (booking.status !== "CONFIRMED") { setScanResult(false, "Booking Not Ready", "Only CONFIRMED bookings can be checked in.", booking); return; }
    booking.status = "CHECKED_IN";
    booking.checkin_status = "CHECKED_IN";
    setScanResult(true, "Check-in Successful", "Booking was checked in in Demo Mode.", booking);
  }
  function setScanResult(ok, title, message, booking) {
    scanResult = { ok: ok, title: title, message: message, booking: booking || null };
    updateScannerResult();
    updateScannerState();
  }
  function scanResultBookingMarkup() {
    if (!scanResult || !scanResult.booking) return "";
    if (dataMode === "demo") {
      var demoBooking = scanResult.booking;
      return '<div class="small">' + esc(demoBooking.id + " | " + demoBooking.court + " | " + demoBooking.date + " " + demoBooking.start_time + " - " + demoBooking.end_time) + '</div>';
    }
    var apiBooking = scanResult.booking;
    return '<div class="small">Booking #' + esc(apiBooking.id) + ' · ' + esc(apiBooking.status) + (apiBooking.checked_in_at ? ' · ' + esc(apiBooking.checked_in_at) : '') + '</div>';
  }
  function ownerCheckinErrorMessage(error) {
    var status = error && error.status;
    if (status === 401) return "Your session is missing or expired. Sign in again.";
    if (status === 403) return "This account does not have Owner permission to check in bookings.";
    if (status === 404) return "QR token is invalid, booking was not found, or it is outside your Owner access.";
    if (status === 409) return "This booking was already checked in or is not ready for check-in.";
    if (status === 422) return "The QR token is invalid. Check the token and try again.";
    if (status === 503) return "Check-in service is temporarily unavailable.";
    if (status === 504) return "Check-in service timed out. Try again.";
    if (status === 0) return "Could not connect. Try again in a moment.";
    return "Could not check in this booking. Try again.";
  }
  function submitOwnerCheckin(qrToken, fromScanner) {
    if (dataMode === "demo") {
      checkDemoQr(qrToken);
      if (scanResult && scanResult.ok && (qrScanner || scannerInstance)) return stopQrScanner();
      return Promise.resolve();
    }
    if (ownerCheckinPending) return Promise.resolve();
    if (fromScanner && (scannerState !== "scanning" || scannerStopPromise || !qrScanner)) return Promise.resolve();
    if (!String(qrToken || "").trim()) {
      setScanResult(false, "QR token required", "Scan a booking QR or enter its token first.");
      return Promise.resolve();
    }
    ownerCheckinPending = true;
    var submit = document.querySelector("[data-owner-qr-submit]");
    if (submit) { submit.disabled = true; submit.textContent = "Checking..."; }
    var succeeded = false;
    updateScannerState();
    var venueId = document.getElementById("owner-checkin-venue");
    if (!venueId || !venueId.value) {
      ownerCheckinPending = false;
      setScanResult(false, "Choose a venue", "Select one of your venues before checking in.");
      return Promise.resolve();
    }
    return window.OwnerCheckinApi.checkIn(qrToken, venueId.value).then(function (result) {
      succeeded = true;
      setScanResult(true, "Check-in successful", "The booking was checked in.", {
        id: result && result.booking_id,
        status: result && result.status || "CHECKED_IN",
        checked_in_at: result && result.checked_in_at
      });
      ownerBookingsState.status = "idle";
    }).catch(function (error) {
      setScanResult(false, "Check-in failed", ownerCheckinErrorMessage(error));
    }).finally(function () {
      ownerCheckinPending = false;
      var input = document.getElementById("owner-qr-token");
      var button = document.querySelector("[data-owner-qr-submit]");
      if (input) input.disabled = false;
      if (button) { button.disabled = false; button.textContent = "Check in"; }
      updateScannerState();
    }).then(function () {
      if (succeeded && (qrScanner || scannerInstance)) return stopQrScanner();
    });
  }
  function updateScannerResult() {
    var host = document.querySelector("[data-scanner-result-host]");
    if (!host) return;
    if (!scanResult) { host.innerHTML = '<p class="text-secondary small" data-scan-result>No QR result yet.</p>'; return; }
    host.innerHTML = '<div class="alert ' + (scanResult.ok ? "alert-success" : "alert-danger") + '" role="status"><strong>' + esc(scanResult.title) + '</strong><p class="mb-1 mt-2">' + esc(scanResult.message) + '</p>' + scanResultBookingMarkup() + '</div>';
  }
  function updateScannerState(label) {
    var status = document.querySelector("[data-scanner-status]");
    if (status) {
      status.textContent = label || scannerState.toUpperCase();
      status.className = "qr-scanner-status qr-scanner-status--" + scannerState;
    }
    var start = document.querySelector("[data-scanner-start]");
    var stop = document.querySelector("[data-scanner-stop]");
    if (start) start.disabled = scannerStarting || ownerCheckinPending || ["loading", "scanning", "stopping"].indexOf(scannerState) >= 0 || !!scannerInstance || !!qrScanner;
    if (stop) stop.disabled = scannerState === "stopping" || (!scannerInstance && !qrScanner && !scannerStarting);
    var placeholder = document.querySelector(".qr-camera-placeholder");
    if (placeholder) placeholder.hidden = ["loading", "scanning", "stopping"].indexOf(scannerState) >= 0;
    var frame = document.querySelector(".qr-camera-frame");
    if (frame) {
      var idleFrame = ["idle", "success", "error"].indexOf(scannerState) >= 0 && !scannerInstance;
      frame.classList.toggle("qr-camera-frame--idle", idleFrame);
      frame.classList.toggle("qr-camera-frame--active", !idleFrame);
    }
  }
  function scannerErrorMessage(error) {
    var name = error && error.name || "";
    if (name === "NotAllowedError" || name === "PermissionDeniedError") return "Camera permission was denied. Allow camera access in your browser settings, then try again.";
    if (name === "NotFoundError" || name === "DevicesNotFoundError") return "No camera was found. Connect or enable a webcam, then try again.";
    if (name === "NotReadableError" || name === "TrackStartError" || name === "AbortError") return "The camera is busy or could not start. Close other apps using it, then try again.";
    if (location.protocol !== "https:" && location.hostname !== "localhost" && location.hostname !== "127.0.0.1") return "Camera access requires HTTPS or localhost.";
    return error && error.message ? error.message : "Could not start the camera. Check camera permission and try again.";
  }
  function releaseQrVideoTracks() {
    document.querySelectorAll("#qr-reader video").forEach(function (video) {
      var stream = video.srcObject;
      if (!stream || typeof stream.getTracks !== "function") return;
      stream.getTracks().forEach(function (track) { track.stop(); });
      video.srcObject = null;
    });
  }
  function startQrScanner() {
    if (scannerStarting || scannerStopPromise || ownerCheckinPending || ["loading", "scanning", "stopping"].indexOf(scannerState) >= 0) return;
    if (qrScanner || scannerInstance) {
      stopQrScanner().then(function (stopped) {
        if (stopped && currentRoute() === "qr-checkin") startQrScanner();
      });
      return;
    }
    if (!window.Html5Qrcode) { scannerState = "error"; scanResult = { ok: false, title: "Scanner library unavailable", message: window.Html5QrcodeLoadError || "html5-qrcode is still loading or could not be loaded. Reload the page and check the local Management Web files.", booking: null }; updateScannerState("ERROR"); updateScannerResult(); return; }
    scannerScanGate.reset();
    scannerStarting = true; scannerState = "loading"; scanResult = null; updateScannerState("STARTING - requesting camera permission"); updateScannerResult();
    var epoch = ++scannerEpoch;
    var activeScanner;
    try {
      activeScanner = new window.Html5Qrcode("qr-reader");
      scannerInstance = activeScanner;
    } catch (error) {
      scannerInstance = null; scannerStarting = false; scannerState = "error"; scanResult = { ok: false, title: "Scanner error", message: scannerErrorMessage(error), booking: null }; updateScannerState("ERROR"); updateScannerResult(); return;
    }
    scannerStartPromise = Promise.resolve().then(function () {
      if (scannerInstance !== activeScanner || epoch !== scannerEpoch) throw new Error("Camera start was cancelled.");
      return Promise.resolve().then(function () { return window.Html5Qrcode.getCameras(); }).then(function (devices) {
        if (scannerInstance !== activeScanner || epoch !== scannerEpoch) throw new Error("Camera start was cancelled.");
        if (!devices || !devices.length) { var missing = new Error("No camera was found. Connect or enable a webcam, then try again."); missing.name = "NotFoundError"; throw missing; }
        var selected = devices.find(function (device) { return /webcam|integrated|front|camera/i.test(device.label || ""); }) || devices[0];
        return activeScanner.start(selected.id, { fps: 10, qrbox: { width: 240, height: 240 }, aspectRatio: 4 / 3 }, function (decodedText) {
          var qrToken = String(decodedText || "").trim();
          if (epoch !== scannerEpoch || scannerInstance !== activeScanner || qrScanner !== activeScanner || scannerStopPromise || scannerState !== "scanning" || !scannerScanGate.tryBegin(qrToken)) return;
          submitOwnerCheckin(qrToken, true).then(function () { scannerScanGate.finish(); }, function () { scannerScanGate.finish(); });
        }, function () { });
      });
    }).then(function () {
      if (scannerInstance !== activeScanner || epoch !== scannerEpoch) return;
      qrScanner = activeScanner; scannerStarting = false; scannerState = "scanning"; updateScannerState("SCANNING");
    }).catch(function (error) {
      if (scannerInstance !== activeScanner || epoch !== scannerEpoch) return;
      if (error && error.message === "Camera start was cancelled.") { scannerState = "idle"; updateScannerState("IDLE"); return; }
      var message = scannerErrorMessage(error);
      var cleanup = Promise.resolve();
      if (activeScanner.isScanning || activeScanner.stateManager && activeScanner.stateManager.getState && activeScanner.stateManager.getState() === 2) {
        cleanup = Promise.resolve().then(function () { return activeScanner.stop(); });
      }
      return cleanup.then(function () {
        if (activeScanner.isScanning || activeScanner.stateManager && activeScanner.stateManager.getState && activeScanner.stateManager.getState() === 2) throw new Error("Scanner is still active.");
        releaseQrVideoTracks();
        return typeof activeScanner.clear === "function" ? activeScanner.clear() : undefined;
      }).then(function () {
        if (scannerInstance === activeScanner) scannerInstance = null;
        if (qrScanner === activeScanner) qrScanner = null;
        scannerStarting = false; scannerState = "error"; scanResult = { ok: false, title: "Camera error", message: message, booking: null }; updateScannerState("ERROR"); updateScannerResult();
      }).catch(function (cleanupError) {
        scannerStarting = false; scannerState = "error"; scanResult = { ok: false, title: "Camera cleanup error", message: message + " Camera cleanup failed: " + (cleanupError && cleanupError.message ? cleanupError.message : "unknown error") + ". Press Stop Camera to retry cleanup.", booking: null }; updateScannerState("ERROR"); updateScannerResult();
      });
    }).finally(function () { scannerStartPromise = null; updateScannerState(); });
  }
  function stopQrScanner() {
    if (scannerStopPromise) return scannerStopPromise;
    var current = qrScanner || scannerInstance;
    ++scannerEpoch;
    scannerScanGate.reset();
    if (!current) { scannerStarting = false; scannerState = "idle"; updateScannerState("IDLE"); return Promise.resolve(true); }
    scannerState = "stopping"; updateScannerState("STOPPING");
    scannerStopPromise = Promise.resolve().then(function () {
      return scannerStartPromise ? scannerStartPromise.then(function () { return true; }, function () { return false; }) : true;
    }).then(function (started) {
      if (!started) throw new Error("Scanner did not finish starting; camera cleanup must be retried.");
      if (current.isScanning || current.stateManager && current.stateManager.getState && current.stateManager.getState() === 2) return Promise.resolve(current.stop()).then(function () { return true; });
      return true;
    }).then(function (started) {
      if (!started) return false;
      if (current.isScanning || current.stateManager && current.stateManager.getState && current.stateManager.getState() === 2) throw new Error("Scanner did not stop; camera cleanup was not attempted.");
      releaseQrVideoTracks();
      return typeof current.clear === "function" ? current.clear() : undefined;
    }).then(function () {
      scannerInstance = null; qrScanner = null; scannerStarting = false; scannerState = "idle"; updateScannerState("IDLE"); return true;
    }).catch(function (error) {
      scannerState = "error"; scanResult = { ok: false, title: "Camera stop error", message: error && error.message ? error.message : "Could not stop the camera safely. Retry Stop Camera.", booking: null }; updateScannerState("ERROR"); updateScannerResult(); return false;
    }).finally(function () { scannerStopPromise = null; updateScannerState(); });
    return scannerStopPromise;
  }
  function vietnamCalendarDate(date) {
    var parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(date || new Date());
    var values = {};
    parts.forEach(function (part) { if (part.type !== "literal") values[part.type] = part.value; });
    return values.year + "-" + values.month + "-" + values.day;
  }
  function adminRevenueDateRange(filters) {
    var from = filters.date_from, to = filters.date_to;
    if (filters.preset === "custom" && (from || to)) { var singleDate = from || to; return { from: from || singleDate, to: to || singleDate }; }
    if (from && to) return { from: from, to: to };
    var current = vietnamCalendarDate(new Date()).split("-").map(Number);
    var start = new Date(Date.UTC(current[0], current[1] - 1, current[2]));
    var end = new Date(start.getTime());
    if (filters.preset === "day") {
      // Same HCMC calendar day.
    } else if (filters.preset === "week") {
      var mondayOffset = (start.getUTCDay() + 6) % 7;
      start.setUTCDate(start.getUTCDate() - mondayOffset);
      end = new Date(start.getTime()); end.setUTCDate(end.getUTCDate() + 6);
    } else if (filters.preset === "year") {
      start = new Date(Date.UTC(current[0], 0, 1));
      end = new Date(Date.UTC(current[0], 11, 31));
    } else {
      start = new Date(Date.UTC(current[0], current[1] - 1, 1));
      end = new Date(Date.UTC(current[0], current[1], 0));
    }
    function iso(date) { return date.getUTCFullYear() + "-" + String(date.getUTCMonth() + 1).padStart(2, "0") + "-" + String(date.getUTCDate()).padStart(2, "0"); }
    return { from: from || iso(start), to: to || iso(end) };
  }
  function ownerRevenueDateRange(filters) {
    if (filters.preset === "custom" && (filters.date_from || filters.date_to)) { var singleDate = filters.date_from || filters.date_to; return { from: filters.date_from || singleDate, to: filters.date_to || singleDate }; }
    return adminRevenueDateRange(filters);
  }
  function paymentPaidAtMillis(value) {
    return window.ManagementDateTime.parseInstantMilliseconds(value);
  }
  function paymentVietnamDate(value) {
    var millis = paymentPaidAtMillis(value);
    if (!Number.isFinite(millis)) return "";
    return vietnamCalendarDate(new Date(millis));
  }
  function paymentVietnamDateTime(value) {
    return window.ManagementDateTime.formatInstant(value) || "Unavailable";
  }
  function paymentAmountMinor(value) {
    var match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(String(value));
    if (!match) return null;
    return BigInt(match[1]) * 100n + BigInt((match[2] || "").padEnd(2, "0"));
  }
  function formatPaymentTotal(minorUnits) {
    var whole = minorUnits / 100n;
    var fraction = String(minorUnits % 100n).padStart(2, "0").replace(/0+$/, "");
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(whole) + (fraction ? "." + fraction : "") + " VND";
  }
  function csvCell(value) {
    var text = String(value === undefined || value === null ? "" : value);
    // Prevent spreadsheet formula execution when exported values are opened in Excel.
    if (/^[\s]*[=+@\-]/.test(text)) text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
  }
  function downloadRevenueCsv(payments, filename) {
    var columns = ["Payment", "Booking", "Method", "Paid at (Vietnam)", "Status", "Amount (VND)"];
    var rows = [columns].concat((payments || []).filter(function (payment) {
      return payment && payment.status === "SUCCESS" && payment.paid_at && paymentAmountMinor(payment.amount) !== null;
    }).map(function (payment) {
      return [payment.payment_code || payment.id, payment.booking_id, payment.method || "", paymentVietnamDateTime(payment.paid_at), payment.status, payment.amount];
    }));
    var csv = "\ufeff" + rows.map(function (row) { return row.map(csvCell).join(","); }).join("\r\n");
    var blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    var url = window.URL.createObjectURL(blob);
    var link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.style.display = "none";
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(function () { window.URL.revokeObjectURL(url); }, 0);
  }
  function fetchAllOwnerRevenuePayments(offset, items, seen, venueId, range) {
    return window.OwnerBookingsApi.paymentList({ venue_id: venueId, date_from: range.from, date_to: range.to, status: "SUCCESS", offset: offset, limit: 100 }).then(function (page) {
      if (!Array.isArray(page) || page.length > 100) throw new Error("Payment Service returned an unexpected transaction list.");
      page.forEach(function (payment) {
        var id = String(payment && payment.id);
        if (!payment || !Number.isInteger(Number(payment.id)) || seen.has(id)) throw new Error("Payment records changed while the export was loading. Retry the export.");
        if (payment.status !== "SUCCESS" || !payment.paid_at || paymentAmountMinor(payment.amount) === null) throw new Error("Payment Service returned an incomplete successful transaction. The export cannot be verified.");
        seen.add(id);
        items.push(payment);
      });
      return page.length === 100 ? fetchAllOwnerRevenuePayments(offset + page.length, items, seen, venueId, range) : items;
    });
  }
  function fetchOwnerRevenueExport(range) {
    var venues = revenueSummaryFilters.venue_id === "all"
      ? ownerRevenueVenuesState.items
      : ownerRevenueVenuesState.items.filter(function (venue) { return String(venue.id) === String(revenueSummaryFilters.venue_id); });
    if (!venues.length) return Promise.reject(new Error("No verified Owner venues are available for this export."));
    return Promise.all(venues.map(function (venue) {
      return fetchAllOwnerRevenuePayments(0, [], new Set(), String(venue.id), range);
    })).then(function (lists) {
      var seen = new Set();
      var all = [].concat.apply([], lists);
      all.forEach(function (payment) {
        var id = String(payment.id);
        if (seen.has(id)) throw new Error("The export contains a duplicate Payment record and cannot be verified.");
        seen.add(id);
      });
      return all;
    });
  }
  function fetchAllAdminPayments(offset, items, seen, filters) {
    var options = Object.assign({ offset: offset, limit: 100 }, filters || {});
    return window.AdminManagementApi.listPayments(options).then(function (page) {
      page.forEach(function (payment) {
        var id = String(payment && payment.id);
        if (!payment || !Number.isInteger(Number(payment.id)) || seen.has(id)) throw new Error("Payment records changed while the report was loading. Refresh and try again.");
        if (payment.status === "SUCCESS" && (paymentAmountMinor(payment.amount) === null || !payment.paid_at || !Number.isFinite(paymentPaidAtMillis(payment.paid_at)))) {
          throw new Error("Payment Service returned an incomplete successful payment record. The report cannot be verified.");
        }
        seen.add(id);
        items.push(payment);
      });
      return page.length === 100 ? fetchAllAdminPayments(offset + page.length, items, seen, filters) : items;
    });
  }
  function fetchAllAdminUsers(page, items, seen) {
    return window.AdminManagementApi.listUsers({ page: page, page_size: 99 }).then(function (result) {
      result.items.forEach(function (user) {
        var id = String(user && user.id);
        if (!user || !Number.isInteger(Number(user.id)) || seen.has(id)) throw new Error("User records changed while the dashboard was loading. Refresh and try again.");
        seen.add(id);
        items.push(user);
      });
      return result.has_next ? fetchAllAdminUsers(page + 1, items, seen) : items;
    });
  }
  function fetchAllAdminBookings(page, items, seen) {
    return window.AdminManagementApi.listBookings({ page: page, page_size: 99 }).then(function (result) {
      result.items.forEach(function (booking) {
        var id = String(booking && booking.id);
        if (!booking || !Number.isInteger(Number(booking.id)) || seen.has(id)) throw new Error("Booking records changed while the dashboard was loading. Refresh and try again.");
        seen.add(id);
        items.push(booking);
      });
      return result.has_next ? fetchAllAdminBookings(page + 1, items, seen) : items;
    });
  }
  function loadAdminOverview(force) {
    if (dataMode !== "api" || !authUser || authUser.role !== "ADMIN") return Promise.resolve();
    if (adminOverviewState.status === "loading") return Promise.resolve();
    if (!force && adminOverviewState.status !== "idle") return Promise.resolve();
    var requestId = adminOverviewState.requestId + 1;
    adminOverviewState = { status: "loading", data: null, error: "", requestId: requestId };
    render();
    return Promise.all([
      loadAdminCatalogueSummary(force),
      fetchAllAdminUsers(1, [], new Set()),
      fetchAllAdminBookings(1, [], new Set()),
      fetchAllAdminPayments(0, [], new Set())
    ]).then(function (results) {
      if (adminOverviewState.requestId !== requestId) return;
      if (adminCatalogueSummary.status !== "loaded") throw new Error(adminCatalogueSummary.error || "Court catalogue totals are unavailable.");
      var payments = results[3].filter(function (payment) { return payment.status === "SUCCESS"; });
      var revenue = payments.reduce(function (total, payment) {
        var amount = paymentAmountMinor(payment.amount);
        if (amount === null) throw new Error("Payment Service returned an invalid successful payment amount.");
        return total + amount;
      }, 0n);
      adminOverviewState = {
        status: "loaded", data: {
          accounts: results[1].length,
          owners: results[1].filter(function (user) { return user.role === "OWNER"; }).length,
          venues: adminCatalogueSummary.data.venues.total,
          courts: adminCatalogueSummary.data.courts.total,
          bookings: results[2].length,
          successfulRevenue: revenue
        }, error: "", requestId: requestId
      };
    }).catch(function (error) {
      if (adminOverviewState.requestId === requestId) adminOverviewState = { status: "error", data: null, error: adminApiErrorMessage(error, "list"), requestId: requestId };
    }).finally(function () {
      if (adminOverviewState.requestId === requestId && currentRoute() === "admin-dashboard") render();
    });
  }
  function loadAdminRevenue() {
    if (!authUser || authUser.role !== "ADMIN" || !window.AdminManagementApi) return Promise.resolve();
    var range = adminRevenueDateRange(adminRevenueFilters);
    var requestId = ++adminRevenueState.requestId;
    adminRevenueState = { status: "loading", items: [], error: "", requestId: requestId };
    render();
    return fetchAllAdminPayments(0, [], new Set(), { date_from: range.from, date_to: range.to }).then(function (items) {
      if (adminRevenueState.requestId !== requestId) return;
      adminRevenueState = { status: "loaded", items: items, error: "", requestId: requestId };
    }).catch(function (error) {
      if (adminRevenueState.requestId === requestId) adminRevenueState = { status: "error", items: [], error: adminApiErrorMessage(error, "list"), requestId: requestId };
    }).finally(function () {
      if (adminRevenueState.requestId === requestId && currentRoute() === "admin-revenue") render();
    });
  }
  function adminRevenuePage() {
    var range = adminRevenueDateRange(adminRevenueFilters);
    var body = '<div class="panel-body text-secondary" role="status">Select a period to load successful Payment records.</div>';
    var actions = '<div class="page-heading-actions"><button class="btn btn-outline-secondary" type="button" data-admin-revenue-refresh ' + (adminRevenueState.status === "loading" ? "disabled" : "") + '>Refresh</button><button class="btn btn-outline-success" type="button" data-admin-revenue-export ' + (adminRevenueState.status !== "loaded" ? "disabled" : "") + '>Export CSV</button></div>';
    if (adminRevenueState.status === "idle" || adminRevenueState.status === "loading") body = '<div class="panel-body" role="status">Loading Payment records…</div>';
    else if (adminRevenueState.status === "error") body = '<div class="panel-body"><div class="alert alert-warning mb-0" role="alert">' + esc(adminRevenueState.error) + '</div></div>';
    else if (adminRevenueState.status === "loaded") {
      var payments = adminRevenueState.items.filter(function (payment) {
        var paidDate = paymentVietnamDate(payment.paid_at);
        return payment.status === "SUCCESS" && paidDate && paidDate >= range.from && paidDate <= range.to;
      }).sort(function (a, b) { return paymentPaidAtMillis(b.paid_at) - paymentPaidAtMillis(a.paid_at); });
      var totalMinor = payments.reduce(function (sum, payment) { return sum + paymentAmountMinor(payment.amount); }, 0n);
      var transactions = payments.length ? '<div class="table-wrap"><table class="table revenue-table"><thead><tr><th>Payment</th><th>Booking</th><th>Method</th><th>Paid at (Vietnam)</th><th>Status</th><th>Amount</th></tr></thead><tbody>' + payments.map(function (payment) {
        return '<tr><td class="table-primary-text">' + esc(payment.payment_code || payment.id) + '</td><td>' + esc(payment.booking_id) + '</td><td>' + esc(payment.method || "Unknown") + '</td><td>' + esc(paymentVietnamDateTime(payment.paid_at)) + '</td><td>' + statusBadge(payment.status) + '</td><td>' + esc(formatBookingAmount(Number(payment.amount))) + '</td></tr>';
      }).join("") + '</tbody></table></div>' : '<div class="panel-body text-secondary" role="status">No successful payments were recorded for this period.</div>';
      body = '<div class="panel-body"><div class="content-grid"><article class="stat-card"><div class="stat-top"><span class="stat-label">Successful payments</span></div><div class="stat-value">' + payments.length + '</div></article><article class="stat-card"><div class="stat-top"><span class="stat-label">Recognized revenue</span></div><div class="stat-value">' + esc(formatPaymentTotal(totalMinor)) + '</div></article></div><p class="small text-secondary mt-3">Payment records from the Payment Service · ' + apiDate(range.from) + ' through ' + apiDate(range.to) + ' (Vietnam calendar dates).</p>' + transactions + '</div>';
    }
    var presets = [["day", "Daily"], ["week", "Weekly"], ["month", "Monthly"], ["year", "Yearly"]].map(function (item) {
      return '<button class="btn btn-sm ' + (adminRevenueFilters.preset === item[0] ? "btn-success" : "btn-outline-secondary") + ' no-print" type="button" data-admin-revenue-preset="' + item[0] + '" ' + (adminRevenueState.status === "loading" ? "disabled" : "") + '>' + item[1] + '</button>';
    }).join("");
    var filters = '<div class="toolbar no-print admin-revenue-filter-toolbar"><div class="d-flex flex-wrap gap-2" role="group" aria-label="Revenue date presets">' + presets + '</div>' + calendarPickerMarkup("admin-revenue-from", "Date from", adminRevenueFilters.preset === "custom" ? adminRevenueFilters.date_from : range.from, { emptyLabel: "Date from" }) + calendarPickerMarkup("admin-revenue-to", "Date to", adminRevenueFilters.preset === "custom" ? adminRevenueFilters.date_to : range.to, { emptyLabel: "Date to" }) + '</div>';
    return heading("admin-revenue", actions) + panel("System revenue", filters + body, "Successful payments only · recognized by Payment.paid_at");
  }
  function loadOwnerRevenueReport() {
    var venueId = revenueSummaryFilters.venue_id;
    if (venueId !== "all" && !/^[1-9][0-9]*$/.test(venueId)) {
      revenueSummaryState = { status: "error", data: null, error: "Choose one of your venues or All venues." };
      ownerRevenuePaymentsState = { status: "idle", items: [], hasMore: false, error: "" };
      render();
      return Promise.resolve();
    }
    var range = ownerRevenueDateRange(revenueSummaryFilters);
    revenueSummaryFilters.date_from = range.from;
    revenueSummaryFilters.date_to = range.to;
    revenueSummaryState = { status: "loading", data: null, error: "" };
    ownerRevenuePaymentsState = { status: "loading", items: [], hasMore: false, error: "" };
    render();
    var venues = venueId === "all" ? ownerRevenueVenuesState.items : ownerRevenueVenuesState.items.filter(function (venue) { return String(venue.id) === venueId; });
    var requestedVenues = venueId === "all" ? venues : venues.slice(0, 1);
    if (venueId !== "all" && !requestedVenues.length) {
      revenueSummaryState = { status: "error", data: null, error: "Choose a venue from your verified venue list." };
      ownerRevenuePaymentsState = { status: "error", items: [], hasMore: false, error: "" };
      render();
      return Promise.resolve();
    }
    return Promise.all(requestedVenues.map(function (venue) {
      return Promise.all([
        window.OwnerBookingsApi.revenue({ venue_id: venue.id, date_from: range.from, date_to: range.to }),
        venueId === "all"
          ? fetchAllOwnerRevenuePayments(0, [], new Set(), String(venue.id), range)
          : window.OwnerBookingsApi.paymentList({ venue_id: venue.id, date_from: range.from, date_to: range.to, status: "SUCCESS", offset: 0, limit: 51 })
      ]).then(function (result) { return { summary: result[0], payments: result[1] }; });
    })).then(function (results) {
      var payments = [].concat.apply([], results.map(function (result) { return result.payments; }));
      var ids = new Set();
      payments.forEach(function (payment) {
        var id = String(payment && payment.id);
        if (!payment || !Number.isInteger(Number(payment.id)) || ids.has(id)) throw new Error("Payment Service returned duplicate or malformed records.");
        ids.add(id);
      });
      var summary = results.reduce(function (total, result) {
        total.successful_payment_count += Number(result.summary.successful_payment_count) || 0;
        total.total_revenue += Number(result.summary.total_revenue) || 0;
        return total;
      }, { successful_payment_count: 0, total_revenue: 0, currency: "VND" });
      revenueSummaryState = { status: "loaded", data: summary, error: "" };
      ownerRevenuePaymentsState = { status: "loaded", items: payments.slice(0, venueId === "all" ? payments.length : 50), hasMore: venueId !== "all" && payments.length > 50, error: "" };
    }).catch(function (error) {
      var message = error && error.status === 403 ? "This account does not manage the selected venue." : error && error.status === 503 ? "Booking or Payment Service is unavailable; ownership or revenue could not be verified." : (error && error.message) || "Could not load verified Payment records for this venue.";
      revenueSummaryState = { status: "error", data: null, error: message };
      ownerRevenuePaymentsState = { status: "error", items: [], hasMore: false, error: message };
    }).finally(render);
  }
  function loadOwnerRevenueVenues() {
    if (ownerRevenueVenuesState.status === "loading") return;
    ownerRevenueVenuesState = { status: "loading", items: ownerRevenueVenuesState.items, error: "" };
    render();
    window.CourtApi.get("/api/v1/owner/venues").then(function (venues) {
      if (!Array.isArray(venues)) throw new Error("Court Service returned an unexpected venue list.");
      ownerRevenueVenuesState = { status: "loaded", items: venues, error: "" };
      revenueSummaryFilters.venue_id = "all";
      loadOwnerRevenueReport();
    }).catch(function () {
      ownerRevenueVenuesState = { status: "error", items: [], error: "Your venues could not be loaded. Retry before viewing revenue." };
    }).finally(function () { if (currentRoute() === "revenue") render(); });
  }
  function loadMoreOwnerRevenuePayments() {
    if (ownerRevenuePaymentsState.status !== "loaded" || !ownerRevenuePaymentsState.hasMore) return;
    var range = ownerRevenueDateRange(revenueSummaryFilters);
    var offset = ownerRevenuePaymentsState.items.length;
    ownerRevenuePaymentsState = Object.assign({}, ownerRevenuePaymentsState, { status: "loading-more" });
    render();
    window.OwnerBookingsApi.paymentList({ venue_id: revenueSummaryFilters.venue_id, date_from: range.from, date_to: range.to, status: "SUCCESS", offset: offset, limit: 51 }).then(function (items) {
      if (!Array.isArray(items)) throw new Error("Payment Service returned an unexpected transaction list.");
      ownerRevenuePaymentsState = { status: "loaded", items: ownerRevenuePaymentsState.items.concat(items.slice(0, 50)), hasMore: items.length > 50, error: "" };
    }).catch(function () {
      ownerRevenuePaymentsState = Object.assign({}, ownerRevenuePaymentsState, { status: "loaded", error: "More transactions could not be loaded." });
    }).finally(render);
  }
  function revenuePage() {
    var state = revenueSummaryState;
    var range = ownerRevenueDateRange(revenueSummaryFilters);
    var presets = [["day", "Today"], ["week", "This week"], ["month", "This month"], ["year", "This year"]].map(function (item) { return '<button class="btn btn-sm ' + (revenueSummaryFilters.preset === item[0] ? "btn-success" : "btn-outline-secondary") + '" type="button" data-owner-revenue-preset="' + item[0] + '">' + item[1] + '</button>'; }).join("");
    var venueOptions = ownerRevenueVenuesState.items.map(function (venue) { return '<option value="' + esc(venue.id) + '" ' + (String(venue.id) === String(revenueSummaryFilters.venue_id) ? "selected" : "") + '>' + esc(venue.name) + '</option>'; }).join("");
    var venuePicker = '<label class="visually-hidden" for="revenue-venue-id">Venue</label><select class="form-select" id="revenue-venue-id" required ' + (ownerRevenueVenuesState.status !== "loaded" ? "disabled" : "") + '><option value="all" ' + (revenueSummaryFilters.venue_id === "all" ? "selected" : "") + '>All venues</option>' + venueOptions + '</select>' + (ownerRevenueVenuesState.status === "error" ? '<button class="btn btn-outline-secondary" type="button" data-owner-revenue-venues-retry>Retry venues</button>' : '');
    var fromValue = revenueSummaryFilters.preset === "custom" ? revenueSummaryFilters.date_from : range.from;
    var toValue = revenueSummaryFilters.preset === "custom" ? revenueSummaryFilters.date_to : range.to;
    var filters = '<form class="toolbar" data-revenue-form>' + venuePicker + '<div class="d-flex flex-wrap gap-2" role="group" aria-label="Revenue date presets">' + presets + '</div>' + calendarPickerMarkup("owner-revenue-from", "Date from", fromValue, { emptyLabel: "Date from" }) + calendarPickerMarkup("owner-revenue-to", "Date to", toValue, { emptyLabel: "Date to" }) + '<button class="btn btn-success" type="submit" ' + (state.status === "loading" || ownerRevenueVenuesState.status !== "loaded" ? "disabled" : "") + '>View revenue</button></form>';
    var body = '<div class="panel-body text-secondary">Choose a venue and date range to load verified revenue.</div>';
    if (state.status === "loading") body = '<div class="panel-body" role="status">Loading revenue summary…</div>';
    else if (state.status === "error") body = '<div class="panel-body"><div class="alert alert-warning mb-0" role="alert">' + esc(state.error) + ' <button class="btn btn-sm btn-outline-secondary" type="button" data-owner-revenue-retry>Retry</button></div></div>';
    else if (state.status === "loaded" && state.data) {
      var transactionRows = ownerRevenuePaymentsState.items.map(function (payment) {
        return '<tr><td>' + esc(payment.payment_code) + '</td><td>#' + esc(payment.booking_id) + '</td><td>' + esc(payment.method) + '</td><td>' + esc(paymentVietnamDateTime(payment.paid_at)) + '</td><td>' + statusBadge(payment.status) + '</td><td>' + esc(formatBookingAmount(Number(payment.amount))) + '</td></tr>';
      }).join("");
      var table = transactionRows ? '<div class="table-wrap mt-3"><table class="table"><thead><tr><th>Payment</th><th>Booking</th><th>Method</th><th>Paid at (Vietnam)</th><th>Status</th><th>Amount</th></tr></thead><tbody>' + transactionRows + '</tbody></table></div>' : '<p class="text-secondary mt-3" role="status">No Payment transactions in this period.</p>';
      body = '<div class="panel-body"><div class="content-grid"><article class="stat-card"><div class="stat-top"><span class="stat-label">Successful payments</span></div><div class="stat-value">' + esc(state.data.successful_payment_count) + '</div></article><article class="stat-card"><div class="stat-top"><span class="stat-label">Recognized revenue</span></div><div class="stat-value">' + esc(formatBookingAmount(Number(state.data.total_revenue))) + '</div></article></div><p class="text-secondary small mt-3 mb-0">Revenue comes from Payment records with SUCCESS status and their paid_at time · ' + apiDate(range.from) + ' through ' + apiDate(range.to) + ' (Vietnam dates).</p>' + table + (ownerRevenuePaymentsState.hasMore ? '<button class="btn btn-outline-secondary mt-3" type="button" data-owner-revenue-more ' + (ownerRevenuePaymentsState.status === "loading-more" ? "disabled" : "") + '>' + (ownerRevenuePaymentsState.status === "loading-more" ? "Loading…" : "Load more transactions") + '</button>' : '') + (ownerRevenuePaymentsState.error ? '<p class="text-warning small mt-2" role="status">' + esc(ownerRevenuePaymentsState.error) + '</p>' : '') + '</div>';
    }
    var actions = '<div class="page-heading-actions"><button class="btn btn-outline-success" type="button" data-owner-revenue-export ' + (state.status !== "loaded" || ownerRevenuePaymentsState.status === "loading-more" ? "disabled" : "") + '>Export</button><button class="btn btn-outline-secondary" type="button" data-owner-revenue-refresh ' + (state.status === "loading" ? "disabled" : "") + '>Refresh</button></div>';
    return heading("revenue", actions) + panel("Revenue overview", filters + body, "Payment Service is the source for completed transaction totals and history.");
  }
  function peoplePage() {
    if (dataMode !== "demo") {
      var apiToolbar = '<div class="toolbar admin-filter-toolbar"><input class="form-control" type="search" data-admin-user-q value="' + esc(adminUsersFilters.q) + '" placeholder="Search name or email" aria-label="Search users"><select class="form-select" data-admin-user-role aria-label="Filter role"><option value="">All roles</option>' + ["CUSTOMER", "OWNER", "ADMIN"].map(function (role) { return '<option value="' + role + '" ' + (adminUsersFilters.role === role ? "selected" : "") + '>' + role + '</option>'; }).join("") + '</select><select class="form-select" data-admin-user-active aria-label="Filter account status"><option value="">All statuses</option><option value="true" ' + (adminUsersFilters.is_active === "true" ? "selected" : "") + '>Active</option><option value="false" ' + (adminUsersFilters.is_active === "false" ? "selected" : "") + '>Inactive</option></select></div>';
      var usersContent = adminListState(adminUsersState);
      if (adminUsersState.status === "loaded" && adminUsersState.data.items.length) {
        var userRows = adminUsersState.data.items.map(function (user) {
          var isSelf = Number(user.id) === Number(authUser.id);
          var statusAction = isSelf ? '<button class="btn btn-sm btn-outline-secondary" disabled title="You cannot change your own account status">Current account</button>' : '<button class="btn btn-sm ' + (user.is_active ? "btn-outline-danger" : "btn-outline-success") + '" type="button" data-admin-user-status data-user-id="' + esc(user.id) + '" data-active="' + String(!!user.is_active) + '">' + (user.is_active ? "Deactivate" : "Activate") + '</button>';
          var roleAction = '<select class="form-select form-select-sm" data-admin-user-role-value data-user-id="' + esc(user.id) + '" aria-label="Role for ' + esc(user.email) + '" ' + (isSelf ? 'disabled' : '') + '>' + ["CUSTOMER", "OWNER", "ADMIN"].map(function (role) { return '<option value="' + role + '" ' + (user.role === role ? "selected" : "") + '>' + role + '</option>'; }).join("") + '</select><button class="btn btn-sm btn-outline-primary" type="button" data-admin-user-role-save data-user-id="' + esc(user.id) + '" ' + (isSelf ? 'disabled' : '') + '>Save role</button>';
          return '<tr><td>' + esc(user.id) + '</td><td class="table-primary-text">' + esc(user.full_name) + '</td><td>' + esc(user.email) + '</td><td>' + esc(user.role) + '</td><td>' + (user.is_active ? badge("Active") : badge("Inactive")) + '</td><td>' + esc(formatInstant(user.created_at) || "Unavailable") + '</td><td class="table-actions"><div class="table-action-group admin-user-actions"><button class="btn btn-sm btn-outline-secondary" type="button" data-admin-user-detail="' + esc(user.id) + '">Details</button>' + statusAction + roleAction + '</div></td></tr>';
        }).join("");
        usersContent = '<div class="table-wrap"><table class="table admin-data-table"><thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead><tbody>' + userRows + '</tbody></table></div>' + adminPagination("users", adminUsersState.data);
      }
      return heading("people") + panel("Users & Owners", apiToolbar + usersContent, "Account directory · API data");
    }
    var rows = data.people.map(function (row) {
      var accountId = row[0] || "";
      return '<tr data-account-row data-role="' + esc(row[3]) + '" data-status="' + esc(row[5]) + '"><td class="account-id">' + esc(accountId || "ID unavailable") + '</td><td class="table-primary-text">' + esc(row[1]) + '</td><td>' + esc(row[2]) + '</td><td>' + esc(row[3]) + '</td><td>' + esc(row[4]) + '</td><td>' + badge(row[5]) + '</td><td class="table-actions"><div class="table-action-group"><button class="btn btn-sm btn-outline-secondary" type="button" data-account-detail="' + esc(accountId) + '">Details</button></div></td></tr>';
    }).join("");
    var accountStats = demoAccountStats();
    return heading("people") + demoNotice("Sample accounts are shown for preview only. Changes are not saved.") +
      stats("people", accountStats) +
      panel("Account directory", '<div class="toolbar"><div class="input-group search-field"><span class="input-group-text bg-white border-end-0"><i class="bi bi-search"></i></span><input class="form-control border-start-0" data-table-search type="search" placeholder="Search name, email or ID" aria-label="Search accounts"></div><select class="form-select" data-account-role><option value="">All roles</option><option>User</option><option>Court Owner</option></select><select class="form-select" data-account-status><option value="">All statuses</option><option>Active</option><option>Pending</option><option>Inactive</option></select></div>' +
        '<div class="table-wrap"><table class="table"><thead><tr><th>ID</th><th>Name</th><th>Email</th><th>Role</th><th>Joined</th><th>Status</th><th>Actions</th></tr></thead><tbody id="admin-account-rows">' + rows + '</tbody></table></div><div class="table-foot"><span data-account-count>Showing ' + data.people.length + ' of ' + data.people.length + ' Demo accounts</span></div>', "Demo records only");
  }
  function profilePage(active, admin) {
    var demo = !authUser;
    var name = authUser ? (authUser.full_name || authUser.email || "Account") : (admin ? "Admin User" : "Nguyen Van A");
    var email = authUser ? (authUser.email || "—") : (admin ? "admin@example.test" : "owner@example.test");
    var role = authUser ? authUser.role : (admin ? "ADMIN" : "OWNER");
    var accountId = authUser ? authUser.id : (admin ? "ADM-0001" : "OWN-0108");
    var isActive = authUser ? !!authUser.is_active : true;
    var initials = name.split(/\s+/).map(function (part) { return part.charAt(0); }).join("").slice(0, 2).toUpperCase();
    var account = '<section class="settings-card account-settings-card"><div class="settings-card-heading"><div><h2>Account Information</h2><p>' + (demo ? "Sample account for Demo Mode." : "Your signed-in account details.") + '</p></div></div>' +
      '<div class="settings-identity"><span class="avatar settings-avatar">' + esc(initials) + '</span><div class="settings-identity-copy"><h3>' + esc(name) + '</h3><p>' + esc(email) + '</p></div></div>' +
      '<dl class="settings-account-details"><div><dt>Role</dt><dd>' + esc(role) + '</dd></div><div><dt>Account ID</dt><dd>' + esc(accountId) + '</dd></div><div><dt>Status</dt><dd><span class="badge-soft ' + (isActive ? '' : 'danger') + '">' + (isActive ? "Active" : "Inactive") + '</span></dd></div></dl>' +
      (demo ? '' : '<form class="settings-profile-form" data-profile-form><label class="form-label" for="management-profile-name">Full name</label><input class="form-control" id="management-profile-name" name="full_name" maxlength="120" value="' + esc(authUser.full_name || '') + '" required><label class="form-label mt-3" for="management-profile-phone">Mobile phone</label><input class="form-control" id="management-profile-phone" name="phone" type="tel" maxlength="32" value="' + esc(authUser.phone || '') + '" placeholder="0912345678"><div class="d-flex align-items-center gap-3 mt-3"><button class="btn btn-success" type="submit">Save profile</button><span class="small text-secondary" data-profile-message role="status" aria-live="polite"></span></div></form>') + '</section>';
    var selectedTheme = window.ManagementTheme.get();
    var appearance = '<section class="settings-card appearance-settings-card"><div class="settings-card-heading"><div><h2>Appearance</h2><p>Choose a theme for the management workspace.</p></div><i class="bi bi-palette settings-section-icon" aria-hidden="true"></i></div><div class="settings-theme-options" role="group" aria-label="Color theme"><button type="button" class="settings-theme-choice" data-theme-choice="light" aria-pressed="' + (selectedTheme === "light") + '"><i class="bi bi-sun" aria-hidden="true"></i><span>Light</span></button><button type="button" class="settings-theme-choice" data-theme-choice="dark" aria-pressed="' + (selectedTheme === "dark") + '"><i class="bi bi-moon-stars" aria-hidden="true"></i><span>Dark</span></button></div><p class="settings-theme-feedback" role="status" data-theme-status>Theme preference is saved on this device.</p></section>';
    return heading(active) + '<div class="settings-layout">' + account + appearance + '</div>';
  } function pageFor(active) {
    if (active === "dashboard" || active === "admin-dashboard") return dashboard(active);
    if (active === "venues" || active === "admin-venues") return venuePage(active, active === "admin-venues");
    if (active === "schedule" || active === "admin-schedule") return schedulePage(active === "admin-schedule");
    if (active === "owner-bookings") return bookingPage(active, false);
    if (active === "admin-bookings") return bookingPage(active, true);
    if (active === "qr-checkin") return checkinPage(active, false);
    if (active === "checkins") return checkinPage(active, true);
    if (active === "reviews" || active === "admin-reviews") return window.ManagementReviews.render(active);
    if (active === "revenue") return revenuePage();
    if (active === "admin-revenue") return adminRevenuePage();
    if (active === "people") return peoplePage();
    if (active === "owner-profile") return profilePage(active, false);
    if (active === "admin-profile") return profilePage(active, true);
    return dashboard("dashboard");
  }
  function toast(message) {
    var host = document.getElementById("toast-area");
    var node = document.createElement("div");
    if (!host) {
      host = document.createElement("div");
      host.id = "toast-area";
      document.body.appendChild(host);
    }
    if (!window.bootstrap || !window.bootstrap.Toast) {
      node.className = "alert alert-info";
      node.setAttribute("role", "status");
      node.textContent = message;
      host.appendChild(node);
      window.setTimeout(function () { node.remove(); }, 2600);
      return;
    }
    node.className = "toast align-items-center border-0";
    node.setAttribute("role", "status");
    node.innerHTML = '<div class="d-flex"><div class="toast-body"><i class="bi bi-info-circle text-success me-2"></i>' + esc(message) + '</div><button type="button" class="btn-close me-2 m-auto" data-bs-dismiss="toast" aria-label="Close"></button></div>';
    host.appendChild(node);
    var instance = new window.bootstrap.Toast(node, { delay: 2600 });
    node.addEventListener("hidden.bs.toast", function () { node.remove(); });
    instance.show();
  }
  function filterRows() {
    var search = (document.querySelector("[data-table-search]") || {}).value || "";
    var status = (document.querySelector("[data-status-filter]") || {}).value || "";
    var accountRole = (document.querySelector("[data-account-role]") || {}).value || "";
    var accountStatus = (document.querySelector("[data-account-status]") || {}).value || "";
    var visibleAccounts = 0;
    document.querySelectorAll(".table tbody tr").forEach(function (row) {
      var matches = row.innerText.toLowerCase().indexOf(search.toLowerCase()) >= 0 &&
        (!status || row.innerText.toLowerCase().indexOf(status.toLowerCase()) >= 0) &&
        (!row.hasAttribute("data-account-row") || ((!accountRole || row.dataset.role === accountRole) && (!accountStatus || row.dataset.status === accountStatus)));
      row.hidden = !matches;
      if (matches && row.hasAttribute("data-account-row")) visibleAccounts += 1;
    });
    var count = document.querySelector("[data-account-count]");
    if (count) count.textContent = "Showing " + visibleAccounts + " of " + data.people.length + " Demo accounts";
    var filteredCount = document.querySelector("[data-filter-count]");
    if (filteredCount) {
      var visibleRows = Array.prototype.filter.call(document.querySelectorAll(".table tbody tr"), function (row) { return !row.hidden; }).length;
      filteredCount.textContent = "Showing " + visibleRows + " records";
    }
  }
  function applyRegistryFilters() {
    var searchInput = document.querySelector("[data-registry-search]");
    var query = (searchInput && searchInput.value || "").trim().toLowerCase();
    if (registryTab === "sports") sportSearch = searchInput ? searchInput.value : sportSearch;
    if (registryTab === "venues") venueSearch = searchInput ? searchInput.value : venueSearch;
    if (registryTab === "courts") courtSearch = searchInput ? searchInput.value : courtSearch;
    var sportFilter = document.querySelector("[data-registry-sport-filter]");
    var activeFilter = document.querySelector("[data-registry-active-filter], [data-registry-status]");
    var venueFilter = document.querySelector("[data-registry-venue-filter]");
    if (sportFilter) registryFilters.sportId = sportFilter.value;
    if (activeFilter) registryFilters.active = activeFilter.value;
    if (venueFilter) registryFilters.venueId = venueFilter.value;
    var visible = 0;
    var rows = document.querySelectorAll("[data-registry-row]");
    rows.forEach(function (row) {
      var show = row.dataset.search.indexOf(query) >= 0;
      if (registryTab === "sports" || registryTab === "venues") show = show && (!registryFilters.active || row.dataset.active === registryFilters.active);
      if (registryTab === "venues") show = show && (!registryFilters.sportId || row.dataset.sportIds.indexOf("|" + registryFilters.sportId + "|") >= 0);
      if (registryTab === "courts") show = show && (!registryFilters.sportId || row.dataset.sportId === registryFilters.sportId) &&
        (!registryFilters.active || row.dataset.active === registryFilters.active) &&
        (!registryFilters.venueId || row.dataset.venueId === registryFilters.venueId);
      row.hidden = !show;
      if (show) visible += 1;
    });
    var empty = document.querySelector("[data-registry-empty]");
    if (empty) empty.hidden = visible > 0 || rows.length === 0;
  }
  function saveDemoRecord(form) {
    var resource = form.dataset.crudResource;
    var id = form.dataset.crudId || null;
    var values = demoFormValues(form, resource);
    var error = validateDemoForm(resource, values, id);
    if (error) {
      form.querySelectorAll(".field-error").forEach(function (node) { node.textContent = ""; });
      form.querySelectorAll(".is-invalid").forEach(function (node) { node.classList.remove("is-invalid"); });
      var field = error.field === "slot_date" ? form.querySelector('[data-calendar-id="slot-date"] [data-calendar-toggle]') : form.elements.namedItem(error.field);
      var feedback = form.querySelector('[data-field-error="' + error.field + '"]');
      if (field) { field.classList.add("is-invalid"); if (error.field === "slot_date") field.setAttribute("aria-invalid", "true"); }
      if (feedback) feedback.textContent = error.message;
      if (field) field.focus();
      return;
    }
    var records = recordsFor(resource);
    var existing = id ? records.find(function (item) { return String(item.id) === String(id); }) : null;
    if (resource === "slots") delete values.venue_id;
    if (existing) Object.assign(existing, values);
    else {
      values.id = nextDemoId(records);
      records.push(values);
    }
    crudFormState = null;
    render();
    toast((existing ? "Updated " : "Added ") + ({ sports: "sport", venues: "venue", courts: "court", slots: "time slot" }[resource]) + " in Demo Mode.");
  }
  function apiFormValues(form, resource) {
    var values = Object.fromEntries(new FormData(form).entries());
    if (resource === "sports") {
      return { values: { name: String(values.name || "").trim(), status: values.status || "ACTIVE" } };
    } else if (resource === "venues") {
      var venueValues = { name: String(values.name || "").trim(), address: String(values.address || "").trim(), status: values.status || "ACTIVE" };
      if (authUser && authUser.role === "ADMIN" && !form.dataset.crudId) {
        venueValues.owner_id = Number(values.owner_id);
        if (!Number.isInteger(venueValues.owner_id) || venueValues.owner_id <= 0) return { error: "Enter a valid Owner account ID. Court Service verifies that it is an active Owner." };
      }
      return { values: venueValues };
    } else if (resource === "courts") {
      var courtValues = { name: String(values.name || "").trim(), sport_category_id: Number(values.sport_category_id), price_per_hour: String(values.price_per_hour || "").trim(), status: values.status || "ACTIVE" };
      if (!form.dataset.crudId) courtValues.venue_id = Number(values.venue_id);
      return { values: courtValues };
    } else if (resource === "slots") {
      var editingSlotId = form.dataset.crudId;
      var currentSlot = editingSlotId ? courtResources.slots.data.find(function (slot) { return String(slot.id) === String(editingSlotId); }) : null;
      if (editingSlotId && (!currentSlot || currentSlot.status !== "AVAILABLE")) return { error: "Only an unheld AVAILABLE slot can be edited. Refresh the schedule before trying again." };
      var venueCourts = scheduleUtils.courtsForVenue(courtResources.courts.data, values.venue_id);
      if (!venueCourts.some(function (item) { return String(item.id) === String(values.court_id) && item.status === "ACTIVE"; })) return { error: "Choose an active court that belongs to the selected venue." };
      var date = scheduleUtils.parseDateInput(values.slot_date);
      if (!date.valid) return { error: "Enter a valid date as dd/MM/yyyy, for example 23/10/2026." };
      if (values.start_time && values.start_time.length === 5) values.start_time += ":00";
      if (values.end_time && values.end_time.length === 5) values.end_time += ":00";
      var boundary = /^(?:[01]\d|2[0-3]):[0-5]\d:00$/;
      if (!boundary.test(values.start_time) || !boundary.test(values.end_time)) return { error: "Enter a valid start and end time." };
      if (values.start_time >= values.end_time) return { error: "Start time must be earlier than end time." };
      var futureError = scheduleUtils.validateFutureStart({ slot_date: date.iso, start_time: values.start_time });
      if (futureError) return { error: futureError };
      return editingSlotId
        ? { values: { slot_date: date.iso, start_time: values.start_time, end_time: values.end_time } }
        : { values: { slot_date: date.iso, slots: [{ start_time: values.start_time, end_time: values.end_time }] }, courtId: Number(values.court_id) };
    }
    return { values: values };
  }
  function apiErrorText(error) {
    if (error.status === 401) return "Your session expired. Sign in again.";
    if (error.status === 403) return "You do not have permission to change this record.";
    if (error.status === 409) return "This change conflicts with an active reservation or schedule entry. Refresh and try again.";
    if (error.status === 422) return "Please check the form: " + error.message;
    if (error.status === 503) return "This action is temporarily unavailable. Please try again.";
    return error.message || "Could not save your changes. Please try again.";
  }
  function hasCourtLoadError() {
    return Object.keys(courtResources).some(function (key) { return courtResources[key].status === "error"; });
  }
  function saveApiRecord(form) {
    var resource = form.dataset.crudResource;
    var id = form.dataset.crudId;
    var allowed = authUser && (authUser.role === "ADMIN" ? ["sports", "venues", "courts"].indexOf(resource) >= 0 : authUser.role === "OWNER" && ["venues", "courts", "slots"].indexOf(resource) >= 0);
    if (!allowed) {
      toast("This action is not available for the current role.");
      return;
    }
    var parsed = apiFormValues(form, resource);
    if (parsed.error) { toast(parsed.error); return; }
    var canUploadMedia = ["OWNER", "ADMIN"].indexOf(authUser.role) >= 0;
    var venueImageToUpload = resource === "venues" && canUploadMedia ? venueImageFile : null;
    var courtMediaToUpload = resource === "courts" && canUploadMedia ? courtMediaFile : null;
    if (venueImageToUpload && (!/^image\/(jpeg|png|webp|gif)$/.test(venueImageToUpload.type) || venueImageToUpload.size <= 0 || venueImageToUpload.size > 20 * 1024 * 1024)) {
      toast("Choose a valid JPEG, PNG, WEBP, or GIF image up to 20 MB.");
      return;
    }
    if (courtMediaToUpload && (!/^(image\/(jpeg|png|webp|gif)|video\/(mp4|webm))$/.test(courtMediaToUpload.type) || courtMediaToUpload.size <= 0 || courtMediaToUpload.size > 20 * 1024 * 1024)) {
      toast("Choose a supported image or video up to 20 MB.");
      return;
    }
    var path;
    var method;
    var body = parsed.values;
    if (resource === "sports") {
      path = "/api/v1/admin/sports" + (id ? "/" + encodeURIComponent(id) : "");
      method = id ? "put" : "post";
    } else if (resource === "venues") {
      var venuePrefix = authUser.role === "ADMIN" ? "/api/v1/admin/venues" : "/api/v1/owner/venues";
      path = venuePrefix + (id ? "/" + encodeURIComponent(id) : "");
      method = id ? "put" : "post";
    } else if (resource === "courts" && id) {
      path = (authUser.role === "ADMIN" ? "/api/v1/admin/courts/" : "/api/v1/owner/courts/") + encodeURIComponent(id);
      method = "put";
    } else if (resource === "courts") {
      var venueId = body.venue_id;
      if (authUser.role === "ADMIN") {
        path = "/api/v1/admin/venues/" + encodeURIComponent(venueId) + "/courts";
      } else {
        delete body.venue_id;
        path = "/api/v1/owner/venues/" + encodeURIComponent(venueId) + "/courts";
      }
      method = "post";
    } else if (resource === "slots") {
      if (id) {
        path = "/api/v1/owner/slots/" + encodeURIComponent(id);
        method = "put";
      } else {
        path = "/api/v1/owner/courts/" + encodeURIComponent(parsed.courtId) + "/slots";
        method = "post";
      }
    } else {
      toast("This action is not available for the current role.");
      return;
    }
    var submit = form.querySelector('[type="submit"]');
    if (submit) { submit.disabled = true; submit.textContent = "Saving..."; }
    crudSavePending = true;
    crudSaveLabel = "Saving...";
    var resourceRecordSaved = false;
    var request = method === "put" ? window.CourtApi.put(path, body) : window.CourtApi.post(path, body);
    request.then(function (savedRecord) {
      if (resource === "venues" || resource === "courts") resourceRecordSaved = true;
      if (venueImageToUpload && resource === "venues") {
        if (!savedRecord || !Number.isInteger(Number(savedRecord.id))) {
          clearVenueImageDraft();
          crudFormState = null;
          return loadCourtResources(true).then(function () {
            throw new Error("Venue was saved, but the service did not return its ID for the image upload. The list was refreshed; open the saved Venue before retrying.");
          });
        }
        crudFormState = { resource: "venues", id: String(savedRecord.id), record: savedRecord };
        crudSaveLabel = "Uploading image...";
        return loadCourtResources(true).then(function () {
          return window.CourtApi.uploadVenueImage(savedRecord.id, venueImageToUpload, authUser.role);
        }).then(function () {
          clearVenueImageDraft();
          crudFormState = null;
          crudSavePending = false;
          crudSaveLabel = "";
          return loadCourtResources(true);
        });
      }
      if (courtMediaToUpload && resource === "courts") {
        if (!savedRecord || !Number.isInteger(Number(savedRecord.id))) {
          clearCourtMediaDraft();
          crudFormState = null;
          return loadCourtResources(true).then(function () {
            throw new Error("Court was saved, but the service did not return its ID for media upload. The list was refreshed; open the saved Court before retrying.");
          });
        }
        crudFormState = { resource: "courts", id: String(savedRecord.id), record: savedRecord };
        crudSaveLabel = "Uploading media...";
        return loadCourtResources(true).then(function () {
          return window.CourtApi.uploadCourtMedia(savedRecord.id, courtMediaToUpload, courtMediaPrimary, authUser.role);
        }).then(function () {
          clearCourtMediaDraft();
          crudFormState = null;
          crudSavePending = false;
          crudSaveLabel = "";
          return loadCourtResources(true);
        });
      }
      if (resource === "venues") clearVenueImageDraft();
      if (resource === "courts") clearCourtMediaDraft();
      crudFormState = null;
      crudSavePending = false;
      crudSaveLabel = "";
      return loadCourtResources(true);
    }).then(function () {
      var action = (id ? "Updated " : "Created ") + ({ sports: "sport", venues: "venue", courts: "court", slots: "time slot" }[resource]);
      toast(hasCourtLoadError() ? action + ", but the refreshed list has a load error. Use Retry to reload it." : action + ".");
    }).catch(function (error) {
      crudSavePending = false;
      crudSaveLabel = "";
      if (venueImageToUpload && resourceRecordSaved && error.status === 503) {
        toast("Venue was saved, but image upload is unavailable. Check Court Service Cloudinary configuration, then retry the image upload.");
      } else if (venueImageToUpload && resourceRecordSaved && error.status === 502) {
        toast("Venue was saved, but Cloudinary did not confirm the image upload. The image was not saved; retry after checking the upload service.");
      } else if (venueImageToUpload && resourceRecordSaved && error.status === 0) {
        toast("Venue was saved, but the image upload could not be completed. The selected image is retained so you can retry.");
      } else if (courtMediaToUpload && resourceRecordSaved) {
        toast("Court was saved, but media upload failed: " + (error.message || "unknown upload error") + " The selected file is retained so you can retry.");
      } else toast(apiErrorText(error));
      render();
    });
  }
  function updateCourtStatus(resource, id, nextStatus) {
    if (!authUser || ["sports", "venues", "courts"].indexOf(resource) < 0) return Promise.reject(new Error("This account cannot change this resource status."));
    var request;
    if (resource === "sports") {
      if (authUser.role !== "ADMIN") return Promise.reject(new Error("Only Admins can change Sport status."));
      request = window.CourtApi.put("/api/v1/admin/sports/" + encodeURIComponent(id), { status: nextStatus });
    } else if (authUser.role === "ADMIN") {
      var adminPath = resource === "venues" ? "/api/v1/admin/venues/" : "/api/v1/admin/courts/";
      request = window.CourtApi.patch(adminPath + encodeURIComponent(id) + "/status", { status: nextStatus });
    } else if (authUser.role === "OWNER") {
      var ownerPath = resource === "venues" ? "/api/v1/owner/venues/" : "/api/v1/owner/courts/";
      request = window.CourtApi.put(ownerPath + encodeURIComponent(id), { status: nextStatus });
    } else return Promise.reject(new Error("This account cannot change this resource status."));
    return request.then(function (updated) {
      if (!updated || updated.status !== nextStatus) throw new Error("Court Service did not confirm the requested status.");
      return loadCourtResources(true);
    }).then(function () {
      toast((resource === "sports" ? "Sport" : resource === "venues" ? "Venue" : "Court") + " status updated.");
    }).catch(function (error) { toast(apiErrorText(error)); });
  }
  function deactivateDemoRecord(resource, id) {
    if (dataMode !== "demo") {
      toast("Court Service does not provide a delete endpoint for this record.");
      return;
    }
    var records = recordsFor(resource);
    var record = records.find(function (item) { return String(item.id) === String(id); });
    if (!record) return;
    var label = ({ sports: "sport", venues: "venue", courts: "court", slots: "time slot" }[resource]);
    showActionConfirmation("Deactivate " + label, "This Demo record will be marked inactive. No API request will be sent.", "Deactivate", function () {
      record.is_active = false;
      crudFormState = null;
      render();
      toast("Demo " + label + " deactivated. No API request was sent.");
    });
  }
  function showActionConfirmation(title, message, confirmLabel, onConfirm) {
    var host = document.getElementById("action-confirmation-modal-host");
    if (!host) { host = document.createElement("div"); host.id = "action-confirmation-modal-host"; document.body.appendChild(host); }
    host.innerHTML = '<div class="modal fade" id="action-confirmation-modal" tabindex="-1" aria-labelledby="action-confirmation-title" aria-hidden="true"><div class="modal-dialog modal-dialog-centered"><div class="modal-content"><div class="modal-header"><h2 class="modal-title fs-6" id="action-confirmation-title">' + esc(title) + '</h2><button type="button" class="btn-close" data-modal-close aria-label="Close"></button></div><div class="modal-body">' + esc(message) + '</div><div class="modal-footer"><button type="button" class="btn btn-outline-secondary" data-modal-close>Cancel</button><button type="button" class="btn btn-danger" data-confirm-action>' + esc(confirmLabel) + '</button></div></div></div></div>';
    var modal = document.getElementById("action-confirmation-modal");
    if (previewMode) {
      var previewConfirm = modal.querySelector("[data-confirm-action]");
      previewConfirm.disabled = true;
      previewConfirm.title = "Actions are disabled in UI Preview";
    }
    modal.querySelector("[data-confirm-action]").addEventListener("click", function () {
      if (previewMode) return;
      closeManagedModal(modal);
      onConfirm();
    });
    showManagedModal(modal, host);
  }
  function wireActions() {
    document.querySelectorAll("[data-admin-revenue-preset]").forEach(function (button) {
      button.addEventListener("click", function () {
        adminRevenueFilters = { preset: button.dataset.adminRevenuePreset, date_from: "", date_to: "" };
        loadAdminRevenue();
      });
    });
    document.querySelectorAll("[data-admin-revenue-refresh]").forEach(function (button) {
      button.addEventListener("click", loadAdminRevenue);
    });
    var exportAdminRevenue = document.querySelector("[data-admin-revenue-export]");
    if (exportAdminRevenue) exportAdminRevenue.addEventListener("click", function () {
      if (adminRevenueState.status !== "loaded") return;
      var range = adminRevenueDateRange(adminRevenueFilters);
      var successful = adminRevenueState.items.filter(function (payment) {
        var paidDate = paymentVietnamDate(payment.paid_at);
        return payment.status === "SUCCESS" && paidDate && paidDate >= range.from && paidDate <= range.to;
      });
      downloadRevenueCsv(successful, "admin-revenue-" + range.from + "-to-" + range.to + ".csv");
    });
    var revenueForm = document.querySelector("[data-revenue-form]");
    if (revenueForm) revenueForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (previewMode) { toast("UI Preview only. No request was sent and nothing was saved."); return; }
      var venue = document.getElementById("revenue-venue-id").value;
      revenueSummaryFilters = { venue_id: venue, date_from: revenueSummaryFilters.date_from, date_to: revenueSummaryFilters.date_to, preset: "custom" };
      if (venue !== "all" && !/^[1-9][0-9]*$/.test(venue)) {
        revenueSummaryState = { status: "error", data: null, error: "Choose one of your venues or All venues." };
        render();
        return;
      }
      if (revenueSummaryFilters.date_from && revenueSummaryFilters.date_to && revenueSummaryFilters.date_from > revenueSummaryFilters.date_to) {
        revenueSummaryState = { status: "error", data: null, error: "The start date must be on or before the end date." };
        render();
        return;
      }
      loadOwnerRevenueReport();
    });
    document.querySelectorAll("[data-owner-revenue-preset]").forEach(function (button) {
      button.addEventListener("click", function () {
        var venue = document.getElementById("revenue-venue-id").value;
        revenueSummaryFilters = { venue_id: venue, date_from: "", date_to: "", preset: button.dataset.ownerRevenuePreset };
        loadOwnerRevenueReport();
      });
    });
    var ownerRevenueVenue = document.getElementById("revenue-venue-id");
    if (ownerRevenueVenue) ownerRevenueVenue.addEventListener("change", function () {
      revenueSummaryFilters.venue_id = ownerRevenueVenue.value;
      loadOwnerRevenueReport();
    });
    var ownerRevenueRefresh = document.querySelector("[data-owner-revenue-refresh]");
    if (ownerRevenueRefresh) ownerRevenueRefresh.addEventListener("click", loadOwnerRevenueReport);
    document.querySelectorAll("[data-owner-revenue-more]").forEach(function (button) { button.addEventListener("click", loadMoreOwnerRevenuePayments); });
    document.querySelectorAll("[data-owner-revenue-export]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (revenueSummaryState.status !== "loaded" || ownerRevenuePaymentsState.status === "loading-more") return;
        var range = ownerRevenueDateRange(revenueSummaryFilters);
        button.disabled = true;
        fetchOwnerRevenueExport(range).then(function (payments) {
          downloadRevenueCsv(payments, "owner-revenue-" + revenueSummaryFilters.venue_id + "-" + (range.from || "any-date") + "-to-" + (range.to || "any-date") + ".csv");
        }).catch(function (error) {
          toast(error && error.message ? error.message : "Could not verify all Payment records for export.");
        }).finally(function () { button.disabled = false; });
      });
    });
    document.querySelectorAll("[data-owner-revenue-retry]").forEach(function (button) { button.addEventListener("click", loadOwnerRevenueReport); });
    document.querySelectorAll("[data-owner-revenue-venues-retry]").forEach(function (button) { button.addEventListener("click", loadOwnerRevenueVenues); });
    document.querySelectorAll("[data-theme-choice]").forEach(function (button) {
      button.addEventListener("click", function () {
        var selectedTheme = window.ManagementTheme.set(button.dataset.themeChoice);
        document.querySelectorAll("[data-theme-choice]").forEach(function (choice) {
          choice.setAttribute("aria-pressed", String(choice.dataset.themeChoice === selectedTheme));
        });
        var status = document.querySelector("[data-theme-status]");
        if (status) status.textContent = selectedTheme === "dark" ? "Dark mode is active and saved on this device." : "Light mode is active and saved on this device.";
      });
    });
    document.querySelectorAll("[data-registry-tab]").forEach(function (button) {
      button.addEventListener("click", function () {
        registryTab = button.dataset.registryTab;
        crudFormState = null;
        render();
      });
    });
    var registrySearch = document.querySelector("[data-registry-search]");
    if (registrySearch) registrySearch.addEventListener("input", applyRegistryFilters);
    document.querySelectorAll("[data-registry-sport-filter], [data-registry-active-filter], [data-registry-status], [data-registry-venue-filter]").forEach(function (el) {
      el.addEventListener("change", applyRegistryFilters);
    });
    document.querySelectorAll("[data-crud-open]").forEach(function (el) {
      el.addEventListener("click", function () {
        clearVenueImageDraft();
        clearCourtMediaDraft();
        crudFormState = { resource: el.dataset.crudOpen, id: el.dataset.crudId || null };
        render();
      });
    });
    document.querySelectorAll("[data-crud-cancel]").forEach(function (el) {
      el.addEventListener("click", function () {
        clearVenueImageDraft();
        clearCourtMediaDraft();
        crudFormState = null;
        render();
      });
    });
    var venueImageInput = document.querySelector("[data-venue-image-file]");
    if (venueImageInput) venueImageInput.addEventListener("change", function () {
      var file = venueImageInput.files && venueImageInput.files[0];
      if (!file) return;
      if (!/^image\/(jpeg|png|webp|gif)$/.test(file.type) || file.size <= 0 || file.size > 20 * 1024 * 1024) {
        clearVenueImageDraft();
        venueImageInput.value = "";
        toast("Choose a valid JPEG, PNG, WEBP, or GIF image up to 20 MB.");
        return;
      }
      clearVenueImageDraft();
      venueImageFile = file;
      venueImagePreviewUrl = window.URL.createObjectURL(file);
      var preview = document.querySelector("[data-venue-image-preview]");
      if (!preview) {
        preview = document.createElement("img");
        preview.className = "venue-image-preview";
        preview.alt = "Venue image preview";
        preview.dataset.venueImagePreview = "";
        var empty = document.querySelector("[data-venue-image-empty]");
        if (empty) empty.replaceWith(preview);
      }
      if (preview) preview.src = venueImagePreviewUrl;
      var manager = document.querySelector(".venue-image-manager");
      var status = manager && manager.querySelector("[data-venue-image-selection]");
      if (status) status.textContent = "Selected: " + file.name + " (preview only)";
      else if (manager) {
        var statusLine = document.createElement("small");
        statusLine.className = "d-block text-success mt-1";
        statusLine.dataset.venueImageSelection = "";
        statusLine.setAttribute("role", "status");
        statusLine.textContent = "Selected: " + file.name + " (preview only)";
        manager.appendChild(statusLine);
      }
    });
    var courtMediaInput = document.querySelector("[data-court-media-file]");
    if (courtMediaInput) courtMediaInput.addEventListener("change", function () {
      var file = courtMediaInput.files && courtMediaInput.files[0];
      if (!file) return;
      if (!/^(image\/(jpeg|png|webp|gif)|video\/(mp4|webm))$/.test(file.type) || file.size <= 0 || file.size > 20 * 1024 * 1024) {
        clearCourtMediaDraft();
        courtMediaInput.value = "";
        toast("Choose a supported image or video up to 20 MB.");
        return;
      }
      clearCourtMediaDraft();
      courtMediaFile = file;
      courtMediaPrimary = !!(document.querySelector("[data-court-media-primary]") || {}).checked;
      if (/^image\//.test(file.type)) courtMediaPreviewUrl = window.URL.createObjectURL(file);
      var oldPreview = document.querySelector("[data-court-media-selection]");
      if (oldPreview) oldPreview.remove();
      var previewHolder = document.createElement("div");
      previewHolder.innerHTML = courtMediaPreviewMarkup();
      if (previewHolder.firstElementChild) courtMediaInput.insertAdjacentElement("beforebegin", previewHolder.firstElementChild);
    });
    var courtMediaPrimaryInput = document.querySelector("[data-court-media-primary]");
    if (courtMediaPrimaryInput) courtMediaPrimaryInput.addEventListener("change", function () {
      courtMediaPrimary = courtMediaPrimaryInput.checked;
    });
    document.querySelectorAll("[data-crud-form]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        event.preventDefault();
        if (previewMode) { toast("UI Preview only. No request was sent and nothing was saved."); return; }
        if (!form.checkValidity()) { form.reportValidity(); return; }
        if (dataMode === "demo") saveDemoRecord(form);
        else saveApiRecord(form);
      });
    });
    document.querySelectorAll("[data-court-media-upload]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (!authUser || ["OWNER", "ADMIN"].indexOf(authUser.role) < 0 || !window.CourtApi.uploadCourtMedia) {
          toast("Court media upload is available to authenticated Owners and Admins.");
          return;
        }
        var form = button.closest("[data-crud-form]");
        var fileInput = form && form.querySelector("[data-court-media-file]");
        var file = courtMediaFile || (fileInput && fileInput.files && fileInput.files[0]);
        if (!file) { toast("Choose an image or video file first."); return; }
        if (!/^(image\/(jpeg|png|webp|gif)|video\/(mp4|webm))$/.test(file.type) || file.size <= 0 || file.size > 20 * 1024 * 1024) {
          toast("Choose a supported image or video up to 20 MB.");
          return;
        }
        button.disabled = true;
        button.textContent = "Uploading...";
        courtMediaPrimary = !!(form.querySelector("[data-court-media-primary]") || {}).checked;
        window.CourtApi.uploadCourtMedia(button.dataset.courtId, file, courtMediaPrimary, authUser.role).then(function () {
          clearCourtMediaDraft();
          return loadCourtResources(true);
        }).then(function () {
          toast(hasCourtLoadError() ? "Media uploaded, but the refreshed Court list could not be fully loaded." : "Court media uploaded.");
        }).catch(function (error) {
          toast(apiErrorText(error));
          render();
        });
      });
    });
    document.querySelectorAll("[data-crud-delete]").forEach(function (el) {
      el.addEventListener("click", function () { if (previewMode) return; deactivateDemoRecord(el.dataset.crudDelete, el.dataset.crudId); });
    });
    document.querySelectorAll("[data-slot-status]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (previewMode || !authUser || authUser.role !== "OWNER") return;
        var nextStatus = button.dataset.slotStatusNext;
        var update = function () {
          button.disabled = true;
          window.CourtApi.patch("/api/v1/owner/slots/" + encodeURIComponent(button.dataset.slotId) + "/status", { status: nextStatus })
            .then(function (updated) {
              if (!updated || String(updated.id) !== String(button.dataset.slotId) || updated.status !== nextStatus) {
                throw new Error("Court Service did not confirm the requested time slot status.");
              }
              [courtResources.slots.data, scheduleState.data].forEach(function (items) {
                var index = items.findIndex(function (slot) { return String(slot.id) === String(updated.id); });
                if (index >= 0) items[index] = updated;
              });
              render();
              toast(nextStatus === "INACTIVE" ? "Time slot deactivated. Booking history was preserved." : "Time slot reactivated.");
            })
            .catch(function (error) { toast(apiErrorText(error)); })
            .finally(function () { button.disabled = false; });
        };
        if (nextStatus === "INACTIVE") {
          showActionConfirmation("Deactivate time slot", "This time slot will no longer be available for new bookings. Held or confirmed slots cannot be deactivated, and historical booking data will be preserved.", "Deactivate", update);
        } else update();
      });
    });
    document.querySelectorAll("[data-court-status-resource]").forEach(function (el) {
      el.addEventListener("click", function () {
        if (previewMode) return;
        var resource = el.dataset.courtStatusResource;
        var next = el.dataset.courtStatusNext;
        var name = resource === "sports" ? "sport" : resource === "venues" ? "venue" : "court";
        var deactivating = next !== "ACTIVE";
        var description = deactivating
          ? "This " + name + " will no longer be available for new bookings. Existing bookings and history will be preserved."
          : "This " + name + " will become available for new bookings again.";
        var title = next === "MAINTENANCE" ? "Set court to maintenance" : (deactivating ? "Deactivate " + name : "Reactivate " + name);
        var confirmLabel = next === "MAINTENANCE" ? "Set maintenance" : (deactivating ? "Deactivate" : "Reactivate");
        showActionConfirmation(title, description, confirmLabel, function () {
          el.disabled = true;
          updateCourtStatus(resource, el.dataset.courtStatusId, next).finally(function () { el.disabled = false; });
        });
      });
    });
    document.querySelectorAll("[data-toast]").forEach(function (el) {
      el.addEventListener("click", function (event) {
        if (el.tagName === "A") event.preventDefault();
        if (previewMode) { toast("UI Preview only. No file or server changes were made."); return; }
        toast(el.dataset.toast);
      });
    });
    var profileForm = document.querySelector("[data-profile-form]");
    if (profileForm) profileForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (!profileForm.reportValidity() || !authUser) return;
      var button = profileForm.querySelector('[type="submit"]');
      var message = profileForm.querySelector("[data-profile-message]");
      var values = {
        full_name: profileForm.elements.full_name.value.trim(),
        phone: profileForm.elements.phone.value.trim() || null
      };
      button.disabled = true;
      message.textContent = "Saving…";
      window.CourtApi.updateCurrentUser(values).then(function (user) {
        authUser = user;
        render();
        toast("Profile saved.");
      }).catch(function (error) {
        message.textContent = error.message || "Could not save profile.";
        message.classList.add("text-danger");
      }).finally(function () { button.disabled = false; });
    });
    document.querySelectorAll("[data-pending-auth]").forEach(function (el) {
      el.addEventListener("click", function () {
        toast("This write action is not available for the current account.");
      });
    });
    document.querySelectorAll("[data-court-retry], [data-court-refresh]").forEach(function (el) {
      el.addEventListener("click", function () {
        if (dataMode === "demo") {
          render();
          toast("Demo catalogue refreshed from current in-memory data. No changes were reset.");
        } else {
          if (currentRoute() === "admin-dashboard") loadAdminOverview(true);
          else loadCourtResources(true);
        }
      });
    });
    document.querySelectorAll("[data-admin-overview-retry]").forEach(function (button) {
      button.addEventListener("click", function () { loadAdminOverview(true); });
    });
    document.querySelectorAll("[data-resource-detail]").forEach(function (el) {
      el.addEventListener("click", function () {
        var resource = el.dataset.resourceDetail;
        var id = encodeURIComponent(el.dataset.resourceId);
        if (dataMode === "demo") {
          var collection = resource === "time-slots" ? "slots" : resource;
          var item = recordsFor(collection).find(function (record) { return String(record.id) === String(id); });
          if (item) showResourceDetails(resource, item);
          else toast("Demo record was not found.");
          return;
        }
        var collection = resource === "time-slots" ? "slots" : resource;
        var item = courtResources[collection].data.find(function (record) { return String(record.id) === String(el.dataset.resourceId); });
        if (item) showResourceDetails(resource, item);
        else toast("This record is not available in the loaded Court Service response.");
      });
    });
    document.querySelectorAll("[data-table-search], [data-status-filter], [data-account-role], [data-account-status]").forEach(function (el) {
      el.addEventListener("input", filterRows);
      el.addEventListener("change", filterRows);
    });
    document.querySelectorAll("[data-filter-reset]").forEach(function (button) {
      button.addEventListener("click", function () {
        var toolbar = button.closest("[data-filter-toolbar]");
        if (!toolbar) return;
        toolbar.querySelectorAll("input[type=search]").forEach(function (input) { input.value = ""; });
        toolbar.querySelectorAll("select").forEach(function (select) { select.value = ""; });
        filterRows();
      });
    });
    var accountRows = document.getElementById("admin-account-rows");
    if (accountRows) accountRows.addEventListener("click", function (event) {
      var button = event.target.closest("[data-account-detail]");
      if (!button) return;
      var account = data.people.find(function (row) { return row[0] === button.dataset.accountDetail; });
      if (account) showAccountDetails(account);
    });
    var adminUserSearch = document.querySelector("[data-admin-user-q]");
    var adminUserRole = document.querySelector("[data-admin-user-role]");
    var adminUserActive = document.querySelector("[data-admin-user-active]");
    function updateAdminUserFilters() {
      adminUsersFilters = { page: 1, page_size: 25, q: adminUserSearch ? adminUserSearch.value.trim() : "", role: adminUserRole ? adminUserRole.value : "", is_active: adminUserActive ? adminUserActive.value : "" };
      loadAdminPage("users", adminUsersFilters);
    }
    if (adminUserSearch) adminUserSearch.addEventListener("change", updateAdminUserFilters);
    if (adminUserRole) adminUserRole.addEventListener("change", updateAdminUserFilters);
    if (adminUserActive) adminUserActive.addEventListener("change", updateAdminUserFilters);
    var adminBookingSearch = document.getElementById("admin-booking-q");
    var adminBookingStatus = document.getElementById("admin-booking-status");
    function updateAdminBookingFilters(focusElement) {
      var dateFrom = adminBookingsFilters.date_from;
      var dateTo = adminBookingsFilters.date_to;
      if (dateFrom && dateTo && dateTo < dateFrom) {
        toast("Choose a valid date range with the start date on or before the end date.");
        return;
      }
      adminBookingsFilters = {
        page: 1, page_size: 25,
        q: adminBookingSearch ? adminBookingSearch.value.trim() : "",
        status: adminBookingStatus ? adminBookingStatus.value : "",
        date_from: dateFrom, date_to: dateTo
      };
      loadAdminPage("bookings", adminBookingsFilters, focusElement);
    }
    if (adminBookingSearch) adminBookingSearch.addEventListener("input", function () {
      if (adminBookingSearchTimer) window.clearTimeout(adminBookingSearchTimer);
      adminBookingSearchTimer = window.setTimeout(function () { updateAdminBookingFilters(adminBookingSearch); }, 250);
    });
    if (adminBookingStatus) adminBookingStatus.addEventListener("change", function () { updateAdminBookingFilters(adminBookingStatus); });
    var adminCheckinResult = document.querySelector("[data-admin-checkin-result]");
    function updateAdminCheckinFilters() {
      adminCheckinsFilters = { page: 1, page_size: 25, result: adminCheckinResult ? adminCheckinResult.value : "", date_from: adminCheckinsFilters.date_from, date_to: adminCheckinsFilters.date_to };
      loadAdminPage("checkins", adminCheckinsFilters);
    }
    if (adminCheckinResult) adminCheckinResult.addEventListener("change", updateAdminCheckinFilters);
    document.querySelectorAll("[data-admin-page]").forEach(function (button) {
      button.addEventListener("click", function () {
        var kind = button.dataset.adminPage;
        var filters = kind === "users" ? adminUsersFilters : (kind === "bookings" ? adminBookingsFilters : adminCheckinsFilters);
        filters.page = Number(button.dataset.page) || 1;
        loadAdminPage(kind, filters);
      });
    });
    document.querySelectorAll("[data-admin-retry]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (currentRoute() === "people") loadAdminPage("users", adminUsersFilters);
        else if (currentRoute() === "admin-bookings") loadAdminPage("bookings", adminBookingsFilters);
        else loadAdminPage("checkins", adminCheckinsFilters);
      });
    });
    document.querySelectorAll("[data-admin-filter-clear]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (button.dataset.adminFilterClear === "bookings") {
          adminBookingsFilters = { page: 1, page_size: 25, q: "", status: "", date_from: "", date_to: "" };
          render();
          loadAdminPage("bookings", adminBookingsFilters);
        } else {
          adminCheckinsFilters = { page: 1, page_size: 25, result: "", date_from: "", date_to: "" };
          render();
          loadAdminPage("checkins", adminCheckinsFilters);
        }
      });
    });
    document.querySelectorAll("[data-admin-user-detail]").forEach(function (button) {
      button.addEventListener("click", function () {
        window.AdminManagementApi.getUser(button.dataset.adminUserDetail).then(function (user) {
          showAdminRecordDetails("User account " + user.id, user, [["id", "ID"], ["full_name", "Full name"], ["email", "Email"], ["phone", "Phone"], ["role", "Role"], ["is_active", "Active"], ["created_at", "Created"]]);
        }).catch(function (error) { toast(adminApiErrorMessage(error, "record")); });
      });
    });
    document.querySelectorAll("[data-admin-booking-detail]").forEach(function (button) {
      button.addEventListener("click", function () {
        var bookingId = button.dataset.adminBookingDetail;
        button.disabled = true;
        Promise.all([
          window.AdminManagementApi.getBooking(bookingId),
          window.AdminManagementApi.listPayments({ booking_id: bookingId, offset: 0, limit: 1 }).then(function (payments) { return { payments: payments }; }).catch(function () { return { payments: [], error: true }; })
        ]).then(function (results) {
          var booking = results[0];
          var customerPromise = booking.customer_id ? window.AdminManagementApi.getUser(booking.customer_id).catch(function () { return null; }) : Promise.resolve(null);
          return customerPromise.then(function (customer) {
            bookingDetail(booking, { payment: results[1].payments[0] || null, paymentError: results[1].error, customer: customer });
          });
        }).catch(function (error) { toast(adminApiErrorMessage(error, "record")); }).finally(function () { button.disabled = false; });
      });
    });
    document.querySelectorAll("[data-admin-user-status]").forEach(function (button) {
      button.addEventListener("click", function () {
        var nextActive = button.dataset.active !== "true";
        function saveStatus() {
          button.disabled = true;
          window.AdminManagementApi.setUserActive(button.dataset.userId, nextActive).then(function () {
            toast(nextActive ? "Account activated." : "Account deactivated.");
            return loadAdminPage("users", adminUsersFilters);
          }).catch(function (error) { toast(adminApiErrorMessage(error, "status")); }).finally(function () { button.disabled = false; });
        }
        if (nextActive) saveStatus();
        else showActionConfirmation("Deactivate account", "This prevents new login and immediately revokes the account's active tokens.", "Deactivate", saveStatus);
      });
    });
    document.querySelectorAll("[data-admin-user-role-save]").forEach(function (button) {
      button.addEventListener("click", function () {
        var select = document.querySelector('[data-admin-user-role-value][data-user-id="' + button.dataset.userId + '"]');
        if (!select) return;
        button.disabled = true;
        window.AdminManagementApi.setUserRole(button.dataset.userId, select.value).then(function () {
          toast("Account role updated.");
          return loadAdminPage("users", adminUsersFilters);
        }).catch(function (error) { toast(adminApiErrorMessage(error, "role")); }).finally(function () { button.disabled = false; });
      });
    });
    var bookingSearchInput = document.querySelector("[data-booking-search]");
    if (bookingSearchInput) bookingSearchInput.addEventListener("input", function () {
      if (dataMode === "demo") { applyBookingFilters(); return; }
      bookingSearch = bookingSearchInput.value.trim();
      if (ownerBookingSearchTimer) window.clearTimeout(ownerBookingSearchTimer);
      ownerBookingSearchTimer = window.setTimeout(function () { loadOwnerBookings(false); }, 300);
    });
    var walkInOpen = document.querySelector("[data-walkin-open]");
    if (walkInOpen) walkInOpen.addEventListener("click", function () { walkInModalOpen = true; render(); var first = document.getElementById("walkin-venue"); if (first) first.focus(); });
    var walkInModal = document.querySelector("[data-walkin-modal]");
    function closeWalkInModal() { walkInModalOpen = false; render(); var trigger = document.querySelector("[data-walkin-open]"); if (trigger) trigger.focus(); }
    document.querySelectorAll("[data-walkin-close], [data-walkin-backdrop]").forEach(function (button) { button.addEventListener("click", closeWalkInModal); });
    if (walkInModal) walkInModal.addEventListener("keydown", function (event) { if (event.key === "Escape" && !walkInSubmitting) { event.preventDefault(); closeWalkInModal(); } });
    var walkInNameInput = document.getElementById("walkin-name");
    var walkInPhoneInput = document.getElementById("walkin-phone");
    var walkInEmailInput = document.getElementById("walkin-email");
    var walkInPaymentMethod = document.getElementById("walkin-payment-method");
    var walkInReceived = document.getElementById("walkin-payment-received");
    function captureWalkInDraft() {
      walkInDraft = {
        name: walkInNameInput ? walkInNameInput.value : walkInDraft.name,
        phone: walkInPhoneInput ? walkInPhoneInput.value : walkInDraft.phone,
        email: walkInEmailInput ? walkInEmailInput.value : walkInDraft.email,
        method: walkInPaymentMethod ? walkInPaymentMethod.value : walkInDraft.method
      };
      walkInPaymentReceived = !!(walkInReceived && walkInReceived.checked);
    }
    [walkInNameInput, walkInPhoneInput, walkInEmailInput].forEach(function (input) { if (input) input.addEventListener("input", captureWalkInDraft); });
    if (walkInPaymentMethod) walkInPaymentMethod.addEventListener("change", captureWalkInDraft);
    if (walkInReceived) walkInReceived.addEventListener("change", captureWalkInDraft);
    var walkInVenue = document.getElementById("walkin-venue");
    if (walkInVenue) walkInVenue.addEventListener("change", function () {
      walkInVenueId = walkInVenue.value;
      walkInCourtId = "";
      walkInSelectedSlotIds = [];
      walkInSlotsState = { status: "idle", data: [], error: "", courtId: "", date: "" };
      render();
    });
    var walkInCourt = document.getElementById("walkin-court");
    if (walkInCourt) walkInCourt.addEventListener("change", function () {
      walkInCourtId = walkInCourt.value;
      walkInSelectedSlotIds = [];
      loadWalkInSlots();
    });
    var walkInDateInput = document.getElementById("walkin-date");
    if (walkInDateInput) walkInDateInput.addEventListener("change", loadWalkInSlots);
    document.querySelectorAll("[data-walkin-slot]").forEach(function (checkbox) {
      checkbox.addEventListener("change", function () {
        var slotId = Number(checkbox.value);
        walkInSelectedSlotIds = checkbox.checked
          ? Array.from(new Set(walkInSelectedSlotIds.concat([slotId])))
          : walkInSelectedSlotIds.filter(function (id) { return id !== slotId; });
        renderKeepingFocus(checkbox);
      });
    });
    var walkInRetry = document.querySelector("[data-walkin-retry]");
    if (walkInRetry) walkInRetry.addEventListener("click", loadWalkInSlots);
    var walkInForm = document.querySelector("[data-walkin-form]");
    if (walkInForm) walkInForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (walkInSubmitting || walkInSelectedSlotIds.length === 0) return;
      var guestName = document.getElementById("walkin-name").value.trim();
      var guestPhone = document.getElementById("walkin-phone").value.trim();
      var guestEmail = document.getElementById("walkin-email").value.trim();
      var paymentMethod = document.getElementById("walkin-payment-method").value;
      walkInDraft = { name: guestName, phone: guestPhone, email: guestEmail, method: paymentMethod };
      walkInPaymentReceived = document.getElementById("walkin-payment-received").checked;
      if (paymentMethod && !document.getElementById("walkin-payment-received").checked) {
        toast("Confirm that the money has actually been received before recording an offline payment.");
        return;
      }
      if (!window.confirm("Create one Booking for the selected available slots? Court Service will place a shared 10-minute HOLD.")) return;
      var request = { slot_ids: walkInSelectedSlotIds.slice().sort(function (a, b) { return a - b; }), guest_name: guestName, guest_phone: guestPhone };
      if (guestEmail) request.guest_email = guestEmail;
      walkInCreateKey = walkInCreateKey || walkInIdempotencyKey();
      if (paymentMethod) walkInPaymentKey = walkInPaymentKey || walkInIdempotencyKey();
      walkInSubmitting = true;
      render();
      var createdBooking = null;
      window.OwnerBookingsApi.createWalkIn(request, walkInCreateKey).then(function (booking) {
        createdBooking = booking;
        if (!paymentMethod) return { booking: booking, notification_status: null };
        return window.OwnerBookingsApi.recordWalkInPayment(booking.id, paymentMethod, walkInPaymentKey);
      }).then(function (result) {
        var booking = result.booking || result;
        if (result.notification_status === "SENT" && booking.status === "CONFIRMED") toast("Walk-in booking created, payment recorded, and Court confirmed the slots.");
        else if (result.notification_status) toast("Walk-in Payment was recorded; Booking confirmation is pending. Verify the booking before confirming the reservation to the guest.");
        else toast("Walk-in booking created with a 10-minute HOLD. It remains unpaid until an Owner records money actually received.");
        walkInCreateKey = "";
        walkInPaymentKey = "";
        walkInSelectedSlotIds = [];
        walkInDraft = { name: "", phone: "", email: "", method: "" };
        walkInPaymentReceived = false;
        walkInModalOpen = false;
        walkInSlotsState = { status: "idle", data: [], error: "", courtId: "", date: "" };
        walkInSubmitting = false;
        render();
        loadOwnerBookings(false);
      }).catch(function (error) {
        walkInSubmitting = false;
        render();
        if (createdBooking) {
          toast("Booking #" + createdBooking.id + " was created, but Payment recording did not complete. It remains pending; use Record payment from the list after verifying receipt.");
          loadOwnerBookings(false);
        } else toast(ownerBookingErrorMessage(error));
      });
    });
    var ownerBookingFilterForm = document.querySelector("[data-owner-booking-filter-form]");
    if (ownerBookingFilterForm) ownerBookingFilterForm.addEventListener("submit", function (event) {
      event.preventDefault();
      if (ownerBookingSearchTimer) window.clearTimeout(ownerBookingSearchTimer);
      bookingSearch = document.getElementById("owner-booking-search").value.trim();
      bookingStatus = document.querySelector("[data-booking-status]").value;
      if (bookingDateFrom && bookingDateTo && bookingDateTo < bookingDateFrom) { toast("Choose a valid date range."); return; }
      loadOwnerBookings(false);
    });
    var bookingStatusInput = document.querySelector("[data-booking-status]");
    if (bookingStatusInput) bookingStatusInput.addEventListener("change", function () {
      bookingStatus = bookingStatusInput.value || "";
      if (dataMode === "demo") applyBookingFilters();
      else loadOwnerBookings(false);
    });
    var bookingVenueInput = document.querySelector("[data-booking-venue]");
    if (bookingVenueInput) bookingVenueInput.addEventListener("change", function () {
      bookingVenueId = bookingVenueInput.value || "";
      loadOwnerBookings();
    });
    var bookingClear = document.querySelector("[data-booking-clear]");
    if (bookingClear) bookingClear.addEventListener("click", function () {
      bookingSearch = ""; bookingDate = ""; bookingDateFrom = ""; bookingDateTo = ""; bookingStatus = ""; bookingVenueId = "";
      if (bookingSearchInput) bookingSearchInput.value = "";
      var ownerDateFrom = document.querySelector('[data-calendar-picker][data-calendar-id="owner-booking-from"]');
      var ownerDateTo = document.querySelector('[data-calendar-picker][data-calendar-id="owner-booking-to"]');
      if (ownerDateFrom) { setCalendarDate(ownerDateFrom, ""); closeCalendarPicker(ownerDateFrom, false); }
      if (ownerDateTo) { setCalendarDate(ownerDateTo, ""); closeCalendarPicker(ownerDateTo, false); }
      var bookingDatePicker = document.querySelector('[data-calendar-picker][data-calendar-id="booking-filter"]');
      if (bookingDatePicker) { setCalendarDate(bookingDatePicker, ""); closeCalendarPicker(bookingDatePicker, false); }
      if (bookingStatusInput) bookingStatusInput.value = "";
      if (bookingVenueInput) bookingVenueInput.value = "";
      if (dataMode === "demo") applyBookingFilters();
      else loadOwnerBookings();
      if (bookingSearchInput) bookingSearchInput.focus();
    });
    document.querySelectorAll("[data-booking-retry]").forEach(function (button) {
      button.addEventListener("click", loadOwnerBookings);
    });
    document.querySelectorAll("[data-overdue-retry]").forEach(function (button) {
      button.addEventListener("click", loadOwnerOverdueBookings);
    });
    document.querySelectorAll("[data-booking-load-more]").forEach(function (button) {
      button.addEventListener("click", function () { loadOwnerBookings(true); });
    });
    var bookingRowsHost = document.getElementById("owner-booking-rows");
    if (bookingRowsHost) bookingRowsHost.addEventListener("click", function (event) {
      var detailButton = event.target.closest("[data-booking-detail]");
      var completeButton = event.target.closest("[data-booking-complete]");
      var paymentButton = event.target.closest("[data-record-walkin-payment]");
      var cancelButton = event.target.closest("[data-booking-cancel]");
      var qrButton = event.target.closest("[data-booking-qr]");
      if (detailButton) {
        if (dataMode === "demo") {
          var booking = demoBookings.find(function (item) { return item.id === detailButton.dataset.bookingDetail; });
          if (booking) bookingDetail(booking);
        } else loadOwnerBookingDetail(detailButton.dataset.bookingDetail);
      } else if (completeButton) {
        if (dataMode === "demo") completeDemoBooking(completeButton.dataset.bookingComplete);
        else completeOwnerBooking(completeButton.dataset.bookingComplete);
      } else if (cancelButton) {
        cancelOwnerBooking(cancelButton.dataset.bookingCancel);
      } else if (qrButton) {
        issueOwnerBookingQr(qrButton.dataset.bookingQr);
      } else if (paymentButton) {
        var bookingId = paymentButton.dataset.recordWalkinPayment;
        var method = window.prompt("Enter CASH or BANK_TRANSFER. Only record payment after the money has actually been received.", "CASH");
        method = String(method || "").trim().toUpperCase();
        if (["CASH", "BANK_TRANSFER"].indexOf(method) < 0) { if (method) toast("Choose CASH or BANK_TRANSFER."); return; }
        showActionConfirmation("Confirm payment received", "Record " + method.replace("_", " ") + " as received for this walk-in booking? This creates a SUCCESS Payment and asks Booking to confirm the Court session.", "Record payment", function () {
          ownerWalkInPaymentKeys[bookingId] = ownerWalkInPaymentKeys[bookingId] || walkInIdempotencyKey();
          paymentButton.disabled = true;
          window.OwnerBookingsApi.recordWalkInPayment(bookingId, method, ownerWalkInPaymentKeys[bookingId]).then(function (result) {
            if (result.notification_status === "SENT" && result.booking.status === "CONFIRMED") toast("Payment recorded and booking confirmed.");
            else toast("Payment was recorded. Booking confirmation is still pending; refresh before promising the reservation.");
            return loadOwnerBookings(false);
          }).catch(function (error) {
            toast(ownerBookingErrorMessage(error));
          }).finally(function () { paymentButton.disabled = false; });
        });
      }
    });
    var overdueRowsHost = document.getElementById("owner-overdue-rows");
    if (overdueRowsHost) overdueRowsHost.addEventListener("click", function (event) {
      var detailButton = event.target.closest("[data-overdue-detail]");
      var completeButton = event.target.closest("[data-overdue-complete]");
      var issueButton = event.target.closest("[data-overdue-issue]");
      if (detailButton) loadOwnerBookingDetail(detailButton.dataset.overdueDetail);
      else if (completeButton) completeOwnerBooking(completeButton.dataset.overdueComplete);
      else if (issueButton) {
        var issueType = String(window.prompt("Issue type: NO_SHOW, LEFT_EARLY, EQUIPMENT, DISPUTE, or OTHER", "OTHER") || "").trim().toUpperCase();
        if (["NO_SHOW", "LEFT_EARLY", "EQUIPMENT", "DISPUTE", "OTHER"].indexOf(issueType) < 0) { if (issueType) toast("Choose a supported issue type."); return; }
        var description = String(window.prompt("Describe the issue. This will be recorded without changing the booking status.", "") || "").trim();
        if (!description) return;
        issueButton.disabled = true;
        window.OwnerBookingsApi.reportIssue(issueButton.dataset.overdueIssue, { issue_type: issueType, description: description }).then(function (result) {
          if (!result || result.status !== "RECORDED") throw new Error("Booking Service did not confirm the issue report.");
          toast("Issue report recorded. Booking status was not changed.");
          return loadOwnerOverdueBookings();
        }).catch(function (error) {
          toast(ownerBookingErrorMessage(error));
        }).finally(function () { issueButton.disabled = false; });
      }
    });
    var scannerStart = document.querySelector("[data-scanner-start]");
    if (scannerStart) scannerStart.addEventListener("click", function () { if (!previewMode) startQrScanner(); });
    var scannerStop = document.querySelector("[data-scanner-stop]");
    if (scannerStop) scannerStop.addEventListener("click", function () { if (!previewMode) stopQrScanner(); });
    var demoQrSubmit = document.querySelector("[data-demo-qr-submit]");
    if (demoQrSubmit) demoQrSubmit.addEventListener("click", function () { if (!previewMode) checkDemoQr((document.getElementById("demo-qr-token").value || "").trim()); });
    var ownerQrSubmit = document.querySelector("[data-owner-qr-submit]");
    if (ownerQrSubmit) ownerQrSubmit.addEventListener("click", function () { if (!previewMode) submitOwnerCheckin((document.getElementById("owner-qr-token").value || "").trim()); });
    document.querySelectorAll("[data-copy-qr]").forEach(function (el) {
      el.addEventListener("click", function () {
        var token = el.dataset.copyQr;
        if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(token).then(function () { toast("Demo QR token copied."); }).catch(function () { toast("Copy was blocked; select the token text to copy it."); });
        else toast("Select the Demo token text and copy it manually.");
      });
    });
    document.querySelectorAll("[data-schedule-search], [data-schedule-court], [data-schedule-venue], [data-schedule-status]").forEach(function (el) {
      var applyFilters = function () {
        scheduleFilters.search = (document.querySelector("[data-schedule-search]") || {}).value || "";
        var dateFilter = document.querySelector("[data-schedule-date]");
        scheduleFilters.date = dateFilter ? dateFilter.dataset.dateValue || "" : "";
        scheduleFilters.courtId = (document.querySelector("[data-schedule-court]") || {}).value || "";
        scheduleFilters.venueId = (document.querySelector("[data-schedule-venue]") || {}).value || "";
        scheduleFilters.status = (document.querySelector("[data-schedule-status]") || {}).value || "";
        renderKeepingFocus(el);
      };
      el.addEventListener(el.matches("input[type=search]") ? "input" : "change", applyFilters);
    });
    document.querySelectorAll("[data-calendar-picker]").forEach(function (picker) {
      wireCalendarPicker(picker);
      if (calendarOpenIds[picker.dataset.calendarId]) {
        var popover = picker.querySelector("[data-calendar-popover]");
        var toggle = picker.querySelector("[data-calendar-toggle]");
        if (popover && toggle) { popover.hidden = false; picker.dataset.calendarOpen = "true"; toggle.setAttribute("aria-expanded", "true"); updateCalendarGrid(picker); }
      }
    });
    var scheduleReset = document.querySelector("[data-schedule-reset]");
    if (scheduleReset) scheduleReset.addEventListener("click", function () {
      scheduleFilters = scheduleUtils.emptyFilters();
      if (dataMode !== "demo") scheduleFilters.date = currentScheduleDate();
      calendarViews["schedule-filter"] = null;
      calendarOpenIds["schedule-filter"] = false;
      render();
      if (dataMode !== "demo") refreshSchedule();
    });
    var slotVenue = document.querySelector('[data-crud-form][data-crud-resource="slots"] [name="venue_id"]');
    var slotCourt = document.querySelector("[data-slot-court]");
    if (slotVenue && slotCourt) slotVenue.addEventListener("change", function () {
      var availableCourts = scheduleUtils.courtsForVenue(courtResources.courts.data, slotVenue.value).filter(function (court) { return court.status === "ACTIVE"; });
      if (dataMode === "demo") availableCourts = scheduleUtils.courtsForVenue(demoCourtData.courts, slotVenue.value);
      var previousCourtId = slotCourt.value;
      var keepPrevious = availableCourts.some(function (court) { return String(court.id) === String(previousCourtId); });
      slotCourt.innerHTML = '<option value="">' + (slotVenue.value ? (availableCourts.length ? "Choose court" : "No courts for this venue") : "Choose a venue first") + '</option>' + availableCourts.map(function (court) {
        return '<option value="' + esc(court.id) + '" ' + (keepPrevious && String(court.id) === String(previousCourtId) ? "selected" : "") + '>' + esc(court.name) + '</option>';
      }).join("");
    });
    var scheduleRetry = document.querySelector("[data-schedule-retry]");
    if (scheduleRetry) scheduleRetry.addEventListener("click", refreshSchedule);
  }
  function render() {
    var active = currentRoute();
    if (active === "login") {
      if (authUser) { location.hash = "#" + homeRouteForRole(authUser.role); return; }
      if (demoRole) { location.hash = "#" + homeRouteForRole(demoRole); return; }
      if (window.CourtApi.hasAccessToken()) { restoreAuthSession(); document.getElementById("app").innerHTML = '<main class="login-page"><section class="login-form-side"><div class="login-card">Checking your session...</div></section></main>'; return; }
      renderLogin(); return;
    }
    if (!demoRole && !authUser && window.CourtApi.hasAccessToken()) {
      restoreAuthSession();
      document.getElementById("app").innerHTML = '<main class="login-page"><section class="login-form-side"><div class="login-card">Checking your session...</div></section></main>';
      return;
    }
    if (!demoRole && !authUser) { location.hash = "#/login"; renderLogin(); return; }
    var role = currentRole();
    var requestedAdmin = active.indexOf("admin-") === 0 || active === "people" || active === "checkins";
    if (role === "OWNER" && requestedAdmin) { location.hash = "#/dashboard"; return; }
    if (role === "ADMIN" && !requestedAdmin) { location.hash = "#/admin-dashboard"; return; }
    if (active === "qr-checkin" && (scannerStarting || qrScanner || scannerInstance || scannerStopPromise) && document.getElementById("qr-reader")) {
      updateScannerState();
      updateScannerResult();
      return;
    }
    var admin = active.indexOf("admin-") === 0 || active === "people" || active === "checkins";
    if (!info[active]) active = admin ? "admin-dashboard" : "dashboard";
    var content = pageFor(active);
    renderShell(content, admin, active);
    wireActions();
    if (active === "reviews" || active === "admin-reviews") window.ManagementReviews.mount(active);
    if (active === "venues" || active === "admin-venues") applyRegistryFilters();
    var courtScreens = ["dashboard", "venues", "admin-venues", "schedule", "admin-schedule", "owner-bookings", "admin-bookings", "qr-checkin"];
    if (active === "qr-checkin" && dataMode === "demo" && !window.Html5Qrcode) {
      window.addEventListener("load", function () { updateScannerState(); }, { once: true });
    }
    if (dataMode === "api" && ["schedule", "admin-schedule"].indexOf(active) >= 0 && !scheduleFilters.date) {
      scheduleFilters.date = currentScheduleDate();
    }
    if (dataMode === "api" && courtScreens.indexOf(active) >= 0 && Object.keys(courtResources).every(function (key) { return courtResources[key].status === "idle"; })) {
      loadCourtResources(false);
    }
    if (active === "admin-dashboard" && dataMode === "api" && adminOverviewState.status === "idle") loadAdminOverview(false);
    if (active === "admin-venues" && dataMode === "api") loadAdminOwnerNames();
    if (active === "owner-bookings" && dataMode === "api" && ownerBookingsState.status === "idle") loadOwnerBookings();
    if (active === "people" && dataMode === "api" && adminUsersState.status === "idle") loadAdminPage("users", adminUsersFilters);
    if (active === "admin-bookings" && dataMode === "api" && adminBookingsState.status === "idle") loadAdminPage("bookings", adminBookingsFilters);
    if (active === "checkins" && dataMode === "api" && adminCheckinsState.status === "idle") loadAdminPage("checkins", adminCheckinsFilters);
    if (active === "admin-revenue" && dataMode === "api" && adminRevenueState.status === "idle") loadAdminRevenue();
    if (active === "revenue" && dataMode === "api" && ownerRevenueVenuesState.status === "idle") loadOwnerRevenueVenues();
  }
  function restoreAuthSession() {
    if (authRestorePromise) return authRestorePromise;
    authRestorePromise = window.CourtApi.get("/api/v1/users/me").then(function (user) {
      var role = String(user && user.role || "").toUpperCase();
      if (role !== "OWNER" && role !== "ADMIN") throw new Error("This Management Web is available to OWNER and ADMIN accounts.");
      authUser = user;
      demoRole = "";
      dataMode = "api";
      try { window.sessionStorage.removeItem("managementDemoRole"); } catch (error) { /* storage may be unavailable */ }
      if (currentRoute() === "login") location.hash = "#" + homeRouteForRole(role);
      else render();
    }).catch(function (error) {
      window.CourtApi.clearAccessToken();
      authUser = null;
      authRestorePromise = null;
      authMessage = error.message || "Your session has expired. Please sign in again.";
      location.hash = "#/login";
      renderLogin();
    }).finally(function () { authRestorePromise = null; });
    return authRestorePromise;
  }
  var renderedRoute = currentRoute();
  window.addEventListener("management:preview-role-change", function (event) {
    if (!previewMode) return;
    demoRole = event.detail && event.detail.role === "ADMIN" ? "ADMIN" : "OWNER";
    dataMode = "demo";
    authUser = null;
    location.hash = "#" + homeRouteForRole(demoRole);
    render();
  });
  var navigationStopPromise = null;
  window.addEventListener("hashchange", function () {
    var nextRoute = currentRoute();
    if (nextRoute !== renderedRoute) calendarOpenIds = {};
    if (navigationStopPromise) return;
    if (renderedRoute === "qr-checkin" && nextRoute !== "qr-checkin") {
      navigationStopPromise = stopQrScanner().then(function (stopped) {
        if (!stopped) {
          renderedRoute = "qr-checkin";
          if (currentRoute() !== "qr-checkin") location.hash = "#/qr-checkin";
          return;
        }
        renderedRoute = currentRoute();
        scannerState = "idle";
        render();
      }).catch(function (error) {
        scannerState = "error";
        scanResult = { ok: false, title: "Camera stop error", message: error && error.message ? error.message : "Could not stop the camera safely. Retry Stop Camera.", booking: null };
        updateScannerState("ERROR");
        updateScannerResult();
        renderedRoute = "qr-checkin";
        if (currentRoute() !== "qr-checkin") location.hash = "#/qr-checkin";
      }).finally(function () { navigationStopPromise = null; });
      return;
    }
    if (nextRoute === "qr-checkin") {
      renderedRoute = nextRoute;
      render();
      return;
    }
    renderedRoute = nextRoute;
    render();
  });
  window.addEventListener("beforeunload", function () { stopQrScanner(); });
  document.addEventListener("visibilitychange", function () { if (document.hidden && (qrScanner || scannerInstance || scannerStarting)) stopQrScanner(); });
  window.addEventListener("management:unauthorized", function () {
    if (!authUser || !window.CourtApi.hasAccessToken()) return;
    function expireSession() {
      clearSession();
      dataMode = "api";
      authMessage = "Your session expired. Please sign in again.";
      location.hash = "#/login";
      renderLogin();
    }
    if (currentRoute() === "qr-checkin" && (qrScanner || scannerInstance || scannerStarting)) {
      stopQrScanner().then(function (stopped) {
        if (stopped) expireSession();
        else toast("Your session expired. Stop the camera safely, then sign in again.");
      });
    } else expireSession();
  });
  document.addEventListener("qrscannerloaderror", function () {
    var start = document.querySelector("[data-scanner-start]");
    if (start && currentRoute() === "qr-checkin") { start.disabled = false; start.title = window.Html5QrcodeLoadError; }
  });
  document.addEventListener("click", function (event) {
    document.querySelectorAll('[data-calendar-picker][data-calendar-open="true"]').forEach(function (picker) {
      if (!picker.contains(event.target)) closeCalendarPicker(picker, false);
    });
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") document.querySelectorAll('[data-calendar-picker][data-calendar-open="true"]').forEach(function (picker) { closeCalendarPicker(picker, true); });
  });
  render();
})();
