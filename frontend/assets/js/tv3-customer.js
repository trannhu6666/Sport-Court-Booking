(function () {
  "use strict";
  const api = window.TV3;
  const params = new URLSearchParams(location.search);
  const page = document.body.dataset.page;

  function customerStatusLabel(status) {
    return ({
      PENDING_PAYMENT: "Awaiting payment",
      CONFIRMATION_PENDING: "Awaiting confirmation",
      CONFIRMED: "Confirmed",
      CHECKED_IN: "Checked in",
      COMPLETED: "Completed",
      CANCELLED: "Cancelled",
      EXPIRED: "Expired",
      RECONCILIATION_REQUIRED: "Payment reconciliation required",
      SUCCESS: "Paid",
      PENDING: "Processing",
      FAILED: "Failed"
    })[status] || String(status || "Unknown").replaceAll("_", " ");
  }

  function statusBadgeMarkup(status) {
    const value = status || "UNKNOWN";
    return `<span class="cb-status" data-status="${api.escape(value)}">${api.escape(customerStatusLabel(value))}</span>`;
  }

  function renderStatus(element, status) {
    if (!element) return;
    const value = status || "UNKNOWN";
    element.classList.add("cb-status");
    element.dataset.status = value;
    element.textContent = customerStatusLabel(value);
  }

  function slotDateTime(slot) {
    const startValue = String(slot && slot.start_time || "");
    const timestamp = api.timestamp(startValue);
    const localDate = Number.isFinite(timestamp)
      ? new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date(timestamp))
      : "Date unavailable";
    const date = slot && slot.slot_date ? slot.slot_date : localDate;
    const dateParts = date.split("-");
    const displayDate = dateParts.length === 3 ? `${dateParts[2]}/${dateParts[1]}/${dateParts[0]}` : date;
    return `${displayDate} · ${slotTimeRange(slot)}`;
  }

  function slotTimeRange(slot) {
    return `${slotClock(slot && slot.start_time)} – ${slotClock(slot && slot.end_time)}`;
  }

  function slotClock(value) {
    const raw = String(value || "");
    if (!raw.includes("T") && !raw.includes(" ")) return raw.slice(0, 5) || "--:--";
    const timestamp = api.timestamp(raw);
    if (!Number.isFinite(timestamp)) return "--:--";
    return new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(timestamp));
  }

  function dateTimeHcmc(value) {
    const timestamp = api.timestamp(value);
    return Number.isFinite(timestamp)
      ? new Intl.DateTimeFormat("en-US", { timeZone: "Asia/Ho_Chi_Minh", dateStyle: "medium", timeStyle: "short" }).format(new Date(timestamp))
      : (value || "—");
  }

  function totalSlotMinutes(slots) {
    return slots.reduce((sum, slot) => {
      const duration = (api.timestamp(slot.end_time) - api.timestamp(slot.start_time)) / 60000;
      return sum + (Number.isFinite(duration) && duration > 0 ? duration : 0);
    }, 0);
  }

  function localNow() {
    const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).formatToParts(new Date());
    const values = {};
    parts.forEach((part) => { if (part.type !== "literal") values[part.type] = part.value; });
    return `${values.year}-${values.month}-${values.day}T${values.hour}:${values.minute}:${values.second}`;
  }

  function bookingStartLocal(booking) {
    const first = Array.isArray(booking.slots) && booking.slots.length ? booking.slots[0] : booking;
    const timestamp = api.timestamp(first.start_time);
    if (!Number.isFinite(timestamp)) return "";
    const parts = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Ho_Chi_Minh", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" }).formatToParts(new Date(timestamp));
    const values = {};
    parts.forEach((part) => { if (part.type !== "literal") values[part.type] = part.value; });
    const localDate = first.slot_date || `${values.year}-${values.month}-${values.day}`;
    return `${localDate}T${values.hour}:${values.minute}:${values.second}`;
  }

  function bookingIsUpcoming(booking) {
    const start = bookingStartLocal(booking);
    return Boolean(start) && start > localNow();
  }

  const courtInfoCache = new Map();
  function courtInfo(booking) {
    const key = `${booking.venue_id}:${booking.court_id}`;
    if (!booking.venue_id || !booking.court_id) return Promise.resolve(null);
    if (!courtInfoCache.has(key)) {
      courtInfoCache.set(key, api.request("court", `/api/v1/venues/${encodeURIComponent(booking.venue_id)}/courts`)
        .then((venue) => ({ venue: venue.name, court: (venue.courts || []).find((item) => Number(item.id) === Number(booking.court_id))?.name || null }))
        .catch(() => null));
    }
    return courtInfoCache.get(key);
  }

  function cancellationEligible(booking) {
    const paidAt = api.timestamp(booking.paid_at);
    return booking.status === "CONFIRMED" && Number.isFinite(paidAt) && Boolean(bookingStartLocal(booking)) &&
      paidAt + 30 * 60 * 1000 >= Date.now() && bookingStartLocal(booking) > localNow();
  }

  function isAbandonedReleasedBooking(booking) {
    return ["CANCELLED", "EXPIRED"].includes(booking.status) && booking.hold_session_id &&
      booking.hold_session_status === "RELEASED" && !booking.paid_at;
  }

  function isDraftBooking(booking) {
    return booking.status === "PENDING_PAYMENT" && booking.hold_session_status === "ACTIVE";
  }

  function isCheckoutBooking(booking) {
    return booking.status === "PENDING_PAYMENT" && booking.hold_session_status === "CHECKOUT";
  }

  function bookingCard(booking, reviewedBookingIds) {
    const slots = Array.isArray(booking.slots) && booking.slots.length
      ? booking.slots
      : [{ start_time: booking.start_time, end_time: booking.end_time }];

    const when = slots
      .map((slot) => `<div>${api.escape(slotDateTime(slot))}</div>`)
      .join("");

    const canReview = booking.status === "COMPLETED";
    const hasReviewed = reviewedBookingIds.has(String(booking.id));
    const holdExpiry = api.timestamp(booking.hold_expires_at);
    const canContinuePayment = booking.status === "PENDING_PAYMENT" &&
      Number.isFinite(holdExpiry) && holdExpiry > Date.now() &&
      ["ACTIVE", "CHECKOUT"].includes(booking.hold_session_status);
    const canChangeSlots = canContinuePayment && isDraftBooking(booking) &&
      Array.isArray(booking.slots) && booking.slots.some((slot) => slot.status === "HELD");
    const canDiscardDraft = canContinuePayment && isDraftBooking(booking);
    const firstHeldSlot = Array.isArray(booking.slots)
      ? booking.slots.find((slot) => slot.status === "HELD")
      : null;
    const changeSlotsUrl = firstHeldSlot
      ? `court-detail.html?${new URLSearchParams({
          venue_id: String(booking.venue_id),
          court_id: String(booking.court_id),
          date: String(firstHeldSlot.slot_date),
          edit_booking_id: String(booking.id)
        }).toString()}`
      : "#";

    let reviewAction = "";

    if (canReview && hasReviewed) {
      reviewAction = `
      <span class="badge text-bg-success align-self-center">
        <i class="bi bi-check-circle me-1"></i>Reviewed
      </span>`;
    } else if (canReview) {
      reviewAction = `
      <button
        class="btn btn-sm btn-outline-primary"
        type="button"
        data-open-review="${api.escape(booking.id)}">
        <i class="bi bi-star me-1"></i>Review
      </button>`;
    }

    return `
    <article class="cb-card p-3 h-100"
      data-booking-card="${api.escape(booking.id)}">

      <div class="d-flex flex-wrap justify-content-between gap-2 align-items-start">
        <div>
          <div class="cb-eyebrow">${api.escape(booking.booking_code)}</div>
          <h2 class="h5 mt-1 mb-1" data-court-name>
            Court ${api.escape(booking.court_id)}
          </h2>
          <div class="text-secondary small" data-venue-name>
            Venue ${api.escape(booking.venue_id)}
          </div>
        </div>
        ${statusBadgeMarkup(booking.status)}
      </div>

      <hr class="cb-divider my-3">

      <div class="small text-secondary">
        <i class="bi bi-calendar3 me-2"></i>
        <span class="d-inline-grid gap-1">${when}</span>
      </div>

      <div class="d-flex flex-wrap justify-content-between align-items-center gap-2 mt-3">
        <div>
          <strong>${api.money(booking.total_amount)}</strong>
          <div class="small text-secondary" data-payment-status>
            Loading payment status…
          </div>
        </div>

        <div class="d-flex flex-wrap gap-2 align-items-center">
          ${canContinuePayment ? '<a class="btn btn-sm btn-primary" href="booking-payment.html?booking_id=' + encodeURIComponent(booking.id) + '">' + (isDraftBooking(booking) ? "Continue checkout" : "Continue payment") + '</a>' : ""}

          ${canChangeSlots ? '<a class="btn btn-sm btn-outline-primary" href="' + changeSlotsUrl + '"><i class="bi bi-clock-history me-1"></i>Change slots</a>' : ""}

          ${canDiscardDraft ? '<button class="btn btn-sm btn-outline-danger" type="button" data-discard-draft="' + api.escape(booking.id) + '">Discard draft</button>' : ""}
          <a class="btn btn-sm btn-outline-secondary"
            href="booking-detail.html?id=${encodeURIComponent(booking.id)}">
            Details
          </a>

          ${cancellationEligible(booking) ? `
            <button class="btn btn-sm btn-outline-danger"
              type="button"
              data-cancel-booking="${api.escape(booking.id)}">
              Cancel
            </button>
          ` : ""}

          ${reviewAction}
        </div>
      </div>

      ${canReview && !hasReviewed ? `
        <form class="border-top mt-3 pt-3"
          data-review-form="${api.escape(booking.id)}"
          hidden>

          <h3 class="h6 mb-3">Rate your experience</h3>

          <div class="mb-3">
            <label class="form-label"
              for="review-rating-${api.escape(booking.id)}">
              Rating
            </label>

            <select
              class="form-select"
              id="review-rating-${api.escape(booking.id)}"
              name="rating"
              required>
              <option value="">Choose rating</option>
              <option value="5">★★★★★ - Excellent</option>
              <option value="4">★★★★ - Good</option>
              <option value="3">★★★ - Average</option>
              <option value="2">★★ - Poor</option>
              <option value="1">★ - Very poor</option>
            </select>
          </div>

          <div class="mb-3">
            <label class="form-label"
              for="review-comment-${api.escape(booking.id)}">
              Comment
            </label>

            <textarea
              class="form-control"
              id="review-comment-${api.escape(booking.id)}"
              name="comment"
              rows="3"
              maxlength="500"
              minlength="1"
              placeholder="Share your experience..."
              required></textarea>

            <div class="form-text">Maximum 500 characters.</div>
          </div>

          <div class="d-flex gap-2">
            <button class="btn btn-sm btn-primary"
              type="submit">
              Submit review
            </button>

            <button class="btn btn-sm btn-outline-secondary"
              type="button"
              data-close-review>
              Cancel
            </button>
          </div>
        </form>
      ` : ""}
    </article>
  `;
  }

  async function history() {
    const list = document.querySelector("#booking-list");
    const message = document.querySelector("#page-message");
    const filter = document.querySelector("#status-filter");
    const timeFilter = document.querySelector("#time-filter");
    const search = document.querySelector("#booking-search");
    const more = document.querySelector("#load-more-bookings");
    const retry = document.querySelector("#retry-booking-list");
    retry?.addEventListener("click", history, { once: true });
    let records = [];
    let offset = 0;
    let reviewedBookingIds = new Set();
    try {
      list.innerHTML = `<div class="col-12"><div class="cb-empty"><span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Loading bookings…</div></div>`;
      records = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: 0, limit: 50 })}`);
      try {
        const reviewedIds = await api.request(
          "court",
          "/api/v1/reviews/me/booking-ids"
        );

        reviewedBookingIds = new Set(reviewedIds.map(String));
      } catch (error) {
        console.error("Failed to load reviewed booking IDs:", error);

        reviewedBookingIds = new Set(
          records
            .filter((booking) => booking.status === "COMPLETED")
            .map((booking) => String(booking.id))
        );

        api.showMessage(
          message,
          "Booking history loaded, but review information is temporarily unavailable.",
          "warning"
        );
      }
      if (more) more.hidden = records.length < 50;
      function hydrateCards() {
        list.querySelectorAll("[data-booking-card]").forEach((card) => {
          const booking = records.find((item) => String(item.id) === card.dataset.bookingCard);
          if (!booking) return;
          courtInfo(booking).then((info) => {
            if (!info || !card.isConnected) return;
            if (info.court) api.text(card.querySelector("[data-court-name]"), info.court);
            if (info.venue) api.text(card.querySelector("[data-venue-name]"), info.venue);
          });
          api.request("payment", `/api/v1/payments/by-booking/${encodeURIComponent(booking.id)}`).then((payment) => {
            if (card.isConnected) api.text(card.querySelector("[data-payment-status]"), customerStatusLabel(payment.status));
          }).catch((error) => {
            if (card.isConnected) api.text(card.querySelector("[data-payment-status]"), error.status === 404 ? "No payment yet" : "Payment status unavailable");
          });
        });
      }
      function render() {
        const term = (search.value || "").trim().toLowerCase();
        const selected = filter.value;
        const period = timeFilter ? timeFilter.value : "";
        const customerBookings = records.filter((booking) => !isAbandonedReleasedBooking(booking));
        const visible = customerBookings.filter((booking) => (!selected || booking.status === selected) && (!period || (period === "upcoming" ? bookingIsUpcoming(booking) : !bookingIsUpcoming(booking))) && (!term || `${booking.booking_code} ${booking.court_name || ""} ${booking.court_id}`.toLowerCase().includes(term)));
        if (visible.length) {
          const drafts = visible.filter(isDraftBooking);
          const awaitingPayment = visible.filter(isCheckoutBooking);
          const otherBookings = visible.filter((booking) => !isDraftBooking(booking) && !isCheckoutBooking(booking));
          const groupMarkup = (title, description, bookings) => bookings.length
            ? `<div class="col-12"><div class="pt-2"><h2 class="h5 mb-1">${title}</h2><p class="small text-secondary mb-0">${description}</p></div></div>${bookings.map((booking) => bookingCard(booking, reviewedBookingIds)).join("")}`
            : "";
          list.innerHTML = [
            groupMarkup("Drafts", "Your selected times are held for up to 10 minutes. You can continue, change slots, or discard a draft.", drafts),
            groupMarkup("Awaiting payment", "Checkout has started. The selected times are locked while payment is pending.", awaitingPayment),
            groupMarkup("Other bookings", "Confirmed and previous bookings.", otherBookings)
          ].join("");
          hydrateCards();
        } else if (!customerBookings.length) {
          list.innerHTML = `<div class="col-12"><div class="cb-card cb-empty"><div class="cb-empty-icon"><i class="bi bi-calendar2-plus"></i></div><strong>No bookings yet</strong><div class="small mt-1">When you book a court, it will appear here.</div><a class="btn btn-sm btn-outline-secondary mt-3" href="find-courts.html">Explore courts</a></div></div>`;
        } else {
          list.innerHTML = `<div class="col-12"><div class="cb-card cb-empty"><div class="cb-empty-icon"><i class="bi bi-calendar2-x"></i></div><strong>No bookings found</strong><div class="small mt-1">Try changing your filters.</div></div></div>`;
        }
      }
      filter.addEventListener("change", render);
      timeFilter?.addEventListener("change", render);
      search.addEventListener("input", render);
      more?.addEventListener("click", async () => {
        api.withBusy(more, true, "Loading…");
        try {
          const nextOffset = offset + 50;
          const next = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: nextOffset, limit: 50 })}`);
          offset = nextOffset;
          records = records.concat(next);
          more.hidden = next.length < 50;
          render();
        } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
        finally { api.withBusy(more, false); }
      });
      list.addEventListener("click", async (event) => {
        const openReviewButton = event.target.closest("[data-open-review]");

        if (openReviewButton) {
          const bookingId = openReviewButton.dataset.openReview;
          const card = openReviewButton.closest("[data-booking-card]");
          const form = card?.querySelector("[data-review-form]");

          if (form) {
            form.hidden = false;
            openReviewButton.hidden = true;
            form.querySelector('[name="rating"]')?.focus();
          }

          return;
        }

        const closeReviewButton = event.target.closest("[data-close-review]");

        if (closeReviewButton) {
          const form = closeReviewButton.closest("[data-review-form]");
          const card = closeReviewButton.closest("[data-booking-card]");

          if (form) form.hidden = true;

          if (card) {
            const openButton = card.querySelector("[data-open-review]");
            if (openButton) openButton.hidden = false;
          }

          return;
        }
        const discardButton = event.target.closest("[data-discard-draft]");
        if (discardButton) {
          if (discardButton.disabled) return;
          const bookingId = discardButton.dataset.discardDraft;
          if (!window.confirm("Discard this draft? All held time slots will be released immediately.")) return;
          const storageKey = `tv3.booking.discard.${bookingId}`;
          let discardKey = null;
          try {
            discardKey = sessionStorage.getItem(storageKey);
            if (!discardKey) {
              discardKey = api.idempotencyKey();
              sessionStorage.setItem(storageKey, discardKey);
            }
          } catch (_) { discardKey = api.idempotencyKey(); }
          api.withBusy(discardButton, true, "Releasing slots…");
          try {
            const released = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}/release`, {
              method: "POST",
              headers: { "Idempotency-Key": discardKey }
            });
            if (!released || released.hold_session_status !== "RELEASED" ||
                !["CANCELLED", "EXPIRED"].includes(released.status)) {
              throw new Error("The booking service did not confirm that all held slots were released.");
            }
            try { sessionStorage.removeItem(storageKey); } catch (_) { /* Best effort. */ }
            api.showMessage(message, "Draft discarded. All held time slots have been released.", "success");
            offset = 0;
            records = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: 0, limit: 50 })}`);
            more.hidden = records.length < 50;
            render();
          } catch (error) {
            api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
          } finally { api.withBusy(discardButton, false); }
          return;
        }

        const button = event.target.closest("[data-cancel-booking]");
        if (!button || button.disabled) return;
        if (!window.confirm("Cancel this booking? Eligibility is checked by the service. No refund is issued.")) return;
        api.withBusy(button, true, "Cancelling…");
        try {
          await api.request("booking", `/api/v1/bookings/${encodeURIComponent(button.dataset.cancelBooking)}/cancel`, { method: "POST" });
          api.showMessage(message, "Booking cancelled. No refund was issued.", "success");
          offset = 0;
          records = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: 0, limit: 50 })}`);
          more.hidden = records.length < 50;
          render();
        } catch (error) { api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger"); }
        finally { api.withBusy(button, false); }
      });
      list.addEventListener("submit", async (event) => {
        const form = event.target.closest("[data-review-form]");

        if (!form) return;

        event.preventDefault();

        const bookingId = form.dataset.reviewForm;
        const booking = records.find(
          (item) => String(item.id) === String(bookingId)
        );

        if (!booking || booking.status !== "COMPLETED") {
          api.showMessage(
            message,
            "Only completed bookings can be reviewed.",
            "warning"
          );
          return;
        }

        if (reviewedBookingIds.has(String(bookingId))) {
          api.showMessage(
            message,
            "This booking has already been reviewed.",
            "warning"
          );
          render();
          return;
        }

        const rating = Number(form.elements.rating.value);
        const comment = form.elements.comment.value.trim();
        const submitButton = form.querySelector('[type="submit"]');

        if (!Number.isInteger(rating) || rating < 1 || rating > 5) {
          api.showMessage(message, "Please choose a rating from 1 to 5.", "warning");
          return;
        }

        if (!comment) {
          api.showMessage(message, "Please enter your review comment.", "warning");
          return;
        }

        api.withBusy(submitButton, true, "Submitting…");

        try {
          await api.request(
            "court",
            `/api/v1/courts/${encodeURIComponent(booking.court_id)}/reviews`,
            {
              method: "POST",
              body: JSON.stringify({
                booking_id: Number(booking.id),
                rating,
                comment
              })
            }
          );

          reviewedBookingIds.add(String(bookingId));

          render();

          api.showMessage(
            message,
            "Your review has been submitted successfully.",
            "success"
          );

        } catch (error) {
          if (error.status === 409) {
            reviewedBookingIds.add(String(bookingId));
            render();

            api.showMessage(
              message,
              "This booking has already been reviewed.",
              "warning"
            );
          } else {
            api.showMessage(
              message,
              api.apiError(error),
              error.status === 503 ? "warning" : "danger"
            );
          }
        } finally {
          api.withBusy(submitButton, false);
        }
      });
      render();
    } catch (error) {
      list.innerHTML = "";
      api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
      if (retry) retry.hidden = false;
    }
  }

  function setBookingDetails(booking) {
    api.text(document.querySelector("#booking-code"), booking.booking_code);
    api.text(document.querySelector("#booking-created-at"), booking.created_at ? dateTimeHcmc(booking.created_at) : "Not recorded by Booking Service");
    const completionRow = document.querySelector("#completion-time-row");
    const completedAt = document.querySelector("#booking-completed-at");
    if (completionRow && completedAt) {
      completionRow.hidden = !booking.completed_at;
      api.text(completedAt, booking.completed_at ? dateTimeHcmc(booking.completed_at) : "");
    }
    api.text(document.querySelector("#booking-court"), booking.court_name || `Court ${booking.court_id}`);
    const venue = document.querySelector("#booking-venue");
    api.text(venue, booking.venue_name || `Venue ${booking.venue_id}`);
    if (venue) venue.hidden = false;
    courtInfo(booking).then((info) => {
      if (!info) return;
      if (info.court) api.text(document.querySelector("#booking-court"), info.court);
      if (info.venue) api.text(venue, info.venue);
    });
    const slots = Array.isArray(booking.slots) && booking.slots.length ? booking.slots : [{ slot_id: booking.slot_id, start_time: booking.start_time, end_time: booking.end_time, total_amount: booking.total_amount, status: booking.status }];
    const slotList = document.querySelector("#booking-slot-list");
    if (slotList) slotList.innerHTML = slots.map((slot) => `<article class="cb-detail-slot"><div><strong>${api.escape(slot.slot_date || slotDateTime(slot).split(" · ")[0])}</strong><div class="small text-secondary">${api.escape(slotTimeRange(slot))}</div></div><div class="text-end"><strong>${api.money(slot.total_amount)}</strong></div></article>`).join("");
    const slotMinutes = totalSlotMinutes(slots);
    const slotDuration = slotMinutes ? `${Math.floor(slotMinutes / 60)}h${slotMinutes % 60 ? ` ${slotMinutes % 60}m` : ""}` : "Duration unavailable";
    api.text(document.querySelector("#booking-time"), `${slots.length} time${slots.length === 1 ? "" : "s"} · ${slotDuration}`);
    api.text(document.querySelector("#booking-amount"), api.money(booking.total_amount));
    api.text(document.querySelector("#detail-hold-expiry"), dateTimeHcmc(booking.hold_expires_at));
    const paymentDeadline = document.querySelector("#payment-deadline-row");
    if (paymentDeadline) paymentDeadline.hidden = booking.status !== "PENDING_PAYMENT" || !booking.hold_expires_at;
    renderStatus(document.querySelector("#booking-status"), booking.status);
    const payLink = document.querySelector("#pay-link");
    if (payLink) payLink.href = `booking-payment.html?booking_id=${encodeURIComponent(booking.id)}`;
    if (payLink) payLink.hidden = booking.status !== "PENDING_PAYMENT";
    const changeSlotsLink = document.querySelector("#change-slots-link");
    const heldSlot = Array.isArray(booking.slots)
      ? booking.slots.find((slot) => slot.status === "HELD")
      : null;
    const canChangeSlots = booking.status === "PENDING_PAYMENT" &&
      booking.hold_session_status === "ACTIVE" &&
      Number.isFinite(api.timestamp(booking.hold_expires_at)) &&
      api.timestamp(booking.hold_expires_at) > Date.now() && heldSlot;
    if (changeSlotsLink) {
      changeSlotsLink.hidden = !canChangeSlots;
      if (canChangeSlots) {
        const target = new URL("court-detail.html", location.href);
        target.searchParams.set("venue_id", String(booking.venue_id));
        target.searchParams.set("court_id", String(booking.court_id));
        target.searchParams.set("date", String(heldSlot.slot_date));
        target.searchParams.set("edit_booking_id", String(booking.id));
        changeSlotsLink.href = target.pathname + target.search;
      }
    }
    const qrLink = document.querySelector("#qr-link");
    if (qrLink) qrLink.href = `booking-qr.html?id=${encodeURIComponent(booking.id)}`;
    if (qrLink) qrLink.hidden = booking.status !== "CONFIRMED";
    const cancel = document.querySelector("#cancel-booking");
    if (cancel) cancel.hidden = !cancellationEligible(booking);
    const successLink = document.querySelector("#checkin-success-link");
    if (booking.status === "CHECKED_IN" && !successLink && cancel) {
      const link = document.createElement("a");
      link.id = "checkin-success-link";
      link.className = "btn btn-outline-success";
      link.href = `checkin-success.html?id=${encodeURIComponent(booking.id)}`;
      link.textContent = "View check-in confirmation";
      cancel.before(link);
    }
    api.request("payment", `/api/v1/payments/by-booking/${encodeURIComponent(booking.id)}`).then((payment) => {
      const paymentLabel = { SUCCESS: "Paid", PENDING: "Processing", FAILED: "Failed" }[payment.status] || "Payment status unavailable";
      api.text(document.querySelector("#payment-status"), `${paymentLabel} · ${payment.method} · ${api.money(payment.amount)}`);
    }).catch((error) => {
      api.text(document.querySelector("#payment-status"), error.status === 404 ? "No payment created" : "Payment status unavailable");
      if (error.status === 401 || error.status === 403) api.showMessage(document.querySelector("#page-message"), api.apiError(error), "danger");
    });
    const checkedInNote = document.querySelector("#checked-in-note");
    if (checkedInNote) checkedInNote.hidden = booking.status !== "CHECKED_IN";
  }

  async function detail() {
    const message = document.querySelector("#page-message");
    const panel = document.querySelector("#booking-detail-panel");
    const loading = document.querySelector("#booking-detail-loading");
    const retry = document.querySelector("#retry-booking-detail");
    const id = params.get("id");
    if (!id) {
      if (loading) loading.hidden = true;
      api.showMessage(message, "Booking ID is missing from the link.", "warning");
      if (retry) retry.hidden = true;
      return;
    }
    if (loading) loading.hidden = false;
    if (retry) retry.hidden = true;
    api.hideMessage(message);
    try {
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}`);
      setBookingDetails(booking);
      if (panel) panel.hidden = false;
    } catch (error) {
      if (panel) panel.hidden = true;
      api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
      if (retry) retry.hidden = false;
    } finally { if (loading) loading.hidden = true; }
  }

  async function cancel() {
    const button = document.querySelector("#cancel-booking");
    const message = document.querySelector("#page-message");
    if (!window.confirm("Cancel this booking? Eligibility will be checked and payments are not refunded.")) return;
    api.withBusy(button, true);
    try {
      await api.request("booking", `/api/v1/bookings/${encodeURIComponent(params.get("id"))}/cancel`, { method: "POST" });
      api.showMessage(message, "Booking cancelled. Payments are not refunded.", "success");
      await detail();
    } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
    finally { api.withBusy(button, false); }
  }

  async function paymentPage() {
    const message = document.querySelector("#page-message");
    const payButton = document.querySelector("#start-payment");
    let retryVnpay = document.querySelector("#retry-vnpay");
    if (!retryVnpay) {
      retryVnpay = document.createElement("button");
      retryVnpay.id = "retry-vnpay";
      retryVnpay.className = "btn btn-outline-primary w-100 mt-2";
      retryVnpay.textContent = "Create a new VNPay link";
      retryVnpay.hidden = true;
      document.querySelector("#payment-panel").append(retryVnpay);
    }
    let bookingId = params.get("booking_id");
    let paymentId = params.get("payment_id");
    const returnedFromVnpay = params.get("vnpay_return") === "1" || params.has("vnp_ResponseCode") || params.has("vnp_TransactionStatus");
    let payment = null;
    let bookingStatus = null;
    let currentBooking = null;
    let initiationKey = null;
    let mockAttemptKey = null;
    let vnpayAttemptKey = null;
    let claimKey = null;
    let createBookingKey = null;
    let timer;
    let successQrIssued = false;
    const bookingPanel = document.querySelector("#booking-summary");
    const selectedSlotReview = document.querySelector("#selected-slot-review");
    const checkoutSlotList = document.querySelector("#checkout-slot-list");
    const checkoutBackButton = document.querySelector("#checkout-back");
    const checkoutDiscardButton = document.querySelector("#checkout-discard");
    const handoffSlots = window.TV3Navigation?.getSelectedSlotIds?.() || (window.TV3Navigation?.getSelectedSlotId?.() ? [Number(window.TV3Navigation.getSelectedSlotId())] : []);
    const legacySlotParam = params.get("slot_id");
    const selectedSlotIds = handoffSlots.length ? handoffSlots : (legacySlotParam && /^\d+$/.test(legacySlotParam) ? [Number(legacySlotParam)] : []);
    const slotForm = document.querySelector("#slot-form");
    const submitSelectionButton = slotForm.querySelector("button[type=submit]");
    const paymentOptionsPanel = document.querySelector("#payment-options-panel");
    const courtSelectionNotice = document.querySelector("#court-selection-notice");
    const method = document.querySelector("#payment-method");
    const countdown = document.querySelector("#hold-countdown");
    const checkoutLoading = document.querySelector("#checkout-loading");
    const checkoutLoadingText = document.querySelector("#checkout-loading-text");
    const retryCheckout = document.querySelector("#retry-checkout");
    let paymentStartInFlight = false;
    let vnpayRetryInFlight = false;
    let bookingDisplayReady = false;
    let checkoutHeartbeatTimer = null;
    let checkoutTabId = api.idempotencyKey();
    let checkoutPresencePath = null;
    payButton.disabled = true;

    function startCheckoutHeartbeat(id) {
      if (!id || !currentBooking || currentBooking.status !== "PENDING_PAYMENT" ||
          !["ACTIVE", "CHECKOUT"].includes(currentBooking.hold_session_status)) return;
      checkoutPresencePath = `/api/v1/bookings/${encodeURIComponent(id)}/checkout-tabs/${encodeURIComponent(checkoutTabId)}`;
      const heartbeat = () => api.request("booking", checkoutPresencePath + "/heartbeat", { method: "POST" }).catch(() => {});
      heartbeat();
      if (checkoutHeartbeatTimer) clearInterval(checkoutHeartbeatTimer);
      checkoutHeartbeatTimer = setInterval(heartbeat, 15000);
    }

    function leaveCheckoutTab() {
      if (checkoutHeartbeatTimer) clearInterval(checkoutHeartbeatTimer);
      checkoutHeartbeatTimer = null;
      if (checkoutPresencePath) {
        api.request("booking", checkoutPresencePath + "/leave", { method: "POST", keepalive: true }).catch(() => {});
      }
    }

    window.addEventListener("pagehide", () => leaveCheckoutTab());
    window.addEventListener("pageshow", (event) => {
      if (!currentBooking) return;
      if (event && event.persisted) {
        loadBooking().catch((error) => api.showMessage(message, api.apiError(error), "warning"));
      } else {
        startCheckoutHeartbeat(bookingId);
      }
    });

    async function loadCheckoutCourtInfo(booking) {
      const venueId = Number(booking.venue_id);
      const courtId = Number(booking.court_id);
      if (!Number.isInteger(venueId) || venueId < 1 || !Number.isInteger(courtId) || courtId < 1) {
        throw new Error("Booking is missing its venue or court reference. Payment is unavailable until the booking can be verified.");
      }
      const venue = await api.request("court", `/api/v1/venues/${encodeURIComponent(venueId)}/courts`);
      const court = Array.isArray(venue && venue.courts)
        ? venue.courts.find((item) => Number(item.id) === courtId && Number(item.venue_id) === venueId)
        : null;
      if (Number(venue && venue.id) !== venueId || !venue.name || !court || !court.name) {
        throw new Error("Court details could not be verified. Payment is unavailable; please retry loading.");
      }
      return { venue: venue.name, court: court.name };
    }

    function checkoutReturnTarget() {
      const candidates = [document.referrer, window.TV3Navigation?.getCheckoutReturnUrl?.()];
      for (const candidate of candidates) {
        if (!candidate) continue;
        try {
          const target = new URL(candidate, location.href);
          if (target.origin !== location.origin || !/\/(court-detail|my-bookings|booking-detail|find-courts)\.html$/.test(target.pathname)) continue;
          return target.pathname + target.search + target.hash;
        } catch (_) { /* Ignore invalid stored navigation context. */ }
      }
      return location.pathname.includes("/customer/") ? "../customer/find-courts.html" : "customer/find-courts.html";
    }

    const checkoutReturnUrl = checkoutReturnTarget();

    checkoutBackButton?.addEventListener("click", () => {
      const booking = currentBooking;
      const firstHeldSlot = Array.isArray(booking?.slots)
        ? booking.slots.find((slot) => slot.status === "HELD")
        : null;
      if (!booking || booking.status !== "PENDING_PAYMENT" ||
          booking.hold_session_status !== "ACTIVE" || paymentId ||
          !firstHeldSlot || !booking.venue_id || !booking.court_id || !firstHeldSlot.slot_date) {
        location.assign(checkoutReturnUrl);
        return;
      }
      const target = new URL("court-detail.html", location.href);
      target.searchParams.set("venue_id", String(booking.venue_id));
      target.searchParams.set("court_id", String(booking.court_id));
      target.searchParams.set("date", String(firstHeldSlot.slot_date));
      // Leaving Checkout releases the old HOLD; return to an unreserved slot picker.
      location.assign(target.href);
    });

    function operationKey(action, identity, current) {
      if (current) return current;
      const storageKey = `tv3.booking.${action}.${identity}`;
      try {
        const saved = sessionStorage.getItem(storageKey);
        if (saved) return saved;
        const created = api.idempotencyKey();
        sessionStorage.setItem(storageKey, created);
        return created;
      } catch (_) { return api.idempotencyKey(); }
    }

    function clearOperationKey(action, identity) {
      try { sessionStorage.removeItem(`tv3.booking.${action}.${identity}`); } catch (_) { /* Best effort. */ }
    }

    checkoutDiscardButton?.addEventListener("click", async () => {
      if (!currentBooking || !isDraftBooking(currentBooking) || paymentId || !bookingId) return;
      if (!window.confirm("Discard this draft? All held time slots will be released immediately.")) return;
      const discardKey = operationKey("discard", bookingId, null);
      api.withBusy(checkoutDiscardButton, true, "Releasing slots…");
      try {
        const released = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}/release`, {
          method: "POST",
          headers: { "Idempotency-Key": discardKey }
        });
        if (!released || released.hold_session_status !== "RELEASED" ||
            !["CANCELLED", "EXPIRED"].includes(released.status)) {
          throw new Error("The booking service did not confirm that all held slots were released.");
        }
        clearOperationKey("discard", bookingId);
        location.assign("my-bookings.html");
      } catch (error) {
        api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
      } finally { api.withBusy(checkoutDiscardButton, false); }
    });

    function renderBookingSlots(booking) {
      if (!checkoutSlotList) return;
      const rows = (Array.isArray(booking.slots) && booking.slots.length ? booking.slots : [{
        slot_id: booking.slot_id, slot_date: null, start_time: booking.start_time,
        end_time: booking.end_time, total_amount: booking.total_amount, status: "HELD"
      }]).filter((slot) => ["HELD", "CONFIRMED"].includes(slot.status));
      checkoutSlotList.innerHTML = rows.length ? rows.map((slot) => {
        const dateLabel = api.escape(slot.slot_date || slotDateTime(slot).split(" · ")[0]);
        const minutes = (api.timestamp(slot.end_time) - api.timestamp(slot.start_time)) / 60000;
        const duration = Number.isFinite(minutes) && minutes > 0
          ? `${Math.floor(minutes / 60)}h${minutes % 60 ? ` ${minutes % 60}m` : ""}`
          : "Duration unavailable";
        return `<article class="cb-detail-slot"><div><strong>${dateLabel}</strong><div class="small text-secondary">${api.escape(slotTimeRange(slot))} · ${api.escape(duration)}</div></div><div class="text-end"><strong>${api.money(slot.total_amount)}</strong></div></article>`;
      }).join("") : '<div class="small text-secondary">No active time slots remain in this booking.</div>';
    }

    // VNPay redirects back with signed query parameters. They are a navigation
    // hint only; only Payment Service can report the durable payment outcome.
    if (params.has("vnp_ResponseCode") || params.has("vnp_TransactionStatus")) {
      const cleanParams = new URLSearchParams(params);
      ["vnp_ResponseCode", "vnp_TransactionStatus", "vnp_TxnRef", "vnp_TransactionNo", "vnp_SecureHash", "vnp_SecureHashType", "vnp_Amount", "vnp_BankCode", "vnp_PayDate", "vnp_OrderInfo", "vnp_CardType", "vnp_TmnCode"].forEach((key) => cleanParams.delete(key));
      window.history.replaceState(null, "", `${location.pathname}${cleanParams.size ? `?${cleanParams}` : ""}`);
      api.showMessage(message, "Returned from VNPay. Checking payment status with the payment service.", "info");
    }
    if (params.get("vnpay_return") === "1") {
      params.delete("vnpay_return");
      window.history.replaceState(null, "", `${location.pathname}${params.size ? `?${params}` : ""}`);
      api.showMessage(message, "Returned from VNPay. Checking payment and booking status.", "info");
    }

    async function loadBooking() {
      if (checkoutLoadingText) checkoutLoadingText.textContent = "Loading booking information…";
      if (checkoutLoading) checkoutLoading.hidden = false;
      bookingDisplayReady = false;
      payButton.disabled = true;
      if (paymentOptionsPanel) paymentOptionsPanel.hidden = true;
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}`);
      if (!booking || Number(booking.id) !== Number(bookingId) || typeof booking.booking_code !== "string" ||
        typeof booking.status !== "string" || booking.total_amount == null || booking.total_amount === "" ||
        !Number.isFinite(Number(booking.total_amount)) || Number(booking.total_amount) < 0) {
        throw new Error("Booking details were incomplete. Payment is unavailable until they can be verified.");
      }
      const responseSlots = Array.isArray(booking.slots) ? booking.slots : [];
      if (responseSlots.some((slot) => !slot || slot.slot_id == null || !slot.start_time || !slot.end_time ||
        slot.total_amount == null || slot.total_amount === "" || !Number.isFinite(Number(slot.total_amount)) ||
        Number(slot.total_amount) < 0 || slot.price_per_hour == null || slot.price_per_hour === "" ||
        !Number.isFinite(Number(slot.price_per_hour)) || Number(slot.price_per_hour) < 0)) {
        throw new Error("One or more selected time details were incomplete. Payment is unavailable until they can be verified.");
      }
      const courtInfo = await loadCheckoutCourtInfo(booking);
      currentBooking = booking;
      bookingStatus = booking.status;
      startCheckoutHeartbeat(bookingId);
      api.text(document.querySelector("#booking-code"), booking.booking_code);
      api.text(document.querySelector("#court-name"), courtInfo.court);
      const venueName = document.querySelector("#venue-name");
      api.text(venueName, courtInfo.venue);
      if (venueName) venueName.hidden = false;
      const bookedSlots = Array.isArray(booking.slots) && booking.slots.length ? booking.slots : [{ start_time: booking.start_time, end_time: booking.end_time }];
      const slotMinutes = totalSlotMinutes(bookedSlots);
      api.text(document.querySelector("#booking-time"), `${bookedSlots.length} time${bookedSlots.length === 1 ? "" : "s"} · ${slotMinutes ? `${Math.floor(slotMinutes / 60)}h${slotMinutes % 60 ? ` ${slotMinutes % 60}m` : ""}` : "Duration unavailable"}`);
      api.text(document.querySelector("#booking-price"), api.money(booking.total_amount));
      api.text(document.querySelector("#hold-expiry"), booking.hold_expires_at ? dateTimeHcmc(booking.hold_expires_at) : "Unavailable");
      renderStatus(document.querySelector("#booking-state"), booking.status);
      renderBookingSlots(booking);
      bookingDisplayReady = true;
      if (bookingPanel) bookingPanel.hidden = false;
      const firstHeldSlot = Array.isArray(booking.slots)
        ? booking.slots.find((slot) => slot.status === "HELD")
        : null;
      const canReturnToSelectedSlots = booking.status === "PENDING_PAYMENT" &&
        booking.hold_session_status === "ACTIVE" && !paymentId &&
        Boolean(firstHeldSlot && firstHeldSlot.slot_date && booking.venue_id && booking.court_id);
      if (checkoutBackButton) checkoutBackButton.hidden = !canReturnToSelectedSlots;
      if (checkoutDiscardButton) checkoutDiscardButton.hidden = !canReturnToSelectedSlots;
      if (paymentOptionsPanel) paymentOptionsPanel.hidden = booking.status !== "PENDING_PAYMENT" && !paymentId;
      if (checkoutLoading) checkoutLoading.hidden = true;
      if (courtSelectionNotice) courtSelectionNotice.hidden = true;
      slotForm.hidden = true;
      payButton.hidden = booking.status !== "PENDING_PAYMENT" || Boolean(paymentId);
      method.disabled = booking.status !== "PENDING_PAYMENT" || Boolean(paymentId);
      const expiry = api.timestamp(booking.hold_expires_at);
      clearInterval(timer);
      if (booking.status !== "PENDING_PAYMENT") {
        if (countdown) countdown.textContent = booking.status === "CONFIRMATION_PENDING" ? "Awaiting confirmation" : "Not required";
        if (booking.status === "EXPIRED") api.showMessage(message, "Your payment time has expired. Choose available times again to start a new booking.", "warning");
        return;
      }
      if (!Number.isFinite(expiry)) {
        if (countdown) countdown.textContent = "Timer unavailable";
        return;
      }
      if (expiry <= Date.now()) {
        if (countdown) countdown.textContent = "Time expired";
        payButton.disabled = true;
        payButton.hidden = true;
        method.disabled = true;
        api.showMessage(message, "Your payment time has expired. Choose available times again to start a new booking.", "warning");
        return;
      }
      payButton.disabled = !bookingDisplayReady || !["ACTIVE", "CHECKOUT"].includes(booking.hold_session_status);
      timer = setInterval(async () => {
        const remaining = expiry - Date.now();
        if (remaining <= 0) {
          clearInterval(timer);
          if (countdown) countdown.textContent = "Time expired";
          try { await loadBooking(); } catch (error) { api.showMessage(message, api.apiError(error), "warning"); }
          return;
        }
        const minutes = Math.floor(remaining / 60000);
        const seconds = Math.floor(remaining % 60000 / 1000);
        if (countdown) countdown.textContent = `${minutes}:${String(seconds).padStart(2, "0")}`;
      }, 1000);
    }

    if (selectedSlotReview && selectedSlotIds.length) {
      selectedSlotReview.textContent = `${selectedSlotIds.length} selected time(s). Availability and final pricing are verified when the booking is created.`;
      submitSelectionButton.textContent = "Create booking";
      if (!bookingId) slotForm.hidden = false;
    }

    slotForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      const validIds = selectedSlotIds.filter((id) => Number.isInteger(Number(id)) && Number(id) > 0);
      if (!validIds.length) {
        api.showMessage(message, "Choose one or more available times before creating a booking.", "warning");
        return;
      }
      const button = slotForm.querySelector("button[type=submit]");
      api.withBusy(button, true, "Creating your booking...");
      try {
        const identity = validIds.slice().sort((a, b) => a - b).join("-");
        createBookingKey = operationKey("create", identity, createBookingKey);
        const result = await api.request("booking", "/api/v1/bookings", { method: "POST", headers: { "Idempotency-Key": createBookingKey }, body: JSON.stringify({ slot_ids: validIds }) });
        clearOperationKey("create", identity);
        createBookingKey = null;
        bookingId = String(result.id);
        window.TV3Navigation?.clearSelectedSlot();
        params.set("booking_id", bookingId);
        params.delete("slot_id");
        window.history.replaceState(null, "", `${location.pathname}?${params.toString()}`);
        await loadBooking();
        api.showMessage(message, "Your selected times are ready for checkout.", "success");
      } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
      finally { api.withBusy(button, false); }
    });

    async function loadPayment() {
      if (checkoutLoadingText) checkoutLoadingText.textContent = "Loading payment information…";
      if (checkoutLoading) checkoutLoading.hidden = false;
      payment = paymentId
        ? await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}`)
        : await api.request("payment", `/api/v1/payments/by-booking/${encodeURIComponent(bookingId)}`);
      paymentId = String(payment.id);
      if (checkoutBackButton) checkoutBackButton.hidden = true;
      if (checkoutDiscardButton) checkoutDiscardButton.hidden = true;
      if (!bookingId) {
        bookingId = String(payment.booking_id);
        await loadBooking();
      }
      method.value = payment.method;
      method.disabled = true;
      api.text(document.querySelector("#payment-code"), payment.payment_code);
      renderStatus(document.querySelector("#payment-state"), payment.status);
      document.querySelector("#payment-panel").hidden = false;
      const mockNote = document.querySelector("#mock-payment-note");
      if (mockNote) mockNote.hidden = payment.method !== "MOCK" || payment.status === "SUCCESS" || bookingStatus !== "PENDING_PAYMENT";
      if (checkoutLoading) checkoutLoading.hidden = true;
      const canConfirmMock = payment.method === "MOCK" && ["PENDING", "FAILED"].includes(payment.status) && bookingStatus === "PENDING_PAYMENT";
      payButton.hidden = !canConfirmMock;
      payButton.textContent = payment.status === "FAILED" ? "Retry MOCK payment" : "Confirm MOCK payment";
      const successPanel = document.querySelector("#payment-success");
      if (payment.status === "SUCCESS") {
        try {
          const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}`);
          if (successPanel) successPanel.hidden = false;
          const detailLink = document.querySelector("#success-detail-link");
          if (detailLink) detailLink.href = `booking-detail.html?id=${encodeURIComponent(booking.id)}`;
          const successMessage = document.querySelector("#payment-success-message");
          const successNotice = successMessage?.closest(".cb-compact-notice");
          if (successNotice) {
            successNotice.classList.remove("cb-compact-success", "cb-compact-info", "cb-compact-warning");
            successNotice.classList.add(["CONFIRMED", "CHECKED_IN"].includes(booking.status) ? "cb-compact-success" :
              booking.status === "CONFIRMATION_PENDING" ? "cb-compact-info" : "cb-compact-warning");
          }
          const successQr = document.querySelector("#success-qr");
          if (booking.status !== "CONFIRMED" && successQr) {
            successQr.hidden = true;
            successQr.replaceChildren();
            successQrIssued = false;
          }
          if (booking.status === "CONFIRMED") {
            api.text(successMessage, "Payment successful. Your booking is confirmed.");
            await issueSuccessQr(booking);
          }
          else if (booking.status === "CHECKED_IN") {
            api.text(successMessage, "Payment received. This booking has already been checked in.");
            api.text(document.querySelector("#success-qr-message"), "This entry code has already been used.");
          }
          else if (booking.status === "CONFIRMATION_PENDING") {
            api.text(successMessage, "Payment received. We're confirming your booking.");
            api.text(document.querySelector("#success-qr-message"), "Your entry code will be available after confirmation.");
            if (retryCheckout) {
              retryCheckout.textContent = "Refresh booking status";
              retryCheckout.hidden = false;
            }
          }
          else if (booking.status === "RECONCILIATION_REQUIRED") {
            api.text(successMessage, "Payment was received after the reservation expired or was released. Your court is not confirmed. Please contact the administrator for payment reconciliation and a refund if the court cannot be provided.");
            api.text(document.querySelector("#success-qr-message"), "No entry code is available until the administrator resolves this payment.");
          }
          else {
            api.text(successMessage, `Booking status: ${customerStatusLabel(booking.status)}.`);
            api.text(document.querySelector("#success-qr-message"), "No entry code is available for this booking status.");
          }
          await loadBooking();
        } catch (error) {
          if (error.status === 401 || error.status === 403) api.showMessage(message, api.apiError(error), "danger");
          else api.showMessage(message, "Payment succeeded, but booking status is not yet available.", "warning");
        }
      } else if (payment.status === "FAILED") {
        api.showMessage(message, "Payment failed. Your booking status has not changed.", "danger");
      } else if (payment.status === "PENDING") {
        api.showMessage(message, "Payment is processing. Your booking will update when the result is confirmed.", "info");
      }
      if (payment.status === "FAILED") vnpayAttemptKey = null;
      if (retryVnpay) {
        retryVnpay.hidden = payment.method !== "VNPAY" || payment.status !== "FAILED" || bookingStatus !== "PENDING_PAYMENT";
        retryVnpay.textContent = "Retry VNPay Sandbox payment";
      }
    }

    async function issueSuccessQr(booking) {
      const loading = document.querySelector("#success-qr-loading");
      const target = document.querySelector("#success-qr");
      const status = document.querySelector("#success-qr-message");
      if (successQrIssued || !booking || booking.status !== "CONFIRMED") return;
      successQrIssued = true;
      if (!window.QRCode) {
        api.text(status, "Your booking is confirmed, but the QR display library is unavailable. Open Booking details to try again.");
        return;
      }
      if (loading) loading.hidden = false;
      try {
        const result = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(booking.id)}/qr`, { method: "POST" });
        target.replaceChildren();
        new QRCode(target, { text: result.qr_payload, width: 210, height: 210, correctLevel: QRCode.CorrectLevel.M });
        target.hidden = false;
        api.text(status, "Your entry code is ready.");
      } catch (error) {
        successQrIssued = false;
        api.text(status, `Your booking is confirmed, but the entry QR could not be loaded. ${api.apiError(error)}`);
      } finally { if (loading) loading.hidden = true; }
    }

    async function loadCheckout() {
      if (checkoutLoading) checkoutLoading.hidden = false;
      if (retryCheckout) retryCheckout.hidden = true;
      api.hideMessage(message);
      if (!bookingId && paymentId) {
        if (checkoutLoadingText) checkoutLoadingText.textContent = "Loading payment information…";
        const foundPayment = await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}`);
        bookingId = String(foundPayment.booking_id);
      }
      if (bookingId) {
        await loadBooking();
        if (paymentId) {
          await loadPayment();
        } else {
          if (checkoutLoadingText) checkoutLoadingText.textContent = "Loading payment information…";
          for (let attempt = 0; attempt < (returnedFromVnpay ? 5 : 1); attempt += 1) {
            try {
              await loadPayment();
              if (!returnedFromVnpay || payment.status !== "PENDING" || attempt === 4) break;
            } catch (error) {
              if (error.status === 404 && !returnedFromVnpay) {
                if (checkoutLoading) checkoutLoading.hidden = true;
                break;
              }
              if (error.status !== 404 || attempt === (returnedFromVnpay ? 4 : 0)) {
                if (checkoutLoading) checkoutLoading.hidden = true;
                if (error.status !== 404 || returnedFromVnpay) {
                  api.showMessage(message, error.status === 404 ? "Payment status is not available yet. Please try again shortly." : api.apiError(error), error.status === 503 ? "warning" : "danger");
                  if (retryCheckout) retryCheckout.hidden = false;
                }
                break;
              }
              await new Promise((resolve) => setTimeout(resolve, 1500));
              continue;
            }
            await new Promise((resolve) => setTimeout(resolve, 1500));
          }
        }
      } else if (checkoutLoading) {
        checkoutLoading.hidden = true;
        slotForm.hidden = selectedSlotIds.length === 0;
        courtSelectionNotice.hidden = selectedSlotIds.length > 0;
        paymentOptionsPanel.hidden = true;
        payButton.hidden = true;
        method.disabled = true;
      }
    }

    try { await loadCheckout(); }
    catch (error) {
      if (bookingStatus == null) {
        if (bookingPanel) bookingPanel.hidden = true;
        if (paymentOptionsPanel) paymentOptionsPanel.hidden = true;
      }
      if (checkoutLoading) checkoutLoading.hidden = true;
      api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
      if (retryCheckout) retryCheckout.hidden = false;
    }

    method.addEventListener("change", () => {
      if (!paymentId) payButton.textContent = method.value === "MOCK" ? "Confirm MOCK payment" : "Start payment";
    });

    payButton.addEventListener("click", async () => {
      if (paymentStartInFlight || payButton.disabled || !bookingDisplayReady || !currentBooking) return;
      if (!bookingId) return api.showMessage(message, "Create a valid booking before starting payment.", "warning");
      paymentStartInFlight = true;
      api.withBusy(payButton, true, method.value === "MOCK" ? "Processing MOCK payment…" : "Starting payment…");
      try {
        if (!paymentId) {
          if (!claimKey) claimKey = operationKey("claim", bookingId, null);
          const claimed = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}/claim-checkout`, {
            method: "POST", headers: { "Idempotency-Key": claimKey }
          });
          if (claimed.status !== "PENDING_PAYMENT" || claimed.hold_session_status !== "CHECKOUT") {
            throw new Error("Checkout could not be claimed for this booking. No payment was started.");
          }
          currentBooking = claimed;
          bookingStatus = claimed.status;
          if (checkoutBackButton) checkoutBackButton.hidden = true;
          if (checkoutDiscardButton) checkoutDiscardButton.hidden = true;
          renderStatus(document.querySelector("#booking-state"), claimed.status);
          renderBookingSlots(claimed);
          initiationKey = initiationKey || api.idempotencyKey();
          const initiated = await api.request("payment", "/api/v1/payments", { method: "POST", headers: { "Idempotency-Key": initiationKey }, body: JSON.stringify({ booking_id: Number(bookingId), method: method.value }) });
          paymentId = String(initiated.payment.id);
          method.disabled = true;
          payment = initiated.payment;
        }
        if (method.value === "VNPAY") {
          vnpayAttemptKey = vnpayAttemptKey || api.idempotencyKey();
          const result = await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}/vnpay/create-url`, { method: "POST", headers: { "Idempotency-Key": vnpayAttemptKey } });
          location.assign(result.payment_url);
          return;
        }
        mockAttemptKey = operationKey("mock-payment", paymentId, mockAttemptKey);
        const outcome = await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}/simulate`, {
          method: "POST",
          headers: { "Idempotency-Key": mockAttemptKey },
          body: JSON.stringify({ result: "SUCCESS" })
        });
        payment = outcome.payment;
        clearOperationKey("mock-payment", paymentId);
        mockAttemptKey = null;
        renderStatus(document.querySelector("#payment-state"), payment.status);
        await loadPayment();
      } catch (error) {
        api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
        if (paymentId) {
          try { await loadPayment(); } catch (_) { /* Keep the original processing error visible. */ }
        }
      }
      finally { paymentStartInFlight = false; api.withBusy(payButton, false); }
    });

    retryVnpay?.addEventListener("click", async () => {
      if (vnpayRetryInFlight || retryVnpay.disabled) return;
      vnpayRetryInFlight = true;
      vnpayAttemptKey = vnpayAttemptKey || api.idempotencyKey();
      api.withBusy(retryVnpay, true, "Creating a new attempt…");
      try {
        const result = await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}/vnpay/create-url`, { method: "POST", headers: { "Idempotency-Key": vnpayAttemptKey } });
        location.assign(result.payment_url);
      } catch (error) { api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger"); }
      finally { vnpayRetryInFlight = false; api.withBusy(retryVnpay, false); }
    });

    retryCheckout?.addEventListener("click", async () => {
      if (retryCheckout.disabled) return;
      api.withBusy(retryCheckout, true, "Retrying…");
      try { await loadCheckout(); }
      catch (error) {
        if (checkoutLoading) checkoutLoading.hidden = true;
        api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
        if (retryCheckout) retryCheckout.hidden = false;
      } finally { api.withBusy(retryCheckout, false); }
    });

  }

  async function qrPage() {
    const message = document.querySelector("#page-message");
    const loading = document.querySelector("#qr-loading");
    const id = params.get("id");
    if (!id) return api.showMessage(message, "Booking ID is missing from the link.", "warning");
    try {
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}`);
      api.text(document.querySelector("#qr-booking-code"), booking.booking_code);
      api.text(document.querySelector("#qr-court"), booking.court_name || `Court ${booking.court_id}`);
      courtInfo(booking).then((info) => { if (info && info.court) api.text(document.querySelector("#qr-court"), info.court); });
      const slots = Array.isArray(booking.slots) && booking.slots.length ? booking.slots : [{ start_time: booking.start_time, end_time: booking.end_time }];
      api.text(document.querySelector("#qr-time"), slots.map(slotDateTime).join("\n"));
      renderStatus(document.querySelector("#qr-state"), booking.status);
      const placeholder = document.querySelector("#qr-placeholder");
      const checkinNote = document.querySelector("#qr-checkin-note");
      const qrStateNote = document.querySelector("#qr-state-note");
      const checkinStart = api.timestamp(booking.start_time) - 30 * 60 * 1000;
      if (checkinNote && booking.status === "CONFIRMED" && Number.isFinite(checkinStart) && Date.now() < checkinStart) checkinNote.hidden = false;
      if (booking.status !== "CONFIRMED") {
        const note = booking.status === "CHECKED_IN" ? "This entry code has already been used." :
          ["COMPLETED", "EXPIRED"].includes(booking.status) ? "This booking has ended." : "An entry code is unavailable for this booking.";
        if (checkinNote) checkinNote.hidden = true;
        if (qrStateNote) {
          qrStateNote.replaceChildren(document.createElement("i"), document.createTextNode(note));
          qrStateNote.firstElementChild.className = booking.status === "CHECKED_IN" ? "bi bi-check-circle" : "bi bi-info-circle";
          qrStateNote.firstElementChild.setAttribute("aria-hidden", "true");
          qrStateNote.hidden = false;
        }
        placeholder.closest(".tv3-qr-frame").hidden = true;
        return;
      }
      if (!window.QRCode) throw new Error("The QR display library is unavailable.");
      if (loading) loading.hidden = false;
      const result = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}/qr`, { method: "POST" });
      const target = document.querySelector("#qr-code");
      target.replaceChildren();
      new QRCode(target, { text: result.qr_payload, width: 220, height: 220, correctLevel: QRCode.CorrectLevel.M });
      document.querySelector("#qr-result").hidden = false;
      placeholder.hidden = true;
      api.text(document.querySelector("#qr-issued"), dateTimeHcmc(result.issued_at));
      api.showMessage(message, "Your current entry QR is ready.", "success");
    } catch (error) {
      if (error.status === 409 && error.data?.detail === "A used booking QR cannot be reissued") {
        const placeholder = document.querySelector("#qr-placeholder");
        placeholder.closest(".tv3-qr-frame").hidden = true;
        document.querySelector("#qr-result").hidden = true;
        const qrStateNote = document.querySelector("#qr-state-note");
        if (qrStateNote) {
          qrStateNote.replaceChildren(document.createElement("i"), document.createTextNode("This entry code has already been used."));
          qrStateNote.firstElementChild.className = "bi bi-check-circle";
          qrStateNote.firstElementChild.setAttribute("aria-hidden", "true");
          qrStateNote.hidden = false;
        }
        const checkinNote = document.querySelector("#qr-checkin-note");
        if (checkinNote) checkinNote.hidden = true;
        return;
      }
      api.showMessage(message, api.apiError(error), "danger");
    }
    finally { if (loading) loading.hidden = true; }
  }

  async function checkinSuccess() {
    const message = document.querySelector("#page-message");
    const id = params.get("id");
    if (!id) return api.showMessage(message, "Booking ID is missing. Check-in cannot be verified.", "warning");
    try {
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}`);
      if (booking.status !== "CHECKED_IN") throw new Error("The booking service has not confirmed check-in.");
      document.querySelector("#verified-state").hidden = false;
      api.text(document.querySelector("#success-code"), booking.booking_code);
      const info = (!booking.court_name || !booking.venue_name) ? await courtInfo(booking) : null;
      const courtName = booking.court_name || (info && info.court) || "Court information unavailable";
      api.text(document.querySelector("#success-court"), courtName);
      const venueRow = document.querySelector("#success-venue-row");
      const venueName = booking.venue_name || (info && info.venue) || "";
      if (venueRow) venueRow.hidden = !venueName;
      if (venueName) api.text(document.querySelector("#success-venue"), venueName);
      const slots = Array.isArray(booking.slots) && booking.slots.length ? booking.slots : [{ slot_date: null, start_time: booking.start_time, end_time: booking.end_time }];
      api.text(document.querySelector("#success-time"), slots.map(slotDateTime).join(" · "));
      api.showMessage(message, "Check-in verified by the booking service.", "success");
    } catch (error) { api.showMessage(message, api.apiError(error), "warning"); }
  }

  if (page === "customer-history") history();
  if (page === "customer-detail") {
    detail();
    document.querySelector("#cancel-booking")?.addEventListener("click", cancel);
    document.querySelector("#retry-booking-detail")?.addEventListener("click", detail);
  }
  if (page === "customer-payment") paymentPage();
  if (page === "customer-qr") qrPage();
  if (page === "customer-checkin-success") checkinSuccess();
})();
