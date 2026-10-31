(function () {
  "use strict";

  var header = document.querySelector(".cb-site-nav");
  if (!header) return;
  var nested = location.pathname.split("/").filter(Boolean).length > 1;
  var root = nested ? "../customer.html" : "customer.html";
  var payment = nested ? "booking-payment.html" : "customer/booking-payment.html";
  var page = document.body.dataset.page || "";
  var active = page === "customer-payment" ? "payment" : page === "customer-history" ? "history" : "";
  var links = [
    ["Browse courts", root + "#court-discovery", "bi-search", ""],
    ["Court details", root + "#court-details", "bi-info-circle", ""],
    ["Date & time", root + "#date-time", "bi-calendar3", ""],
    ["Booking & payment", payment, "bi-credit-card", active === "payment" ? "active" : ""],
    ["My bookings", root, "bi-journal-check", active === "history" ? "active" : ""],
    ["Profile", root + "#customer-profile", "bi-person", ""]
  ];
  header.innerHTML = '<div class="container-fluid px-3 px-lg-5"><div class="d-flex flex-wrap align-items-center justify-content-between py-3 gap-2">' +
    '<a class="cb-brand" href="' + root + '"><span class="cb-brand-mark"><i class="bi bi-trophy"></i></span>CourtBook</a>' +
    '<button class="cb-customer-menu-toggle" type="button" data-bs-toggle="collapse" data-bs-target="#cb-customer-navigation" aria-controls="cb-customer-navigation" aria-expanded="false" aria-label="Toggle navigation"><i class="bi bi-list"></i></button>' +
    '<nav id="cb-customer-navigation" class="collapse cb-customer-links d-md-flex" aria-label="Customer navigation">' + links.map(function (item) {
      return '<a class="cb-nav-link ' + item[3] + '" href="' + item[1] + '"><i class="bi ' + item[2] + ' me-1"></i>' + item[0] + '</a>';
    }).join("") + '</nav></div></div>';
  document.querySelector(".cb-mobile-nav")?.remove();
})();
