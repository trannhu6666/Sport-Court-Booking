(function () {
  "use strict";
  const api = window.TV3;
  const params = new URLSearchParams(location.search);
  const page = document.body.dataset.page;

  function renderStatus(element, status) {
    if (!element) return;
    const value = status || "UNKNOWN";
    element.classList.add("cb-status");
    element.dataset.status = value;
    element.textContent = value.replaceAll("_", " ");
  }

  function bookingCard(booking) {
    const when = `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`;
    return `<article class="cb-card p-3 h-100">
      <div class="d-flex flex-wrap justify-content-between gap-2 align-items-start">
        <div><div class="cb-eyebrow">${api.escape(booking.booking_code)}</div><h2 class="h5 mt-1 mb-1">${api.escape(booking.court_name || "Court information unavailable")}</h2><div class="text-secondary small">${api.escape(booking.venue_name || "")}</div></div>
        ${api.statusBadge(booking.status)}
      </div>
      <hr class="cb-divider my-3">
      <div class="small text-secondary"><i class="bi bi-calendar3 me-2"></i>${api.escape(when)}</div>
      <div class="d-flex justify-content-between align-items-center mt-3"><strong>${api.money(booking.total_amount)}</strong><a class="btn btn-sm btn-outline-secondary" href="booking-detail.html?id=${encodeURIComponent(booking.id)}">View details <i class="bi bi-arrow-right ms-1"></i></a></div>
    </article>`;
  }

  async function history() {
    const list = document.querySelector("#booking-list");
    const message = document.querySelector("#page-message");
    const filter = document.querySelector("#status-filter");
    const search = document.querySelector("#booking-search");
    const more = document.querySelector("#load-more-bookings");
    let records = [];
    let offset = 0;
    try {
      list.innerHTML = `<div class="col-12"><div class="cb-empty"><span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Loading bookings…</div></div>`;
      records = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: 0, limit: 100 })}`);
      if (more) more.hidden = records.length < 100;
      function render() {
        const term = (search.value || "").trim().toLowerCase();
        const selected = filter.value;
        const visible = records.filter((booking) => (!selected || booking.status === selected) && (!term || `${booking.booking_code} ${booking.court_name || ""} ${booking.court_id}`.toLowerCase().includes(term)));
        if (visible.length) {
          list.innerHTML = visible.map(bookingCard).join("");
        } else if (!records.length) {
          list.innerHTML = `<div class="col-12"><div class="cb-card cb-empty"><div class="cb-empty-icon"><i class="bi bi-calendar2-plus"></i></div><strong>No bookings yet</strong><div class="small mt-1">When you book a court, it will appear here.</div><a class="btn btn-sm btn-outline-secondary mt-3" href="find-courts.html">Explore courts</a></div></div>`;
        } else {
          list.innerHTML = `<div class="col-12"><div class="cb-card cb-empty"><div class="cb-empty-icon"><i class="bi bi-calendar2-x"></i></div><strong>No bookings found</strong><div class="small mt-1">Try changing your filters.</div></div></div>`;
        }
      }
      filter.addEventListener("change", render);
      search.addEventListener("input", render);
      more?.addEventListener("click", async () => {
        api.withBusy(more, true, "Loading…");
        try {
          const nextOffset = offset + 100;
          const next = await api.request("booking", `/api/v1/bookings/me?${api.query({ offset: nextOffset, limit: 100 })}`);
          offset = nextOffset;
          records = records.concat(next);
          more.hidden = next.length < 100;
          render();
        } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
        finally { api.withBusy(more, false); }
      });
      render();
    } catch (error) {
      list.innerHTML = "";
      api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger");
    }
  }

  function setBookingDetails(booking) {
    api.text(document.querySelector("#booking-code"), booking.booking_code);
    api.text(document.querySelector("#booking-court"), booking.court_name || "Court information unavailable");
    const venue = document.querySelector("#booking-venue");
    api.text(venue, booking.venue_name || "");
    if (venue) venue.hidden = !booking.venue_name;
    api.text(document.querySelector("#booking-time"), `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`);
    api.text(document.querySelector("#booking-amount"), api.money(booking.total_amount));
    api.text(document.querySelector("#hold-expiry"), api.dateTime(booking.hold_expires_at));
    renderStatus(document.querySelector("#booking-status"), booking.status);
    const payLink = document.querySelector("#pay-link");
    if (payLink) payLink.href = `booking-payment.html?booking_id=${encodeURIComponent(booking.id)}`;
    if (payLink) payLink.hidden = booking.status !== "PENDING_PAYMENT";
    const qrLink = document.querySelector("#qr-link");
    if (qrLink) qrLink.href = `booking-qr.html?id=${encodeURIComponent(booking.id)}`;
    if (qrLink) qrLink.hidden = booking.status !== "CONFIRMED";
    const cancel = document.querySelector("#cancel-booking");
    const cancelWindowOpen = booking.paid_at && api.timestamp(booking.paid_at) + 30 * 60 * 1000 >= Date.now() && api.timestamp(booking.start_time) > Date.now();
    if (cancel) cancel.hidden = booking.status !== "CONFIRMED" || !cancelWindowOpen;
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
      api.text(document.querySelector("#payment-status"), `${payment.status} · ${payment.method} · ${api.money(payment.amount)}`);
    }).catch((error) => {
      api.text(document.querySelector("#payment-status"), error.status === 404 ? "No payment created" : "Payment status unavailable");
      if (error.status === 401 || error.status === 403) api.showMessage(document.querySelector("#page-message"), api.apiError(error), "danger");
    });
    if (booking.status === "CHECKED_IN") document.querySelector("#checked-in-note").hidden = false;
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
    const simulateButton = document.querySelector("#simulate-payment");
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
    let initiationKey = null;
    let mockAttemptKey = null;
    let vnpayAttemptKey = null;
    let timer;
    const bookingPanel = document.querySelector("#booking-summary");
    const slotInput = document.querySelector("#slot-id");
    if (slotInput) slotInput.value = params.get("slot_id") || window.TV3Navigation?.getSelectedSlotId() || "";
    const slotForm = document.querySelector("#slot-form");
    const paymentOptionsPanel = document.querySelector("#payment-options-panel");
    const courtSelectionNotice = document.querySelector("#court-selection-notice");
    const method = document.querySelector("#payment-method");
    const countdown = document.querySelector("#hold-countdown");
    const checkoutLoading = document.querySelector("#checkout-loading");
    const checkoutLoadingText = document.querySelector("#checkout-loading-text");
    const retryCheckout = document.querySelector("#retry-checkout");
    let paymentStartInFlight = false;
    let mockSubmissionInFlight = false;
    let vnpayRetryInFlight = false;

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
      const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}`);
      bookingStatus = booking.status;
      api.text(document.querySelector("#booking-code"), booking.booking_code);
      api.text(document.querySelector("#court-name"), booking.court_name || "Court information unavailable");
      const venueName = document.querySelector("#venue-name");
      api.text(venueName, booking.venue_name || "");
      if (venueName) venueName.hidden = !booking.venue_name;
      api.text(document.querySelector("#booking-time"), `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`);
      api.text(document.querySelector("#booking-price"), api.money(booking.total_amount));
      renderStatus(document.querySelector("#booking-state"), booking.status);
      if (bookingPanel) bookingPanel.hidden = false;
      if (paymentOptionsPanel) paymentOptionsPanel.hidden = false;
      if (checkoutLoading) checkoutLoading.hidden = true;
      if (courtSelectionNotice) courtSelectionNotice.hidden = true;
      slotForm.hidden = true;
      payButton.hidden = booking.status !== "PENDING_PAYMENT" || Boolean(paymentId);
      method.disabled = booking.status !== "PENDING_PAYMENT" || Boolean(paymentId);
      const expiry = api.timestamp(booking.hold_expires_at);
      clearInterval(timer);
      if (booking.status !== "PENDING_PAYMENT") {
        countdown.textContent = booking.status === "CONFIRMATION_PENDING" ? "Awaiting court" : "Not required";
        return;
      }
      if (!Number.isFinite(expiry)) {
        countdown.textContent = "Timer unavailable";
        return;
      }
      if (expiry <= Date.now()) {
        countdown.textContent = "Hold expired";
        return;
      }
      timer = setInterval(async () => {
        const remaining = expiry - Date.now();
        if (remaining <= 0) {
          clearInterval(timer);
          countdown.textContent = "Hold expired";
          try { await loadBooking(); } catch (error) { api.showMessage(message, api.apiError(error), "warning"); }
          return;
        }
        const minutes = Math.floor(remaining / 60000);
        const seconds = Math.floor(remaining % 60000 / 1000);
        countdown.textContent = `${minutes}:${String(seconds).padStart(2, "0")}`;
      }, 1000);
    }

    slotForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!slotInput.value) {
        api.showMessage(message, "Choose an available time from Court Service before creating a booking.", "warning");
        return;
      }
      const button = slotForm.querySelector("button[type=submit]");
      api.withBusy(button, true, "Holding your slot…");
      try {
        const result = await api.request("booking", "/api/v1/bookings", { method: "POST", body: JSON.stringify({ slot_id: Number(slotInput.value) }) });
        bookingId = String(result.id);
        window.TV3Navigation?.clearSelectedSlot();
        params.set("booking_id", bookingId);
        params.delete("slot_id");
        window.history.replaceState(null, "", `${location.pathname}?${params.toString()}`);
        await loadBooking();
        api.showMessage(message, "Booking created.", "success");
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
      if (!bookingId) {
        bookingId = String(payment.booking_id);
        await loadBooking();
      }
      method.value = payment.method;
      method.disabled = true;
      api.text(document.querySelector("#payment-code"), payment.payment_code);
      renderStatus(document.querySelector("#payment-state"), payment.status);
      document.querySelector("#payment-panel").hidden = false;
      if (checkoutLoading) checkoutLoading.hidden = true;
      simulateButton.hidden = payment.method !== "MOCK" || payment.status === "SUCCESS" || bookingStatus !== "PENDING_PAYMENT";
      payButton.hidden = true;
      if (payment.status === "SUCCESS") {
        try {
          const booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(bookingId)}`);
          if (booking.status === "CONFIRMED") api.showMessage(message, "Payment succeeded and your court booking is confirmed.", "success");
          else if (booking.status === "CHECKED_IN") api.showMessage(message, "Payment succeeded. Your booking has been checked in.", "success");
          else if (booking.status === "CONFIRMATION_PENDING") api.showMessage(message, "Payment succeeded. Your booking is awaiting court confirmation.", "warning");
          else api.showMessage(message, `Payment SUCCESS; booking status: ${booking.status}.`, "info");
          await loadBooking();
        } catch (error) {
          if (error.status === 401 || error.status === 403) api.showMessage(message, api.apiError(error), "danger");
          else api.showMessage(message, "Payment succeeded, but booking status is not yet available.", "warning");
        }
      } else if (payment.status === "FAILED") {
        api.showMessage(message, "Payment failed. Booking status is checked separately.", "danger");
      } else if (payment.status === "PENDING") {
        api.showMessage(message, "Payment is processing. The booking will update after the payment result is verified.", "info");
      }
      if (payment.status === "FAILED") vnpayAttemptKey = null;
      if (retryVnpay) {
        retryVnpay.hidden = payment.method !== "VNPAY" || payment.status !== "FAILED" || bookingStatus !== "PENDING_PAYMENT";
        retryVnpay.textContent = "Retry VNPay Sandbox payment";
      }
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
        slotForm.hidden = !slotInput.value;
        courtSelectionNotice.hidden = Boolean(slotInput.value);
        paymentOptionsPanel.hidden = true;
        payButton.hidden = true;
        method.disabled = true;
        simulateButton.hidden = true;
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

    payButton.addEventListener("click", async () => {
      if (paymentStartInFlight || payButton.disabled) return;
      if (!bookingId) return api.showMessage(message, "Create a valid booking before starting payment.", "warning");
      paymentStartInFlight = true;
      api.withBusy(payButton, true, "Starting payment…");
      try {
        if (!paymentId) {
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
        await loadPayment();
        simulateButton.hidden = false;
      } catch (error) { api.showMessage(message, api.apiError(error), error.status === 503 ? "warning" : "danger"); }
      finally { paymentStartInFlight = false; api.withBusy(payButton, false); }
    });

    simulateButton.addEventListener("click", async () => {
      if (mockSubmissionInFlight || simulateButton.disabled) return;
      mockSubmissionInFlight = true;
      const result = document.querySelector("#mock-result").value;
      mockAttemptKey = mockAttemptKey || api.idempotencyKey();
      api.withBusy(simulateButton, true, "Submitting result…");
      try {
        const outcome = await api.request("payment", `/api/v1/payments/${encodeURIComponent(paymentId)}/simulate`, { method: "POST", headers: { "Idempotency-Key": mockAttemptKey }, body: JSON.stringify({ result, failure_reason: result === "FAILED" ? "Customer selected MOCK failure" : null }) });
        mockAttemptKey = null;
        payment = outcome.payment;
        renderStatus(document.querySelector("#payment-state"), payment.status);
        simulateButton.hidden = payment.status === "SUCCESS" || bookingStatus !== "PENDING_PAYMENT";
        await loadPayment();
        if (result === "FAILED") {
          api.showMessage(message, "Mock payment failed. You can retry while the booking hold is active.", "warning");
        }
      } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
      finally { mockSubmissionInFlight = false; api.withBusy(simulateButton, false); }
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
    const button = document.querySelector("#issue-qr");
    const id = params.get("id");
    let booking;
    if (!id) return api.showMessage(message, "Booking ID is missing from the link.", "warning");
    try {
      booking = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}`);
      api.text(document.querySelector("#qr-booking-code"), booking.booking_code);
      api.text(document.querySelector("#qr-court"), booking.court_name || "Court information unavailable");
      api.text(document.querySelector("#qr-time"), `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`);
      api.text(document.querySelector("#qr-state"), booking.status);
      if (booking.status !== "CONFIRMED") {
        button.disabled = true;
        return api.showMessage(message, "QR codes are available only for confirmed bookings.", "warning");
      }
    } catch (error) { button.disabled = true; return api.showMessage(message, api.apiError(error), "danger"); }
    button.addEventListener("click", async () => {
      api.withBusy(button, true, "Creating QR code…");
      try {
        if (!window.QRCode) throw new Error("The QR library could not load. No new token was created.");
        const result = await api.request("booking", `/api/v1/bookings/${encodeURIComponent(id)}/qr`, { method: "POST" });
        const target = document.querySelector("#qr-code");
        target.replaceChildren();
        new QRCode(target, { text: result.qr_payload, width: 220, height: 220, correctLevel: QRCode.CorrectLevel.M });
        document.querySelector("#qr-result").hidden = false;
        document.querySelector("#qr-placeholder").hidden = true;
        api.text(document.querySelector("#qr-issued"), api.dateTime(result.issued_at));
        api.showMessage(message, "A new QR code is ready. Any previous code has been revoked.", "success");
      } catch (error) { api.showMessage(message, api.apiError(error), "danger"); }
      finally { api.withBusy(button, false); }
    });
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
      api.text(document.querySelector("#success-court"), booking.court_name || "Court information unavailable");
      api.text(document.querySelector("#success-time"), `${api.dateTime(booking.start_time)} – ${api.dateTime(booking.end_time)}`);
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
