(function () {
  "use strict";

  var SLOT_KEY = "tv3.selectedSlotId";
  var SLOTS_KEY = "tv3.selectedSlotIds";
  var pathParts = location.pathname.split("/").filter(Boolean);
  var nested = pathParts.length > 1;
  var rootPrefix = nested ? "../" : "";
  var customerPrefix = nested ? "" : "customer/";
  var header = document.querySelector(".cb-site-nav");
  var page = document.body.dataset.page || "";

  function authBridgeAvailable() {
    return Boolean(window.AUTH && typeof window.AUTH.getAccessToken === "function");
  }

  function syncCustomerMenu() {
    if (!header || !window.bootstrap || !window.bootstrap.Collapse) return;
    var nav = header.querySelector("#cb-customer-navigation");
    var toggle = header.querySelector(".cb-customer-menu-toggle");
    if (!nav || !toggle) return;
    var collapse = window.bootstrap.Collapse.getOrCreateInstance(nav, { toggle: false });
    toggle.addEventListener("click", function () { collapse.toggle(); });
    nav.addEventListener("shown.bs.collapse", function () { toggle.setAttribute("aria-expanded", "true"); });
    nav.addEventListener("hidden.bs.collapse", function () { toggle.setAttribute("aria-expanded", "false"); });
  }

  function getSelectedSlotId() {
    try { return sessionStorage.getItem(SLOT_KEY); }
    catch (_) { return null; }
  }

  function getSelectedSlotIds() {
    try {
      var value = sessionStorage.getItem(SLOTS_KEY);
      if (value) {
        var ids = JSON.parse(value);
        return Array.isArray(ids) ? ids : [];
      }
      var legacy = getSelectedSlotId();
      return legacy ? [Number(legacy)] : [];
    } catch (_) { return []; }
  }

  function clearSelectedSlot() {
    try {
      sessionStorage.removeItem(SLOT_KEY);
      sessionStorage.removeItem(SLOTS_KEY);
      sessionStorage.removeItem("tv3.selectionMode");
      sessionStorage.removeItem("tv3.selectionBookingId");
    }
    catch (_) { /* Storage may be disabled by the browser. */ }
  }

  function startBookingForSlot(slotId) {
    return startBookingForSlots([slotId], null);
  }

  function startBookingForSlots(slotIds, bookingId) {
    if (!Array.isArray(slotIds) || !slotIds.length) return false;
    var normalized = slotIds.map(function (slotId) { return String(slotId == null ? "" : slotId).trim(); });
    if (normalized.some(function (id) { return !/^\d+$/.test(id) || Number(id) < 1; }) || new Set(normalized).size !== normalized.length) return false;
    var existingBooking = bookingId == null ? "" : String(bookingId).trim();
    if (existingBooking && (!/^\d+$/.test(existingBooking) || Number(existingBooking) < 1)) return false;
    try {
      sessionStorage.setItem("tv3.checkoutReturnUrl", location.pathname + location.search);
      sessionStorage.setItem(SLOTS_KEY, JSON.stringify(normalized.map(Number)));
      if (normalized.length === 1) sessionStorage.setItem(SLOT_KEY, normalized[0]);
      else sessionStorage.removeItem(SLOT_KEY);
      sessionStorage.setItem("tv3.selectionMode", existingBooking ? "add" : "create");
      sessionStorage.setItem("tv3.selectionBookingId", existingBooking);
      var destination = customerPrefix + "booking-payment.html";
      if (existingBooking) destination += "?booking_id=" + encodeURIComponent(existingBooking);
      location.href = destination;
      return true;
    } catch (_) {
      return false;
    }
  }

  function openBookingCheckout(bookingId) {
    var normalized = String(bookingId == null ? "" : bookingId).trim();
    if (!/^\d+$/.test(normalized) || Number(normalized) < 1) return false;
    clearSelectedSlot();
    try { sessionStorage.setItem("tv3.checkoutReturnUrl", location.pathname + location.search); } catch (_) { /* Referrer remains a fallback. */ }
    location.href = customerPrefix + "booking-payment.html?booking_id=" + encodeURIComponent(normalized);
    return true;
  }

  window.TV3Navigation = {
    startBookingForSlot: startBookingForSlot,
    startBookingForSlots: startBookingForSlots,
    openBookingCheckout: openBookingCheckout,
    getSelectedSlotId: getSelectedSlotId,
    getSelectedSlotIds: getSelectedSlotIds,
    getSelectionMode: function () { try { return sessionStorage.getItem("tv3.selectionMode") || ""; } catch (_) { return ""; } },
    getSelectionBookingId: function () { try { return sessionStorage.getItem("tv3.selectionBookingId") || ""; } catch (_) { return ""; } },
    getCheckoutReturnUrl: function () { try { return sessionStorage.getItem("tv3.checkoutReturnUrl") || ""; } catch (_) { return ""; } },
    clearSelectedSlot: clearSelectedSlot,
    authBridgeAvailable: authBridgeAvailable
  };

  if (!header) return;
  var bookingPages = ["customer-history", "customer-detail", "customer-payment", "customer-qr", "customer-checkin-success"];
  var active = page === "customer-home" ? "home" :
    page === "customer-courts" || page === "customer-court-detail" ? "courts" :
      bookingPages.indexOf(page) >= 0 ? "bookings" : page === "customer-account" ? "account" : "";
  var keepMemberLinks = ["customer-history", "customer-account"].indexOf(page) >= 0;
  header.innerHTML = '<div class="container-fluid px-3 px-lg-5"><div class="d-flex flex-wrap align-items-center justify-content-between py-3 gap-2">' +
    '<a class="cb-brand" href="' + rootPrefix + 'customer.html"><span class="cb-brand-mark"><i class="bi bi-trophy"></i></span>CourtBook</a>' +
    '<button class="cb-customer-menu-toggle" type="button" aria-controls="cb-customer-navigation" aria-expanded="false" aria-label="Toggle navigation"><i class="bi bi-list"></i></button>' +
    '<nav id="cb-customer-navigation" class="collapse cb-customer-links d-md-flex" aria-label="Customer navigation"></nav></div></div>';
  var navigation = header.querySelector("#cb-customer-navigation");
  function renderLinks(signedIn) {
    var guestActions = document.querySelector("[data-guest-home-actions]");
    var authenticatedActions = document.querySelector("[data-auth-home-actions]");
    if (guestActions) guestActions.hidden = signedIn;
    if (authenticatedActions) authenticatedActions.hidden = !signedIn;
    var links = [
      ["Home", rootPrefix + "customer.html", "bi-house", active === "home"],
      ["Find courts", rootPrefix + "customer/find-courts.html", "bi-search", active === "courts"],
      ...(signedIn || keepMemberLinks ? [["My bookings", rootPrefix + "customer/my-bookings.html", "bi-journal-check", active === "bookings"], ["Account", rootPrefix + "customer/account.html", "bi-person-circle", active === "account"]] : [["Login", customerPrefix + "sign-in.html", "bi-box-arrow-in-right", false]])
    ];
    navigation.innerHTML = links.map(function (item) {
      return '<a class="cb-nav-link ' + (item[3] ? "active" : "") + '" href="' + item[1] + '"' + (item[3] ? ' aria-current="page"' : "") + '><i class="bi ' + item[2] + ' me-1"></i>' + item[0] + '</a>';
    }).join("");
  }
  function refreshNavigation() {
    var signedIn = false;
    try { signedIn = Boolean(window.AUTH && typeof window.AUTH.hasAccessToken === "function" && window.AUTH.hasAccessToken()); } catch (_) { signedIn = false; }
    renderLinks(signedIn);
  }
  refreshNavigation();
  window.addEventListener("pageshow", function (event) {
    if (event.persisted) refreshNavigation();
  });
  window.addEventListener("storage", function (event) {
    if (["access_token", "access_token_expires_at", "user_role"].indexOf(event.key) >= 0) refreshNavigation();
  });
  navigation.addEventListener("click", function (event) {
    if (!event.target.closest("a")) return;
    var nav = header.querySelector("#cb-customer-navigation");
    var toggle = header.querySelector(".cb-customer-menu-toggle");
    if (nav && nav.classList.contains("show") && toggle && window.bootstrap && window.bootstrap.Collapse) window.bootstrap.Collapse.getOrCreateInstance(nav).hide();
  });
  document.querySelectorAll('a[href="#explore-places"]').forEach(function (link) {
    link.addEventListener("click", function (event) {
      var target = document.getElementById("explore-places");
      if (!target) return;
      event.preventDefault();
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  });
  syncCustomerMenu();
  document.querySelector(".cb-mobile-nav")?.remove();
})();
