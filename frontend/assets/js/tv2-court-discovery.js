(function () {
  "use strict";

  function escape(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function request(path) {
    return window.fetch(path, {
      headers: {
        Accept: "application/json",
        "ngrok-skip-browser-warning": "true"
      }
    }).then(function (response) {
      return response.json().catch(function () { return null; }).then(function (body) {
        if (!response.ok) {
          var error = new Error(body && body.detail ? String(body.detail) : "Request failed (HTTP " + response.status + ").");
          error.status = response.status;
          throw error;
        }
        if (body === null) throw new Error("The service returned an unreadable response.");
        return body;
      });
    }).catch(function (error) {
      if (error.status) throw error;
      throw new Error("Could not load court information right now.");
    });
  }


  // A Customer may have only one active draft HOLD session. Always return them
  // to that court instead of letting discovery start a second selection.
  async function getActiveCustomerDraft() {
    if (!window.AUTH || typeof window.AUTH.hasAccessToken !== "function" || !window.AUTH.hasAccessToken()) return null;
    if (!window.TV3 || typeof window.TV3.request !== "function") {
      throw new Error("We couldn't verify your current draft. Please open My Bookings and try again.");
    }
    var bookings = await window.TV3.request("booking", "/api/v1/bookings/me?offset=0&limit=50");
    var now = Date.now();
    return (Array.isArray(bookings) ? bookings : []).find(function (booking) {
      var expiry = window.TV3.timestamp(booking.hold_expires_at);
      return booking.status === "PENDING_PAYMENT" &&
        booking.hold_session_status === "ACTIVE" &&
        Number.isFinite(expiry) && expiry > now;
    }) || null;
  }

  function draftCourtUrl(booking) {
    var heldSlot = (booking.slots || []).find(function (slot) { return slot.status === "HELD"; });
    var pathname = window.location.pathname;
    var customerBase = pathname.indexOf("/customer/") >= 0
      ? pathname.slice(0, pathname.lastIndexOf("/") + 1)
      : pathname.slice(0, pathname.lastIndexOf("/") + 1) + "customer/";
    var target = new URL(customerBase + "court-detail.html", window.location.origin);
    target.searchParams.set("venue_id", String(booking.venue_id));
    target.searchParams.set("court_id", String(booking.court_id));
    if (heldSlot && heldSlot.slot_date) target.searchParams.set("date", String(heldSlot.slot_date));
    target.searchParams.set("edit_booking_id", String(booking.id));
    return target.pathname + target.search;
  }

  async function redirectToExistingDraft(messageElement) {
    var draft;
    try {
      draft = await getActiveCustomerDraft();
    } catch (error) {
      var warning = error.message || "Could not verify your current draft. Open My Bookings and try again.";
      if (messageElement) setMessage(messageElement, warning, "error");
      else window.alert(warning);
      return true;
    }
    if (!draft) return false;
    var warning = "You already have a draft booking. Please continue with the court in your draft, change its time slots, or discard it before choosing another court.";
    if (messageElement) setMessage(messageElement, warning, "warning");
    window.alert(warning);
    window.location.assign(draftCourtUrl(draft));
    return true;
  }

  function todayVn() {
    var parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit"
    }).formatToParts(new Date());
    var values = {};
    parts.forEach(function (part) { if (part.type !== "literal") values[part.type] = part.value; });
    return values.year + "-" + values.month + "-" + values.day;
  }

  function nowVnClock() {
    var parts = new Intl.DateTimeFormat("en-GB", {
      timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
    }).formatToParts(new Date());
    var values = {};
    parts.forEach(function (part) { if (part.type !== "literal") values[part.type] = part.value; });
    return values.hour + ":" + values.minute + ":" + values.second;
  }

  function money(value) {
    var amount = Number(value);
    return Number.isFinite(amount) ? new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(amount) : "Price unavailable";
  }

  function setMessage(element, message, kind) {
    if (!element) return;
    element.className = kind === "error" ? "alert alert-danger" : kind === "warning" ? "alert alert-warning" : kind === "empty" ? "alert alert-light" : "text-secondary";
    element.textContent = message || "";
  }

  function safeImageUrl(media) {
    var item = (media || []).filter(function (entry) { return entry.media_type === "IMAGE" && entry.media_url; }).find(function (entry) { return entry.is_primary; }) ||
      (media || []).find(function (entry) { return entry.media_type === "IMAGE" && entry.media_url; });
    if (!item) return "";
    try {
      var url = new URL(item.media_url, window.location.origin);
      return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
    } catch (_) { return ""; }
  }

  function safeVenueImageUrl(imageUrl) {
    if (typeof imageUrl !== "string" || !imageUrl) return "";
    try {
      var url = new URL(imageUrl, window.location.origin);
      return url.protocol === "https:" ? url.href : "";
    } catch (_) { return ""; }
  }

  function bindImageFallbacks(host) {
    host.querySelectorAll("img[data-court-image]").forEach(function (img) {
      img.addEventListener("error", function () {
        var placeholder = document.createElement("div");
        placeholder.className = "cb-court-image-placeholder mb-3";
        placeholder.innerHTML = '<i class="bi bi-image" aria-hidden="true"></i><span>Image unavailable</span>';
        img.replaceWith(placeholder);
      }, { once: true });
    });
  }

  function venueCard(venue, compact, detailPrefix) {
    var activeCourts = (venue.courts || []).filter(function (court) { return court.status === "ACTIVE"; });
    if (!activeCourts.length) return "";
    var imageUrl = safeVenueImageUrl(venue.image_url) || activeCourts.map(function (court) { return safeImageUrl(court.media); }).find(Boolean) || "";
    var image = imageUrl ? '<img data-court-image class="cb-venue-image mb-3" src="' + escape(imageUrl) + '" alt="Sports venue ' + escape(venue.name) + '" loading="lazy">' : '<div class="cb-court-image-placeholder mb-3" aria-label="Venue image unavailable"><i class="bi bi-image" aria-hidden="true"></i><span>Venue photo unavailable</span></div>';
    return '<div class="col-md-6 col-xl-4"><article class="cb-card h-100 p-3">' + image + '<div class="cb-eyebrow">' + escape(activeCourts.length) + ' active court' + (activeCourts.length === 1 ? "" : "s") + '</div><h3 class="h5 mt-2">' + escape(venue.name) + '</h3><p class="text-secondary mb-3">' + escape(venue.address || "Location unavailable") + '</p><div class="d-grid gap-2">' + activeCourts.slice(0, compact ? 2 : activeCourts.length).map(function (court) {
      return '<div class="d-flex flex-wrap align-items-center justify-content-between gap-2"><span class="badge text-bg-light">' + escape(court.name) + (court.sport_name ? " · " + escape(court.sport_name) : "") + '</span><span class="small text-secondary">' + escape(money(court.price_per_hour)) + '/hour</span></div>';
    }).join("") + '</div><a class="btn btn-success btn-sm mt-3" href="' + (detailPrefix || "") + 'court-detail.html?venue_id=' + encodeURIComponent(venue.id) + '">View courts and times</a></article></div>';
  }

  function initHome() {
    var host = document.querySelector("[data-court-home-results]");
    if (!host) return;
    function load() {
      host.textContent = "Finding places to play…";
      request("/api/v1/venues").then(function (venues) {
        if (!Array.isArray(venues)) throw new Error("The venue information could not be loaded.");
        var cards = venues.filter(function (venue) { return venue.status === "ACTIVE"; }).map(function (venue) { return venueCard(venue, true, "customer/"); }).filter(Boolean).slice(0, 3).join("");
        host.className = cards ? "row g-3 mt-1" : "alert alert-light mt-3";
        host.innerHTML = cards || "No active venues with active courts are available yet.";
        bindImageFallbacks(host);
      }).catch(function () {
        host.className = "alert alert-warning mt-3";
        host.innerHTML = 'Courts are temporarily unavailable. <button class="btn btn-sm btn-outline-secondary ms-2" type="button" data-court-home-retry>Try again</button>';
      });
    }
    host.addEventListener("click", async function (event) {
      if (event.target.closest("[data-court-home-retry]")) { load(); return; }
      var courtLink = event.target.closest('a[href*="court-detail.html"]');
      if (!courtLink || !window.AUTH || !window.AUTH.hasAccessToken()) return;
      event.preventDefault();
      if (!await redirectToExistingDraft(null)) window.location.assign(courtLink.href);
    });
    load();
  }

  function initSearch() {
    var form = document.querySelector("[data-court-search-form]");
    if (!form) return;
    var results = document.querySelector("[data-court-search-results]");
    var message = document.querySelector("[data-court-search-message]");
    var sportSelect = form.elements.sport_id;

    function loadSports() {
      return request("/api/v1/sports").then(function (sports) {
        if (!Array.isArray(sports)) throw new Error("The sport filters could not be loaded.");
        sports.filter(function (sport) { return sport.status === "ACTIVE"; }).forEach(function (sport) {
          var option = document.createElement("option");
          option.value = String(sport.id);
          option.textContent = sport.name;
          sportSelect.appendChild(option);
        });
      });
    }

    function search() {
      var requestNumber = (form.dataset.searchRequest || 0) * 1 + 1;
      form.dataset.searchRequest = String(requestNumber);
      var params = new URLSearchParams();
      ["keyword", "sport_id"].forEach(function (key) {
        var value = String(form.elements[key].value || "").trim();
        if (value) params.set(key, value);
      });
      setMessage(message, "Finding courts…");
      results.innerHTML = "";
      return request("/api/v1/venues" + (params.size ? "?" + params.toString() : "")).then(function (venues) {
        if (requestNumber !== Number(form.dataset.searchRequest)) return;
        if (!Array.isArray(venues)) throw new Error("The venue information could not be loaded.");
        var cards = venues.map(function (venue) { return venueCard(venue, false); }).filter(Boolean).join("");
        results.innerHTML = cards;
        bindImageFallbacks(results);
        setMessage(message, cards ? "" : "No active venues with active courts match your search.", cards ? "" : "empty");
      }).catch(function (error) {
        if (requestNumber !== Number(form.dataset.searchRequest)) return;
        setMessage(message, "Could not load venues. " + error.message, "error");
        results.innerHTML = '<button class="btn btn-outline-secondary" type="button" data-court-search-retry>Retry search</button>';
      });
    }

    var searchTimer;
    form.addEventListener("submit", function (event) { event.preventDefault(); search(); });
    form.addEventListener("input", function (event) {
      if (event.target.matches("input")) {
        clearTimeout(searchTimer);
        searchTimer = setTimeout(search, 250);
      }
    });
    sportSelect.addEventListener("change", search);
    results.addEventListener("click", async function (event) {
      if (event.target.closest("[data-court-search-retry]")) { search(); return; }
      var courtLink = event.target.closest('a[href*="court-detail.html"]');
      if (!courtLink || !window.AUTH || !window.AUTH.hasAccessToken()) return;
      event.preventDefault();
      if (!await redirectToExistingDraft(message)) window.location.assign(courtLink.href);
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
    var venueImage = document.querySelector("[data-court-venue-image]");
    var dateInput = document.getElementById("slot-date");
    var slotPicker = document.querySelector("[data-slot-picker]");
    var slotMessage = document.querySelector("[data-slot-message]");
    var slotResults = document.querySelector("[data-slot-results]");
    var selectionPanel = document.querySelector("[data-slot-selection]");
    var selectedCount = document.querySelector("[data-selected-slot-count]");
    var selectedEstimate = document.querySelector("[data-selected-slot-estimate]");
    var continueButton = document.querySelector("[data-continue-booking]");
    var selectedCourt = null;
    var selectedSlots = new Map();
    var originalHeldIds = new Set();
    var editBookingId = params.get("edit_booking_id");
    var editBooking = null;

    var reviewPanel = document.querySelector("[data-review-panel]");
    var reviewMessage = document.querySelector("[data-review-message]");
    var reviewList = document.querySelector("[data-review-list]");
    var reviewAverage = document.querySelector("[data-review-average]");
    var reviewCount = document.querySelector("[data-review-count]");
    var reviewOffset = 0;
    var reviewLimit = 3;
    var reviewHasMore = false;
    var reviewLoadingMore = false;
    var reviewCourtId = null;

    function reviewDate(value) {
      if (!value) return "Date unavailable";

      var raw = String(value);
      if (!/[zZ]|[+-]\d{2}:?\d{2}$/.test(raw)) {
        raw += "Z";
      }

      var date = new Date(raw);
      if (Number.isNaN(date.getTime())) return "Date unavailable";

      return new Intl.DateTimeFormat("en-GB", {
        timeZone: "Asia/Ho_Chi_Minh",
        day: "2-digit",
        month: "2-digit",
        year: "numeric"
      }).format(date);
    }

    function renderReviews(data, append) {
      var reviews = Array.isArray(data.reviews) ? data.reviews : [];

      reviewAverage.textContent =
        Number(data.average_rating || 0).toFixed(1) + " / 5";
      reviewCount.textContent = String(data.total_reviews || 0);
      reviewHasMore = Boolean(data.has_more);

      if (!append) reviewList.innerHTML = "";

      if (!append && !reviews.length) {
        reviewList.innerHTML =
          '<p class="text-secondary mb-0">' +
          'No reviews have been published for this court yet.' +
          '</p>';
        return;
      }

      var existingMoreButton = reviewList.querySelector("[data-review-load-more]");
      if (existingMoreButton) existingMoreButton.remove();

      var markup = reviews.map(function (review) {
        var stars = "★".repeat(Number(review.rating || 0)) +
          "☆".repeat(5 - Number(review.rating || 0));
        var comment = String(review.comment || "");
        var expandable = comment.length > 180;
        var reply = review.owner_reply
          ? '<div class="mt-2 p-2 bg-light rounded">' +
          '<strong>Owner reply</strong><p class="mb-0">' +
          escape(review.owner_reply) +
          '</p></div>'
          : "";

        return '<article class="border rounded p-3">' +
          '<div class="d-flex justify-content-between flex-wrap gap-2">' +
          '<strong>' + escape(review.customer_name) + '</strong>' +
          '<span class="text-warning">' + stars + '</span>' +
          '</div>' +
          '<p class="cb-review-comment mb-1 mt-2' + (expandable ? ' is-collapsed' : '') + '" data-review-comment>' +
          escape(comment) + '</p>' +
          (expandable ? '<button type="button" class="btn btn-link btn-sm p-0" data-review-expand>Read more</button>' : '') +
          '<small class="text-secondary d-block mt-1">' +
          reviewDate(review.created_at) +
          '</small>' +
          reply +
          '</article>';
      }).join("");

      reviewList.insertAdjacentHTML("beforeend", markup);
      reviewOffset += reviews.length;

      if (reviewHasMore) {
        reviewList.insertAdjacentHTML("beforeend",
          '<div class="text-center" data-review-load-more-wrap>' +
          '<button type="button" class="btn btn-outline-secondary btn-sm" data-review-load-more>' +
          'Show more reviews</button></div>');
      }
    }

    function loadCourtReviews(courtId, append) {
      if (!reviewPanel) return Promise.resolve();
      if (reviewLoadingMore) return Promise.resolve();
      if (!append) {
        reviewCourtId = courtId;
        reviewOffset = 0;
        reviewHasMore = false;
      }

      reviewPanel.hidden = false;
      if (!append) reviewList.textContent = "Loading reviews...";
      reviewMessage.textContent = "";
      reviewLoadingMore = true;

      return request(
        "/api/v1/courts/" +
        encodeURIComponent(courtId) +
        "/reviews?limit=" + reviewLimit + "&offset=" + reviewOffset
      ).then(function (data) {
        renderReviews(data, Boolean(append));
      }).catch(function (error) {
        if (!append) reviewList.textContent = "";
        reviewMessage.textContent =
          "Could not load reviews. " + error.message;
      }).finally(function () {
        reviewLoadingMore = false;
        var button = reviewList.querySelector("[data-review-load-more]");
        if (button) {
          button.disabled = false;
          button.textContent = "Show more reviews";
        }
      });
    }

    if (reviewList) {
      reviewList.addEventListener("click", function (event) {
        var moreButton = event.target.closest("[data-review-load-more]");
        if (moreButton) {
          moreButton.disabled = true;
          moreButton.textContent = "Loading…";
          loadCourtReviews(reviewCourtId, true);
          return;
        }

        var expandButton = event.target.closest("[data-review-expand]");
        if (expandButton) {
          var comment = expandButton.parentElement.querySelector("[data-review-comment]");
          if (!comment) return;
          var expanded = comment.classList.toggle("is-expanded");
          comment.classList.toggle("is-collapsed", !expanded);
          expandButton.textContent = expanded ? "Show less" : "Read more";
        }
      });
    }

    var selectionInFlight = false;
    var selectionOperationKey = null;
    var selectionOperationIdentity = null;
    var availabilityLoading = false;
    var slotRequestNumber = 0;

    function renderSelection() {
      var slots = Array.from(selectedSlots.values());
      if (selectionPanel) selectionPanel.hidden = slots.length === 0;
      if (selectedCount) selectedCount.textContent = String(slots.length);
      var hourlyRate = Number(selectedCourt && selectedCourt.price_per_hour);
      var estimate = slots.reduce(function (sum, slot) {
        var start = String(slot.start_time || "").split(":").map(Number);
        var end = String(slot.end_time || "").split(":").map(Number);
        var duration = ((end[0] * 60 + end[1]) - (start[0] * 60 + start[1])) / 60;
        return sum + (Number.isFinite(hourlyRate) && duration > 0 ? hourlyRate * duration : 0);
      }, 0);
      if (selectedEstimate) selectedEstimate.textContent = slots.length && Number.isFinite(hourlyRate)
        ? money(estimate) : "Unavailable";
      if (continueButton) {
        continueButton.disabled = slots.length === 0 || availabilityLoading || selectionInFlight;
        continueButton.textContent = editBookingId ? "Update selection and continue" : "Continue to checkout";
      }
      slotResults.querySelectorAll("[data-slot-select]").forEach(function (input) {
        var selected = selectedSlots.has(String(input.value));
        input.setAttribute("aria-pressed", selected ? "true" : "false");
        input.classList.toggle("is-selected", selected);
        var state = input.querySelector("[data-slot-state]");
        if (state) state.textContent = selected ? "Selected" : "Select this time";
        var badge = input.querySelector(".badge");
        if (badge) {
          badge.textContent = selected ? "SELECTED" : "AVAILABLE";
          badge.className = "badge " + (selected ? "text-bg-primary" : "text-bg-success");
        }
      });
    }

    function loadSlots() {
      if (!selectedCourt) return;
      var requestNumber = ++slotRequestNumber;
      var targetDate = dateInput.value;
      availabilityLoading = true;
      renderSelection();
      setMessage(slotMessage, "Loading time slots…");
      slotResults.innerHTML = "";
      request("/api/v1/courts/" + encodeURIComponent(selectedCourt.id) + "/slots?date=" + encodeURIComponent(targetDate)).then(function (slots) {
        if (requestNumber !== slotRequestNumber) return;
        if (!Array.isArray(slots)) throw new Error("Time availability could not be loaded.");
        var currentDate = todayVn();
        var currentTime = nowVnClock();
        var selectable = function (slot) {
          return slot.status === "AVAILABLE" && (targetDate > currentDate || (targetDate === currentDate && String(slot.start_time) > currentTime));
        };
        var availableIds = new Set(slots.filter(function (slot) { return selectable(slot) || originalHeldIds.has(String(slot.id)); }).map(function (slot) { return String(slot.id); }));
        Array.from(selectedSlots.keys()).forEach(function (id) { if (!availableIds.has(id)) selectedSlots.delete(id); });
        if (!slots.length) {
          availabilityLoading = false;
          setMessage(slotMessage, "No time slots are listed for this date.", "empty");
          renderSelection();
          return;
        }
        slotResults.innerHTML = slots.map(function (slot) {
          var checked = selectedSlots.has(String(slot.id));
          var available = selectable(slot) || originalHeldIds.has(String(slot.id));
          return '<div class="col-sm-6 col-lg-4">' + (available ? '<button type="button" class="cb-card cb-slot-card h-100 p-3 w-100 text-start ' + (checked ? 'is-selected' : 'is-available') + '" value="' + escape(slot.id) + '" data-slot-select aria-pressed="' + (checked ? 'true' : 'false') + '" aria-label="' + escape(checked ? 'Deselect' : 'Select') + ' time ' + escape(String(slot.start_time).slice(0, 5)) + ' to ' + escape(String(slot.end_time).slice(0, 5)) + '"><span class="d-flex justify-content-between gap-2"><strong>' + escape(String(slot.start_time).slice(0, 5)) + ' – ' + escape(String(slot.end_time).slice(0, 5)) + '</strong><span class="badge ' + (checked ? 'text-bg-primary' : 'text-bg-success') + '">' + escape(checked ? 'SELECTED' : 'AVAILABLE') + '</span></span><span class="small d-block mt-3" data-slot-state>' + (checked ? 'Selected' : 'Select this time') + '</span></button>' : '<button type="button" class="cb-card cb-slot-card is-unavailable h-100 p-3 w-100 text-start" disabled aria-label="Unavailable time ' + escape(String(slot.start_time).slice(0, 5)) + ' to ' + escape(String(slot.end_time).slice(0, 5)) + '"><strong>' + escape(String(slot.start_time).slice(0, 5)) + ' – ' + escape(String(slot.end_time).slice(0, 5)) + '</strong></button>') + '</div>';
        }).join("");
        availabilityLoading = false;
        renderSelection();
        setMessage(slotMessage, editBookingId ? "Current held times are marked SELECTED. You can deselect them or choose other times; the original HOLD deadline will not be extended." : "");
      }).catch(function (error) {
        if (requestNumber !== slotRequestNumber) return;
        availabilityLoading = false;
        renderSelection();
        setMessage(slotMessage, error.status === 404 ? "This court or date was not found." : "Could not load availability. " + error.message, "error");
        slotResults.innerHTML = '<button class="btn btn-outline-secondary" type="button" data-slot-retry>Retry</button>';
      });
    }



    list.addEventListener("click", async function (event) {
      var button = event.target.closest("[data-view-slots]");
      if (!button) return;

      // A direct URL or browser back navigation must not bypass the one-draft rule.
      if (!editBookingId && await redirectToExistingDraft(slotMessage)) return;

      try {
        selectedCourt = JSON.parse(button.dataset.court);
      } catch (error) {
        setMessage(slotMessage, "Court information is invalid. Please reload the page.", "error");
        return;
      }

      selectedSlots.clear();
      originalHeldIds.clear();
      editBooking = null;
      if (editBookingId) {
        try {
          if (!window.TV3 || typeof window.TV3.request !== "function") throw new Error("Booking API is unavailable.");
          editBooking = await window.TV3.request("booking", "/api/v1/bookings/" + encodeURIComponent(editBookingId));
          if (Number(editBooking.court_id) !== Number(selectedCourt.id) ||
              editBooking.status !== "PENDING_PAYMENT" || editBooking.hold_session_status !== "ACTIVE") {
            throw new Error("This booking can no longer be edited. Return to My Bookings and refresh its status.");
          }
          var heldRows = (editBooking.slots || []).filter(function (slot) { return slot.status === "HELD"; });
          if (!heldRows.length || heldRows.length > 5) throw new Error("The active slot selection could not be restored.");
          heldRows.forEach(function (slot) {
            originalHeldIds.add(String(slot.slot_id));
            selectedSlots.set(String(slot.slot_id), {
              id: Number(slot.slot_id),
              start_time: String(slot.start_time).slice(11, 16) || String(slot.start_time).slice(0, 5),
              end_time: String(slot.end_time).slice(11, 16) || String(slot.end_time).slice(0, 5)
            });
          });
          dateInput.value = heldRows[0].slot_date;
          dateInput.disabled = true;
        } catch (error) {
          setMessage(slotMessage, error.message || "Could not restore the current booking selection.", "error");
          slotPicker.hidden = false;
          renderSelection();
          return;
        }
      } else {
        dateInput.disabled = false;
      }
      renderSelection();

      document.querySelector("[data-selected-court-name]").textContent =
        selectedCourt.name;

      slotPicker.hidden = false;
      loadSlots();

      loadCourtReviews(selectedCourt.id);

      slotPicker.scrollIntoView({
        behavior: "smooth",
        block: "start"
      });
    });


    dateInput.value = todayVn();
    dateInput.min = todayVn();
    if (params.get("date") && /^\d{4}-\d{2}-\d{2}$/.test(params.get("date")) && params.get("date") >= todayVn()) dateInput.value = params.get("date");
    dateInput.addEventListener("change", function () { if (editBookingId) return; selectedSlots.clear(); renderSelection(); loadSlots(); });
    slotResults.addEventListener("click", function (event) {
      var input = event.target.closest("[data-slot-select]");
      if (!input || !selectedCourt) return;
      if (!/^\d+$/.test(input.value) || Number(input.value) < 1) {
        setMessage(slotMessage, "An invalid time was returned. Refresh availability and try again.", "error");
        return;
      }
      if (!selectedSlots.has(String(input.value))) {
        if (selectedSlots.size >= 5) {
          setMessage(slotMessage, "You can select up to five time slots for one court per day.", "warning");
          return;
        }
        var card = input;
        var timeText = card.querySelector("strong") ? card.querySelector("strong").textContent.split(" – ") : [];
        var currentDate = todayVn();
        var currentTime = nowVnClock();
        if (dateInput.value < currentDate || (dateInput.value === currentDate && String(timeText[0] || "") + ":00" <= currentTime)) {
          input.disabled = true;
          input.classList.remove("is-selected", "is-available");
          input.classList.add("is-unavailable");
          input.setAttribute("aria-pressed", "false");
          var stateLabel = input.querySelector("[data-slot-state]");
          var stateBadge = input.querySelector(".badge");
          if (stateLabel) stateLabel.remove();
          if (stateBadge) stateBadge.remove();
          setMessage(slotMessage, "That time has already started. Choose a later available time.", "warning");
          return;
        }
        selectedSlots.set(String(input.value), { id: Number(input.value), start_time: timeText[0], end_time: timeText[1] });
      } else selectedSlots.delete(String(input.value));
      renderSelection();
    });
    slotResults.addEventListener("click", function (event) {
      if (event.target.closest("[data-slot-retry]")) { loadSlots(); return; }
    });
    continueButton.addEventListener("click", async function () {
      if (!selectedCourt || selectedSlots.size === 0 || selectionInFlight) return;
      // Browsing availability is public; creating or changing a HOLD requires a Customer session.
      // Redirect before calling Booking/Court HOLD endpoints so anonymous users never see
      // backend HOLD-session or slot-conflict errors.
      var auth = window.AUTH;
      var hasCustomerSession = auth && typeof auth.hasAccessToken === "function" && auth.hasAccessToken();
      if (!hasCustomerSession) {
        var signIn = new URL("sign-in.html", window.location.href);
        var next = new URL(window.location.href);
        next.searchParams.delete("edit_booking_id");
        signIn.searchParams.set("next", next.pathname + next.search);
        location.assign(signIn.href);
        return;
      }
      var api = window.TV3;
      var navigation = window.TV3Navigation;
      if (!api || typeof api.request !== "function" || !navigation || typeof navigation.openBookingCheckout !== "function") {
        setMessage(slotMessage, "Booking is temporarily unavailable. Please try again later.", "error");
        return;
      }
      var slotIds = Array.from(selectedSlots.keys()).map(Number);
      if (editBookingId && editBooking) {
        var editIdentity = editBookingId + "." + slotIds.slice().sort(function (a, b) { return a - b; }).join("-");
        var editKey = null;
        try {
          editKey = sessionStorage.getItem("tv3.booking.replace-selection." + editIdentity);
          if (!editKey) {
            editKey = api.idempotencyKey();
            sessionStorage.setItem("tv3.booking.replace-selection." + editIdentity, editKey);
          }
        } catch (_) { editKey = api.idempotencyKey(); }
        selectionInFlight = true;
        renderSelection();
        setMessage(slotMessage, "Updating your existing booking selection...");
        try {
          var updated = await api.request("booking", "/api/v1/bookings/" + encodeURIComponent(editBookingId) + "/slots/selection", {
            method: "PUT",
            headers: { "Idempotency-Key": editKey },
            body: JSON.stringify({ slot_ids: slotIds })
          });
          var returnedIds = Array.isArray(updated && updated.slots)
            ? updated.slots.filter(function (slot) { return slot.status === "HELD"; }).map(function (slot) { return Number(slot.slot_id); })
            : [];
          if (!updated || Number(updated.id) !== Number(editBookingId) || updated.status !== "PENDING_PAYMENT" ||
              updated.hold_session_status !== "ACTIVE" || returnedIds.length !== slotIds.length ||
              slotIds.some(function (id) { return returnedIds.indexOf(id) < 0; })) {
            throw new Error("The updated selection could not be verified. Reopen My Bookings before retrying.");
          }
          try { sessionStorage.removeItem("tv3.booking.replace-selection." + editIdentity); } catch (_) { /* Best effort. */ }
          location.assign("booking-payment.html?booking_id=" + encodeURIComponent(editBookingId));
        } catch (error) {
          api.showMessage(slotMessage, api.apiError(error), error.status === 503 ? "warning" : "danger");
          selectionInFlight = false;
          renderSelection();
        }
        return;
      }
      var nowDate = todayVn();
      var nowClock = nowVnClock();
      var selectedPast = Array.from(selectedSlots.values()).some(function (slot) {
        return dateInput.value < nowDate || (dateInput.value === nowDate && String(slot.start_time) + ":00" <= nowClock);
      });
      if (selectedPast) {
        setMessage(slotMessage, "A selected time has already started. Refresh availability and choose future times.", "warning");
        loadSlots();
        return;
      }
      var operation = "create";
      var identity = "new." + slotIds.slice().sort(function (a, b) { return a - b; }).join("-");
      var storageKey = "tv3.booking." + operation + "." + identity;
      if (selectionOperationIdentity !== identity) {
        selectionOperationIdentity = identity;
        selectionOperationKey = null;
      }
      selectionInFlight = true;
      continueButton.disabled = true;
      continueButton.textContent = "Creating booking...";
      setMessage(slotMessage, "Creating one booking for the selected times...");
      try {
        if (!selectionOperationKey) {
          try { selectionOperationKey = sessionStorage.getItem(storageKey); } catch (_) { /* Use an in-memory key if storage is unavailable. */ }
          if (!selectionOperationKey) selectionOperationKey = api.idempotencyKey();
        }
        var result = await api.request("booking", "/api/v1/bookings", {
          method: "POST", headers: { "Idempotency-Key": selectionOperationKey }, body: JSON.stringify({ slot_ids: slotIds })
        });
        var returnedIds = Array.isArray(result && result.slots) ? result.slots.filter(function (slot) { return slot.status === "HELD"; }).map(function (slot) { return Number(slot.slot_id); }) : [];
        if (!result || !Number.isInteger(Number(result.id)) || Number(result.id) < 1 || result.status !== "PENDING_PAYMENT" || result.hold_session_status !== "ACTIVE" || slotIds.some(function (id) { return returnedIds.indexOf(id) < 0; })) {
          throw new Error("We could not confirm every selected time. Check your bookings before trying again.");
        }
        try { sessionStorage.removeItem(storageKey); } catch (_) { /* Best effort. */ }
        selectionOperationKey = null;
        selectionOperationIdentity = null;
        if (!navigation.openBookingCheckout(result.id)) throw new Error("Booking was created, but checkout could not be opened. Use My Bookings to continue.");
      } catch (error) {
        if (selectionOperationKey) {
          try { sessionStorage.setItem(storageKey, selectionOperationKey); } catch (_) { /* Keep the key in memory for retry. */ }
        }
        if (api && typeof api.showMessage === "function") api.showMessage(slotMessage, api.apiError(error), error.status === 503 ? "warning" : "danger");
        else setMessage(slotMessage, error.message || "Booking could not be created.", "error");
        selectionInFlight = false;
        renderSelection();
        continueButton.textContent = "Continue to checkout";
      }
    });

    if (!venueId || !/^\d+$/.test(venueId) || Number(venueId) < 1) {
      setMessage(message, "A valid venue was not selected. Return to court search and choose a venue.", "error");
      return;
    }
    request("/api/v1/venues/" + encodeURIComponent(venueId) + "/courts").then(function (venue) {
      if (!venue || !Array.isArray(venue.courts)) throw new Error("Venue details could not be loaded.");
      var courts = venue.courts.filter(function (court) { return court.status === "ACTIVE"; });
      document.getElementById("court-detail-title").textContent = venue.name;
      document.querySelector("[data-court-venue-address]").textContent = venue.address;
      var venueImageUrl = safeVenueImageUrl(venue.image_url);
      if (venueImage) {
        venueImage.hidden = !venueImageUrl;
        if (venueImageUrl) venueImage.src = venueImageUrl;
      }
      list.innerHTML = courts.map(function (court) {
        var mediaUrl = safeImageUrl(court.media);
        var image = mediaUrl ? '<img data-court-image class="img-fluid rounded mb-3 cb-court-photo" src="' + escape(mediaUrl) + '" alt="Court at ' + escape(venue.name) + '" loading="lazy">' : '<div class="cb-court-image-placeholder mb-3"><i class="bi bi-image" aria-hidden="true"></i><span>Court image unavailable</span></div>';
        return '<div class="col-md-6"><article class="cb-card h-100 p-3">' + image + '<div class="cb-eyebrow">' + escape(court.sport_name || "Court") + '</div><h3 class="h5 mt-2">' + escape(court.name) + '</h3><p class="text-secondary">' + money(court.price_per_hour) + ' per hour</p><button type="button" class="btn btn-success btn-sm" data-view-slots data-court="' + escape(JSON.stringify(court)) + '">View available times</button></article></div>';
      }).join("") || '<div class="col-12"><p class="alert alert-light">This venue has no active courts available for public booking.</p></div>';
      detailHost.hidden = false;
      setMessage(message, "Choose a court to view available times.");
      bindImageFallbacks(detailHost);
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
