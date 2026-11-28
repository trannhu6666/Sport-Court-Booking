(function () {
  "use strict";

  function escape(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function request(path) {
    return window.fetch(path, { headers: { Accept: "application/json" } }).then(function (response) {
      return response.json().catch(function () { return null; }).then(function (body) {
        if (!response.ok) {
          var error = new Error(body && body.detail ? String(body.detail) : "Court Service returned HTTP " + response.status + ".");
          error.status = response.status;
          throw error;
        }
        if (body === null) throw new Error("Court Service returned an unreadable response.");
        return body;
      });
    }).catch(function (error) {
      if (error.status) throw error;
      throw new Error("Could not connect to the Court Service through the Gateway.");
    });
  }

  function todayVn() {
    var parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(new Date());
    var values = {};
    parts.forEach(function (part) { if (part.type !== "literal") values[part.type] = part.value; });
    return values.year + "-" + values.month + "-" + values.day;
  }

  function money(value) {
    var amount = Number(value);
    return Number.isFinite(amount) ? new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(amount) : "Price unavailable";
  }

  function setMessage(element, message, kind) {
    if (!element) return;
    element.className = kind === "error" ? "alert alert-danger" : kind === "empty" ? "alert alert-light" : "text-secondary";
    element.textContent = message || "";
  }

  function venueCard(venue, compact, detailPrefix) {
    var activeCourts = (venue.courts || []).filter(function (court) { return court.status === "ACTIVE"; });
    if (!activeCourts.length) return "";
    return '<div class="col-md-6 col-xl-4"><article class="cb-card h-100 p-3"><div class="cb-eyebrow">' + escape(activeCourts.length) + ' active court' + (activeCourts.length === 1 ? "" : "s") + '</div><h3 class="h5 mt-2">' + escape(venue.name) + '</h3><p class="text-secondary mb-3">' + escape(venue.address) + '</p><div class="d-flex flex-wrap gap-2">' + activeCourts.slice(0, compact ? 2 : activeCourts.length).map(function (court) {
      return '<span class="badge text-bg-light">' + escape(court.name) + (court.sport_name ? " · " + escape(court.sport_name) : "") + '</span>';
    }).join("") + '</div><a class="btn btn-success btn-sm mt-3" href="' + (detailPrefix || "") + 'court-detail.html?venue_id=' + encodeURIComponent(venue.id) + '">View courts and times</a></article></div>';
  }

  function initHome() {
    var host = document.querySelector("[data-court-home-results]");
    if (!host) return;
    request("/api/v1/venues").then(function (venues) {
      if (!Array.isArray(venues)) throw new Error("Court Service returned an unexpected venue list.");
      var cards = venues.slice(0, 3).map(function (venue) { return venueCard(venue, true, "customer/"); }).filter(Boolean).join("");
      host.className = cards ? "row g-3 mt-1" : "alert alert-light mt-3";
      host.innerHTML = cards || "No active venues with active courts are available yet.";
    }).catch(function (error) {
      host.className = "alert alert-warning mt-3";
      host.textContent = "Venues are temporarily unavailable. " + error.message;
    });
  }

  function initSearch() {
    var form = document.querySelector("[data-court-search-form]");
    if (!form) return;
    var results = document.querySelector("[data-court-search-results]");
    var message = document.querySelector("[data-court-search-message]");
    var sportSelect = form.elements.sport_id;

    function loadSports() {
      return request("/api/v1/sports").then(function (sports) {
        if (!Array.isArray(sports)) throw new Error("Court Service returned an unexpected sports list.");
        sports.filter(function (sport) { return sport.status === "ACTIVE"; }).forEach(function (sport) {
          var option = document.createElement("option");
          option.value = String(sport.id);
          option.textContent = sport.name;
          sportSelect.appendChild(option);
        });
      });
    }

    function search() {
      var params = new URLSearchParams();
      ["keyword", "location", "sport_id"].forEach(function (key) {
        var value = String(form.elements[key].value || "").trim();
        if (value) params.set(key, value);
      });
      setMessage(message, "Loading venues…");
      results.innerHTML = "";
      return request("/api/v1/venues" + (params.size ? "?" + params.toString() : "")).then(function (venues) {
        if (!Array.isArray(venues)) throw new Error("Court Service returned an unexpected venue list.");
        var cards = venues.map(function (venue) { return venueCard(venue, false); }).filter(Boolean).join("");
        results.innerHTML = cards;
        setMessage(message, cards ? "Showing venues returned by Court Service." : "No active venues with active courts match your search.", "empty");
      }).catch(function (error) {
        setMessage(message, "Could not load venues. " + error.message, "error");
        results.innerHTML = '<button class="btn btn-outline-secondary" type="button" data-court-search-retry>Retry search</button>';
      });
    }

    form.addEventListener("submit", function (event) { event.preventDefault(); search(); });
    results.addEventListener("click", function (event) {
      if (event.target.closest("[data-court-search-retry]")) search();
    });
    loadSports().then(search).catch(function (error) {
      setMessage(message, "Could not load search filters. " + error.message, "error");
      results.innerHTML = '<button class="btn btn-outline-secondary" type="button" data-court-search-retry>Retry</button>';
    });
  }

  function initDetail() {
    var detailHost = document.querySelector("[data-court-detail-content]");
    if (!detailHost) return;
    var message = document.querySelector("[data-court-detail-message]");
    var params = new URLSearchParams(window.location.search);
    var venueId = params.get("venue_id");
    var initialCourtId = params.get("court_id");
    var list = document.querySelector("[data-court-detail-list]");
    var dateInput = document.getElementById("slot-date");
    var slotPicker = document.querySelector("[data-slot-picker]");
    var slotMessage = document.querySelector("[data-slot-message]");
    var slotResults = document.querySelector("[data-slot-results]");
    var selectedCourt = null;

    function loadSlots() {
      if (!selectedCourt) return;
      var targetDate = dateInput.value;
      setMessage(slotMessage, "Loading time slots…");
      slotResults.innerHTML = "";
      request("/api/v1/courts/" + encodeURIComponent(selectedCourt.id) + "/slots?date=" + encodeURIComponent(targetDate)).then(function (slots) {
        if (!Array.isArray(slots)) throw new Error("Court Service returned an unexpected time-slot list.");
        if (!slots.length) {
          setMessage(slotMessage, "No time slots are listed for this date.", "empty");
          return;
        }
        slotResults.innerHTML = slots.map(function (slot) {
          var available = slot.status === "AVAILABLE";
          return '<div class="col-sm-6 col-lg-4"><div class="cb-card h-100 p-3"><div class="d-flex justify-content-between gap-2"><strong>' + escape(String(slot.start_time).slice(0, 5)) + ' – ' + escape(String(slot.end_time).slice(0, 5)) + '</strong><span class="badge ' + (available ? "text-bg-success" : "text-bg-secondary") + '">' + escape(slot.status) + '</span></div>' + (available ? '<button type="button" class="btn btn-success btn-sm mt-3 w-100" data-select-slot="' + escape(slot.id) + '">Continue with this time</button>' : '<button type="button" class="btn btn-outline-secondary btn-sm mt-3 w-100" disabled>Unavailable</button>') + '</div></div>';
        }).join("");
        setMessage(slotMessage, "Only slots marked AVAILABLE can continue to booking.");
      }).catch(function (error) {
        setMessage(slotMessage, error.status === 404 ? "This court or date was not found." : "Could not load availability. " + error.message, "error");
        slotResults.innerHTML = '<button class="btn btn-outline-secondary" type="button" data-slot-retry>Retry</button>';
      });
    }

    list.addEventListener("click", function (event) {
      var button = event.target.closest("[data-view-slots]");
      if (!button) return;
      selectedCourt = JSON.parse(button.dataset.court);
      document.querySelector("[data-selected-court-name]").textContent = selectedCourt.name;
      slotPicker.hidden = false;
      loadSlots();
      slotPicker.scrollIntoView({ behavior: "smooth", block: "start" });
    });
    dateInput.value = todayVn();
    dateInput.min = todayVn();
    dateInput.addEventListener("change", loadSlots);
    slotResults.addEventListener("click", function (event) {
      if (event.target.closest("[data-slot-retry]")) { loadSlots(); return; }
      var button = event.target.closest("[data-select-slot]");
      if (!button || !selectedCourt) return;
      var slotId = button.dataset.selectSlot;
      if (!/^\d+$/.test(slotId) || Number(slotId) < 1) {
        setMessage(slotMessage, "Court Service returned an invalid slot ID.", "error");
        return;
      }
      var bridge = window.TV3Navigation && window.TV3Navigation.startBookingForSlot;
      if (typeof bridge !== "function") {
        setMessage(slotMessage, "Booking checkout is temporarily unavailable. Please try again later.", "error");
        return;
      }
      button.disabled = true;
      var started = bridge(Number(slotId));
      if (!started) {
        button.disabled = false;
        setMessage(slotMessage, "Could not open booking checkout. Please try again.", "error");
      }
    });

    if (!venueId || !/^\d+$/.test(venueId) || Number(venueId) < 1) {
      setMessage(message, "A valid venue was not selected. Return to court search and choose a venue.", "error");
      return;
    }
    request("/api/v1/venues/" + encodeURIComponent(venueId) + "/courts").then(function (venue) {
      if (!venue || !Array.isArray(venue.courts)) throw new Error("Court Service returned an unexpected venue response.");
      var courts = venue.courts.filter(function (court) { return court.status === "ACTIVE"; });
      document.getElementById("court-detail-title").textContent = venue.name;
      document.querySelector("[data-court-venue-address]").textContent = venue.address;
      list.innerHTML = courts.map(function (court) {
        var media = (court.media || []).filter(function (item) { return item.media_type === "IMAGE"; });
        var mediaUrl = media.length ? (media.find(function (item) { return item.is_primary; }) || media[0]).media_url : "";
        try {
          var parsedMediaUrl = new URL(mediaUrl, window.location.origin);
          if (parsedMediaUrl.protocol !== "https:" && parsedMediaUrl.protocol !== "http:") mediaUrl = "";
        } catch (_) { mediaUrl = ""; }
        var image = mediaUrl ? '<img class="img-fluid rounded mb-3" src="' + escape(mediaUrl) + '" alt="Court at ' + escape(venue.name) + '" loading="lazy">' : "";
        return '<div class="col-md-6"><article class="cb-card h-100 p-3">' + image + '<div class="cb-eyebrow">' + escape(court.sport_name || "Court") + '</div><h3 class="h5 mt-2">' + escape(court.name) + '</h3><p class="text-secondary">' + money(court.price_per_hour) + ' per hour</p><button type="button" class="btn btn-success btn-sm" data-view-slots data-court="' + escape(JSON.stringify(court)) + '">View available times</button></article></div>';
      }).join("") || '<div class="col-12"><p class="alert alert-light">This venue has no active courts available for public booking.</p></div>';
      detailHost.hidden = false;
      setMessage(message, "Choose an active court to see its schedule.");
      if (initialCourtId) {
        var button = Array.from(list.querySelectorAll("[data-view-slots]")).find(function (item) { return String(JSON.parse(item.dataset.court).id) === initialCourtId; });
        if (button) button.click();
      }
    }).catch(function (error) {
      setMessage(message, error.status === 404 ? "Venue not found or no longer active." : "Could not load venue details. " + error.message, "error");
      message.insertAdjacentHTML("beforeend", ' <a class="alert-link" href="find-courts.html">Back to court search</a>');
    });
  }

  initHome();
  initSearch();
  initDetail();
})();
