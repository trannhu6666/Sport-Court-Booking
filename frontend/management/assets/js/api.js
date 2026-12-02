(function () {
  "use strict";

  var config = window.ManagementConfig || {};
  var gatewayBasePath = String(config.gatewayBasePath || "").replace(/\/+$/, "");

  function readToken() {
    try {
      return window.AUTH && typeof window.AUTH.getAccessToken === "function" ? window.AUTH.getAccessToken() : "";
    } catch (error) { return ""; }
  }

  function setToken(token, user, expiresIn) {
    if (!window.AUTH || typeof window.AUTH.setSession !== "function") {
      throw new Error("The shared authentication adapter is unavailable.");
    }
    window.AUTH.setSession(token, user, expiresIn);
  }

  function clearToken() {
    if (window.AUTH && typeof window.AUTH.clearSession === "function") window.AUTH.clearSession();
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
    var headers = {
      Accept: "application/json",
      "ngrok-skip-browser-warning": "true"
    };
    Object.keys(settings.headers || {}).forEach(function (key) { headers[key] = settings.headers[key]; });
    var token = settings.auth === false ? "" : readToken();
    if (token) headers.Authorization = "Bearer " + token;
    var requestOptions = { method: settings.method || "GET", headers: headers };
    if (settings.body !== undefined) {
      headers["Content-Type"] = "application/json";
      requestOptions.body = JSON.stringify(settings.body);
    }
    return window.fetch(gatewayBasePath + path, requestOptions).then(function (response) {
      if (response.status === 204) return null;
      return response.json().catch(function () { return {}; }).then(function (body) {
        if (!response.ok) {
          if (response.status === 401 && path !== "/api/v1/auth/login") {
            clearToken();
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

  function uploadCourtMedia(courtId, file, isPrimary, role) {
    var token = readToken();
    if (!token) return Promise.reject(new ApiError(401, "Bearer token required", "Sign in again before uploading media."));
    var body = new window.FormData();
    body.append("file", file);
    body.append("is_primary", isPrimary ? "true" : "false");
    var scope = role === "ADMIN" ? "admin" : "owner";
    return window.fetch(gatewayBasePath + "/api/v1/" + scope + "/courts/" + encodeURIComponent(courtId) + "/media", {
      method: "POST",
      headers: { Accept: "application/json", Authorization: "Bearer " + token, "ngrok-skip-browser-warning": "true" },
      body: body
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (result) {
        if (!response.ok) {
          if (response.status === 401) {
            clearToken();
            window.dispatchEvent(new window.CustomEvent("management:unauthorized"));
          }
          throw new ApiError(response.status, result.detail, response.status + " " + response.statusText);
        }
        return result;
      });
    }).catch(function (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, error && error.message, "Could not connect to the API Gateway.");
    });
  }

  function uploadVenueImage(venueId, file, role) {
    var token = readToken();
    if (!token) return Promise.reject(new ApiError(401, "Bearer token required", "Sign in again before uploading an image."));
    var body = new window.FormData();
    body.append("file", file);
    var scope = role === "ADMIN" ? "admin" : "owner";
    return window.fetch(gatewayBasePath + "/api/v1/" + scope + "/venues/" + encodeURIComponent(venueId) + "/image", {
      method: "POST",
      headers: { Accept: "application/json", Authorization: "Bearer " + token, "ngrok-skip-browser-warning": "true" },
      body: body
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (result) {
        if (!response.ok) {
          if (response.status === 401) {
            clearToken();
            window.dispatchEvent(new window.CustomEvent("management:unauthorized"));
          }
          throw new ApiError(response.status, result.detail, response.status + " " + response.statusText);
        }
        if (!result || String(result.id) !== String(venueId) || typeof result.image_url !== "string" || !result.image_url.startsWith("https://")) {
          throw new ApiError(502, "Court Service did not confirm the saved Venue image.", "Court Service did not confirm the saved Venue image.");
        }
        return result;
      });
    }).catch(function (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError(0, error && error.message, "Could not connect to the API Gateway.");
    });
  }

  window.CourtApi = {
    gatewayBasePath: gatewayBasePath,
    ApiError: ApiError,
    get: function (path) { return request(path); },
    post: function (path, body, authenticated, headers) { return request(path, { method: "POST", body: body, auth: authenticated !== false, headers: headers }); },
    put: function (path, body) { return request(path, { method: "PUT", body: body }); },
    patch: function (path, body) { return request(path, { method: "PATCH", body: body }); },
    delete: function (path) { return request(path, { method: "DELETE" }); },
    uploadCourtMedia: uploadCourtMedia,
    uploadVenueImage: uploadVenueImage,
    login: function (email, password) {
      return request("/api/v1/auth/login", { method: "POST", body: { email: email, password: password }, auth: false });
    },
    updateCurrentUser: function (profile) {
      if (!window.AUTH || typeof window.AUTH.updateCurrentUser !== "function") {
        return Promise.reject(new Error("The shared authentication adapter is unavailable."));
      }
      return window.AUTH.updateCurrentUser(profile);
    },
    setAccessToken: setToken,
    clearAccessToken: clearToken,
    hasAccessToken: function () {
      return !!(window.AUTH && typeof window.AUTH.hasAccessToken === "function" && window.AUTH.hasAccessToken());
    }
  };
})();
