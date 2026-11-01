(function () {
  "use strict";

  var SLOT_KEY = "tv3.selectedSlotId";
  var pathParts = location.pathname.split("/").filter(Boolean);
  var nested = pathParts.length > 1;
  var rootPrefix = nested ? "../" : "";
  var customerPrefix = nested ? "" : "customer/";
  var header = document.querySelector(".cb-site-nav");
  var page = document.body.dataset.page || "";

  function authBridgeAvailable() {
    return Boolean(window.TV1_AUTH && typeof window.TV1_AUTH.getAccessToken === "function");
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

  function clearSelectedSlot() {
    try { sessionStorage.removeItem(SLOT_KEY); }
    catch (_) { /* Storage may be disabled by the browser. */ }
  }

  function startBookingForSlot(slotId) {
    var normalized = String(slotId == null ? "" : slotId).trim();
    if (!/^\d+$/.test(normalized) || Number(normalized) < 1) return false;
    try {
      sessionStorage.setItem(SLOT_KEY, normalized);
      location.href = customerPrefix + "booking-payment.html";
      return true;
    } catch (_) {
      return false;
    }
  }

  window.TV3Navigation = {
    startBookingForSlot: startBookingForSlot,
    getSelectedSlotId: getSelectedSlotId,
    clearSelectedSlot: clearSelectedSlot,
    authBridgeAvailable: authBridgeAvailable
  };

  if (!header) return;
  var bookingPages = ["customer-history", "customer-detail", "customer-payment", "customer-qr", "customer-checkin-success"];
  var active = page === "customer-home" ? "home" :
    page === "customer-courts" || page === "customer-court-detail" ? "courts" :
      bookingPages.indexOf(page) >= 0 ? "bookings" : page === "customer-account" ? "account" : "";
  var links = [
    ["Home", rootPrefix + "customer.html", "bi-house", active === "home"],
    ["Find courts", rootPrefix + "customer/find-courts.html", "bi-search", active === "courts"],
    ["My bookings", rootPrefix + "customer/my-bookings.html", "bi-journal-check", active === "bookings"],
    ["Account", rootPrefix + "customer/account.html", "bi-person-circle", active === "account"]
  ];
  header.innerHTML = '<div class="container-fluid px-3 px-lg-5"><div class="d-flex flex-wrap align-items-center justify-content-between py-3 gap-2">' +
    '<a class="cb-brand" href="' + rootPrefix + 'customer.html"><span class="cb-brand-mark"><i class="bi bi-trophy"></i></span>CourtBook</a>' +
    '<button class="cb-customer-menu-toggle" type="button" aria-controls="cb-customer-navigation" aria-expanded="false" aria-label="Toggle navigation"><i class="bi bi-list"></i></button>' +
    '<nav id="cb-customer-navigation" class="collapse cb-customer-links d-md-flex" aria-label="Customer navigation">' + links.map(function (item) {
      return '<a class="cb-nav-link ' + (item[3] ? "active" : "") + '" href="' + item[1] + '"' + (item[3] ? ' aria-current="page"' : "") + '><i class="bi ' + item[2] + ' me-1"></i>' + item[0] + '</a>';
    }).join("") + '</nav><span class="cb-nav-account"><i class="bi bi-shield-lock me-1"></i>Customer account</span></div></div>';
  header.querySelectorAll(".cb-customer-links a").forEach(function (link) {
    link.addEventListener("click", function () {
      var nav = header.querySelector("#cb-customer-navigation");
      var toggle = header.querySelector(".cb-customer-menu-toggle");
      if (nav && nav.classList.contains("show") && toggle && window.bootstrap && window.bootstrap.Collapse) window.bootstrap.Collapse.getOrCreateInstance(nav).hide();
    });
  });
  syncCustomerMenu();
  document.querySelector(".cb-mobile-nav")?.remove();
})();
