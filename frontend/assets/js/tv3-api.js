(function () {
  "use strict";

  const defaults = { bookingBaseUrl: "http://localhost:8001", paymentBaseUrl: "http://localhost:8002" };
  const config = Object.assign({}, defaults, window.TV3_CONFIG || {});

  async function getAccessToken() {
    const auth = window.TV1_AUTH;
    if (!auth || typeof auth.getAccessToken !== "function") {
      throw new Error("Phiên đăng nhập chưa được kết nối. Cần TV1 cung cấp window.TV1_AUTH.getAccessToken() để dùng JWT hiện có.");
    }
    const token = await auth.getAccessToken();
    if (!token || typeof token !== "string") throw new Error("Bạn cần đăng nhập bằng tài khoản hệ thống trước khi tiếp tục.");
    return token;
  }

  async function request(service, path, options) {
    const opts = options || {};
    const base = service === "payment" ? config.paymentBaseUrl : config.bookingBaseUrl;
    const headers = new Headers(opts.headers || {});
    headers.set("Authorization", `Bearer ${await getAccessToken()}`);
    if (opts.body !== undefined) headers.set("Content-Type", "application/json");
    let response;
    try {
      response = await fetch(`${base.replace(/\/$/, "")}${path}`, Object.assign({}, opts, { headers }));
    } catch (_) {
      throw new Error(`Không kết nối được ${service === "payment" ? "Payment" : "Booking"} Service. Kiểm tra service, địa chỉ API và CORS/gateway.`);
    }
    const contentType = response.headers.get("content-type") || "";
    const data = contentType.includes("application/json") ? await response.json() : null;
    if (!response.ok) {
      const detail = data && data.detail ? String(data.detail) : `HTTP ${response.status}`;
      const error = new Error(detail);
      error.status = response.status;
      error.data = data;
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
    return Number.isFinite(number) ? new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(number) : "—";
  }

  function dateTime(value) {
    if (!value) return "—";
    const normalized = typeof value === "string" && !value.includes("Z") && !/[+-][0-9]{2}:?[0-9]{2}$/.test(value) ? value + "Z" : value;
    const date = new Date(normalized);
    return Number.isNaN(date.valueOf()) ? String(value) : new Intl.DateTimeFormat("vi-VN", { dateStyle: "medium", timeStyle: "short" }).format(date);
  }

  function text(element, value) {
    if (element) element.textContent = value == null || value === "" ? "—" : String(value);
  }

  function escape(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
  }

  function statusBadge(status) {
    const value = status || "UNKNOWN";
    return `<span class="tv3-status" data-status="${escape(value)}">${escape(value.replaceAll("_", " "))}</span>`;
  }

  function showMessage(element, message, kind) {
    if (!element) return;
    element.className = `alert alert-${kind || "info"} mb-0`;
    element.textContent = message;
    element.hidden = false;
  }

  function hideMessage(element) {
    if (element) element.hidden = true;
  }

  function withBusy(button, busy, label) {
    if (!button) return;
    if (busy) {
      button.dataset.originalText = button.textContent;
      button.disabled = true;
      button.textContent = label || "Đang xử lý…";
    } else {
      button.disabled = false;
      if (button.dataset.originalText) button.textContent = button.dataset.originalText;
    }
  }

  function apiError(error) {
    if (error && error.status === 401) return "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.";
    if (error && error.status === 403) return "Tài khoản hiện tại không có quyền thực hiện thao tác này.";
    if (error && error.status === 404) return "Không tìm thấy dữ liệu theo yêu cầu.";
    if (error && error.status === 409) return error.message;
    if (error && error.status === 503) return `Tính năng tạm thời chưa sẵn sàng: ${error.message}`;
    return error && error.message ? error.message : "Đã xảy ra lỗi không xác định.";
  }

  function timestamp(value) {
    if (!value) return NaN;
    const normalized = typeof value === "string" && !value.includes("Z") && !/[+-][0-9]{2}:?[0-9]{2}$/.test(value) ? value + "Z" : value;
    return new Date(normalized).getTime();
  }

  window.TV3 = { config, request, query, idempotencyKey, money, dateTime, timestamp, text, escape, statusBadge, showMessage, hideMessage, withBusy, apiError };
})();
