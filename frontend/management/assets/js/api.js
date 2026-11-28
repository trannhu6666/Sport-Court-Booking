(function () {
  "use strict";

  var config = window.ManagementConfig || {};
  var baseUrl = String(config.apiBaseUrl || "").replace(/\/+$/, "");
  var bookingBaseUrl = String(config.bookingBaseUrl || "").replace(/\/+$/, "");
  var paymentBaseUrl = String(config.paymentBaseUrl || "").replace(/\/+$/, "");
  var courtBaseUrl = String(config.courtBaseUrl || "").replace(/\/+$/, "");
  var tokenKey = "access_token";
  var expiryKey = "access_token_expires_at";
  var roleKey = "user_role";
  var userKey = "user_info";
  var clientSessionMs = 30 * 60 * 1000;

  function readToken() {
    try {
      var token = window.localStorage.getItem(tokenKey) || "";
      var expiresAt = Number(window.localStorage.getItem(expiryKey) || 0);
      if (token && (!expiresAt || Date.now() >= expiresAt)) {
        clearToken();
        return "";
      }
      return token;
    }
    catch (error) { return ""; }
  }

  function setToken(token, user, expiresIn) {
    window.localStorage.setItem(tokenKey, token);
    var serverLifetime = Number(expiresIn) > 0 ? Number(expiresIn) * 1000 : clientSessionMs;
    window.localStorage.setItem(expiryKey, String(Date.now() + Math.min(clientSessionMs, serverLifetime)));
    if (user) {
      window.localStorage.setItem(roleKey, String(user.role || ""));
      window.localStorage.setItem(userKey, JSON.stringify(user));
    }
  }

  function clearToken() {
    window.localStorage.removeItem(tokenKey);
    window.localStorage.removeItem(expiryKey);
    window.localStorage.removeItem(roleKey);
    window.localStorage.removeItem(userKey);
  }

  function errorMessage(detail, fallback) {
    if (Array.isArray(detail)) {
      return detail.map(function (item) {
        var location = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
        return (location ? location + ": " : "") + (item.msg || "Invalid value");
      }).join("; ");
    }
    if (detail && typeof detail === "object") return JSON.stringify(detail);
    return detail === undefined || detail === null || detail === "" ? fallback : String(detail);
  }

  function ApiError(status, detail, fallback) {
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
    this.message = errorMessage(detail, fallback);
  }
  ApiError.prototype = Object.create(Error.prototype);
  ApiError.prototype.constructor = ApiError;

  function request(path, options) {
    var settings = options || {};
    var headers = { Accept: "application/json" };
    var token = settings.auth === false ? "" : readToken();
    if (token) headers.Authorization = "Bearer " + token;
    var requestOptions = { method: settings.method || "GET", headers: headers };
    if (settings.body !== undefined) {
      headers["Content-Type"] = "application/json";
      requestOptions.body = JSON.stringify(settings.body);
    }
    var targetBase = /^\/api\/v1\/(?:sports|venues|courts|time-slots|admin\/catalogue\/summary)/.test(path)
      ? courtBaseUrl
      : (/^\/api\/v1\/(?:owner\/(?:bookings|check-ins|revenue)|admin\/(?:bookings|check-ins)|bookings\/)/.test(path)
      ? bookingBaseUrl
      : (/^\/api\/v1\/(?:payments|admin\/payments)/.test(path) ? paymentBaseUrl : baseUrl));
    return window.fetch(targetBase + path, requestOptions).then(function (response) {
      if (response.status === 204) return null;
      return response.json().catch(function () { return {}; }).then(function (body) {
        if (!response.ok) {
          if (response.status === 401 && path !== "/api/v1/auth/login") {
            window.dispatchEvent(new window.CustomEvent("management:unauthorized"));
          }
          throw new ApiError(response.status, body.detail, response.status + " " + response.statusText);
        }
        return body;
      });
    }).catch(function (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, error && error.message, "Could not connect to the API Gateway.");
    });
  }

  window.CourtApi = {
    baseUrl: baseUrl,
    bookingBaseUrl: bookingBaseUrl,
    paymentBaseUrl: paymentBaseUrl,
    courtBaseUrl: courtBaseUrl,
    ApiError: ApiError,
    get: function (path) { return request(path); },
    post: function (path, body, authenticated) { return request(path, { method: "POST", body: body, auth: authenticated !== false }); },
    put: function (path, body) { return request(path, { method: "PUT", body: body }); },
    patch: function (path, body) { return request(path, { method: "PATCH", body: body }); },
    delete: function (path) { return request(path, { method: "DELETE" }); },
    login: function (email, password) {
      return request("/api/v1/auth/login", { method: "POST", body: { email: email, password: password }, auth: false });
    },
    updateCurrentUser: function (profile) {
      return request("/api/v1/users/me", { method: "PATCH", body: profile }).then(function (user) {
        window.localStorage.setItem(roleKey, String(user.role || ""));
        window.localStorage.setItem(userKey, JSON.stringify(user));
        return user;
      });
    },
    setAccessToken: setToken,
    clearAccessToken: clearToken,
    hasAccessToken: function () { return !!readToken(); }
  };
})();
