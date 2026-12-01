(function () {
  "use strict";

  // All browser API traffic stays on the current origin and is routed by Nginx.
  const config = { gatewayBasePath: "" };

  async function getAccessToken() {
    const auth = window.AUTH;
    if (!auth || typeof auth.getAccessToken !== "function") {
      throw new Error("Sign in to view your bookings. The authentication adapter is unavailable.");
    }
    const token = await auth.getAccessToken();
    if (!token || typeof token !== "string") throw new Error("Sign in to continue.");
    return token;
  }

  async function request(service, path, options) {
    const opts = options || {};
    const headers = new Headers(opts.headers || {});
    headers.set("ngrok-skip-browser-warning", "true");
    headers.set("Authorization", `Bearer ${await getAccessToken()}`);
    if (opts.body !== undefined) headers.set("Content-Type", "application/json");
    let response;
    try {
      response = await fetch(`${config.gatewayBasePath}${path}`, Object.assign({}, opts, { headers }));
    } catch (_) {
      const serviceName = service === "payment" ? "payment" : service === "court" ? "court" : "booking";
      throw new Error(`We couldn't reach the ${serviceName} service. Please try again later.`);
    }
    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : null;
    if (!response.ok) {
      const detail = data && data.detail;
      let message = `HTTP ${response.status}`;
      if (typeof detail === "string" && detail.trim()) {
        message = detail;
      } else if (Array.isArray(detail)) {
        const issues = detail.map((item) => {
          if (!item || typeof item !== "object") return "";
          const location = Array.isArray(item.loc) ? item.loc.filter((part) => part !== "body").join(" → ") : "";
          const reason = typeof item.msg === "string" ? item.msg.replace(/^Value error,\s*/i, "") : "Invalid value";
          return location ? `${location}: ${reason}` : reason;
        }).filter(Boolean);
        if (issues.length) message = `Please check the selected booking details: ${issues.join("; ")}.`;
      }
      const error = new Error(message);
      error.status = response.status;
      error.data = data;
      if (response.status === 401 && window.AUTH && typeof window.AUTH.clearSession === "function") {
        try { window.AUTH.clearSession(); } catch (_) { /* Keep the original authorization error visible. */ }
      }
      throw error;
    }
    return data;
  }

  function query(params) {
    const search = new URLSearchParams();
    Object.entries(params || {}).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") search.set(key, value);
    });
    return search.toString();
  }

  function idempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    return Array.from(bytes, (n) => n.toString(16).padStart(2, "0")).join("");
  }

  function money(value) {
    const number = Number(value);
    return Number.isFinite(number) ? new Intl.NumberFormat("en-US", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(number) : "—";
  }

  function dateTime(value) {
    if (!value) return "—";
    const normalized = typeof value === "string" && !value.includes("Z") && !/[+-][0-9]{2}:?[0-9]{2}$/.test(value) ? value + "Z" : value;
    const date = new Date(normalized);
    return Number.isNaN(date.valueOf()) ? String(value) : new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" }).format(date);
  }

  function text(element, value) {
    if (element) element.textContent = value == null || value === "" ? "—" : String(value);
  }

  function escape(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  }

  function statusBadge(status) {
    const value = status || "UNKNOWN";
    return `<span class="cb-status" data-status="${escape(value)}">${escape(value.replaceAll("_", " "))}</span>`;
  }

  function showMessage(element, message, kind) {
    if (!element) return;
    if (element._tv3MessageTimer) {
      window.clearTimeout(element._tv3MessageTimer);
      element._tv3MessageTimer = null;
    }
    const authNotice = /sign in to view your bookings|sign in to continue|session has expired/i.test(String(message));
    const toast = !authNotice && ["success", "info"].includes(kind || "info");
    element.className = authNotice ? "cb-auth-notice mb-0" : `alert alert-${kind || "info"} mb-0${toast ? " cb-toast-message" : ""}`;
    if (authNotice) element.setAttribute("role", "status");
    else element.setAttribute("role", "alert");
    if (authNotice) {
      const signIn = new URL("sign-in.html", window.location.href);
      const pathname = window.location.pathname;
      const allowedRoutes = new Set(["/customer/my-bookings.html", "/customer/booking-detail.html", "/customer/booking-payment.html", "/customer/booking-qr.html", "/customer/checkin-success.html"]);
      if (allowedRoutes.has(pathname)) {
        const current = new URLSearchParams(window.location.search);
        const allowedParams = ["/customer/booking-detail.html", "/customer/booking-qr.html", "/customer/checkin-success.html"].includes(pathname) ? ["id"] :
          pathname === "/customer/booking-payment.html" ? ["booking_id", "payment_id", "slot_id", "vnpay_return"] : [];
        const next = new URLSearchParams();
        allowedParams.forEach((key) => {
          const value = current.get(key);
          if (key === "vnpay_return" ? value === "1" : value && /^\d+$/.test(value)) next.set(key, value);
        });
        signIn.searchParams.set("next", `${pathname}${next.size ? `?${next}` : ""}`);
      }
      const link = document.createElement("a");
      link.href = signIn.href;
      link.className = "ms-2 fw-semibold";
      link.textContent = "Sign in";
      element.replaceChildren(document.createTextNode(`${message} `), link);
    } else {
      element.textContent = message;
    }
    element.hidden = false;
    if (toast) element._tv3MessageTimer = window.setTimeout(() => hideMessage(element), 4500);
  }

  function hideMessage(element) {
    if (!element) return;
    if (element._tv3MessageTimer) {
      window.clearTimeout(element._tv3MessageTimer);
      element._tv3MessageTimer = null;
    }
    element.hidden = true;
    element.classList.remove("cb-toast-message");
  }

  function withBusy(button, busy, label) {
    if (!button) return;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.disabled = true;
      button.textContent = label || "Working…";
    } else {
      button.disabled = false;
      if (button.dataset.originalText) button.textContent = button.dataset.originalText;
    }
  }

  function apiError(error) {
    if (error && error.status === 401) return "Your session has expired. Please sign in again.";
    if (error && error.status === 403) return "You don't have permission to do that.";
    if (error && error.status === 404) return "We couldn't find the requested information.";
    if (error && error.status === 409) {
      const detail = String(error.message || "");

      // A customer may have only one active HOLD/checkout session at a time.
      if (/already have an active HOLD session|active HOLD session/i.test(detail)) {
        return "You already have a booking awaiting payment. Open My Bookings to continue that payment, or wait until its 10-minute hold expires before starting another booking.";
      }

      // The selected slot has been claimed by another customer or is no longer bookable.
      if (/requested slot is no longer available|time slot is (?:held by another session|no longer available)|court slot is unavailable|slot.*(?:not available|unavailable)|already exists for one or more selected slots/i.test(detail)) {
        return "This time slot is no longer available. Refresh the schedule and choose another available time.";
      }

      if (/at most five slots|reserve at most five slots|between one and five time slots/i.test(detail)) {
        return "You can select up to five time slots for the same court on one day. Please adjust your selection.";
      }

      if (/HOLD session has expired|booking HOLD session has expired/i.test(detail)) {
        return "Your 10-minute hold has expired. Return to the schedule, refresh availability, and select available times again.";
      }

      if (/only an ACTIVE session|slots can only be changed|session is not active|confirmed slots cannot be changed|checkout.*claimed/i.test(detail)) {
        return "This booking can no longer be changed because checkout has started or the hold is no longer active. Open My Bookings and refresh the booking status.";
      }

      if (/original slot is no longer held|previously selected slot is no longer held|slot ownership|selection changed/i.test(detail)) {
        return "Your selected times have changed and could not be updated. Open My Bookings, refresh this booking, and review the held times before trying again.";
      }

      // Never show internal adapter messages such as "Court HOLD session or slot conflict".
      return "We couldn't complete this booking because its status or time-slot availability has changed. Refresh My Bookings or the schedule and try again.";
    }
    if (error && error.status === 503) return "This feature is temporarily unavailable. Please try again later.";
    return error && error.message ? error.message : "Something went wrong. Please try again.";
  }

  function timestamp(value) {
    if (!value) return NaN;
    const normalized = typeof value === "string" && !value.includes("Z") && !/[+-][0-9]{2}:?[0-9]{2}$/.test(value) ? value + "Z" : value;
    return new Date(normalized).getTime();
  }

  window.TV3 = { config, request, query, idempotencyKey, money, dateTime, timestamp, text, escape, statusBadge, showMessage, hideMessage, withBusy, apiError };
})();
