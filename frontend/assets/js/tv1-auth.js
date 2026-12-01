(function (root) {
  "use strict";
  var config = Object.assign({ apiBaseUrl: "", googleClientId: "" }, root.TV1_CONFIG || {});
  var tokenKey = "access_token";
  var expiryKey = "access_token_expires_at";
  var roleKey = "user_role";
  var userKey = "user_info";
  var isManagementPage = /\/management\//.test(root.location.pathname);
  var sessionExpired = false;
  var sessionDurationMs = 30 * 60 * 1000;
  function token() {
    try {
      var value = root.localStorage.getItem(tokenKey) || "";
      if (!value) return "";
      var role = String(root.localStorage.getItem(roleKey) || "").toUpperCase();
      var allowedRole = isManagementPage ? (role === "ADMIN" || role === "OWNER") : role === "CUSTOMER";
      if (!allowedRole) {
        return "";
      }
      var expiresAt = Number(root.localStorage.getItem(expiryKey) || 0);
      if (!expiresAt || Date.now() >= expiresAt) {
        clearToken();
        sessionExpired = true;
        return "";
      }
      return value;
    } catch (_) { return ""; }
  }
  function setToken(value, user, expiresIn) {
    root.localStorage.setItem(tokenKey, value);
    var serverLifetime = Number(expiresIn) > 0 ? Number(expiresIn) * 1000 : sessionDurationMs;
    root.localStorage.setItem(expiryKey, String(Date.now() + Math.min(sessionDurationMs, serverLifetime)));
    if (user) {
      root.localStorage.setItem(roleKey, String(user.role || ""));
      root.localStorage.setItem(userKey, JSON.stringify(user));
    }
    sessionExpired = false;
  }
  function setSession(value, user, expiresIn) {
    if (!value || typeof value !== "string") throw new Error("Auth Service did not return an access token.");
    setToken(value, user, expiresIn);
  }
  function saveUser(user) {
    try {
      root.localStorage.setItem(roleKey, String(user.role || ""));
      root.localStorage.setItem(userKey, JSON.stringify(user));
    } catch (_) { }
  }
  function clearToken() { try { root.localStorage.removeItem(tokenKey); root.localStorage.removeItem(expiryKey); root.localStorage.removeItem(roleKey); root.localStorage.removeItem(userKey); } catch (_) { } sessionExpired = false; }
  function request(path, options) {
    var settings = options || {}, headers = {
      Accept: "application/json",
      "ngrok-skip-browser-warning": "true"
    };
    if (settings.body !== undefined) headers["Content-Type"] = "application/json";
    if (settings.auth !== false && token()) headers.Authorization = "Bearer " + token();
    return root.fetch(config.apiBaseUrl.replace(/\/$/, "") + path, { method: settings.method || "GET", headers: headers, body: settings.body === undefined ? undefined : JSON.stringify(settings.body) })
      .catch(function () { var error = new Error("We couldn't reach CourtBook right now. Check that the account service is running, then try again."); error.status = 0; throw error; })
      .then(function (response) { return response.json().catch(function () { return {}; }).then(function (data) { if (!response.ok) { var detail = Array.isArray(data.detail) ? data.detail.map(function (item) { return item.msg || "Check the information you entered."; }).join(" ") : data.detail; var error = new Error(detail || "Something went wrong. Please try again."); error.status = response.status; throw error; } return data; }); });
  }
  function continueAfterSignIn() {
    var next = new URLSearchParams(root.location.search).get("next");
    var allowedRoutes = ["/customer/my-bookings.html", "/customer/booking-detail.html", "/customer/booking-payment.html", "/customer/booking-qr.html", "/customer/checkin-success.html", "/customer/court-detail.html"];
    if (next) {
      try {
        var target = new URL(next, root.location.origin);
        if (target.origin === root.location.origin && allowedRoutes.indexOf(target.pathname) >= 0) {
          var query = new URLSearchParams();
          var allowedParams = ["/customer/booking-detail.html", "/customer/booking-qr.html", "/customer/checkin-success.html"].indexOf(target.pathname) >= 0 ? ["id"] :
            target.pathname === "/customer/booking-payment.html" ? ["booking_id", "payment_id", "slot_id", "vnpay_return"] :
            target.pathname === "/customer/court-detail.html" ? ["venue_id", "court_id", "date"] : [];
          allowedParams.forEach(function (key) {
            var value = target.searchParams.get(key);
            if (key === "vnpay_return" ? value === "1" : value && /^\d+$/.test(value)) query.set(key, value);
          });
          root.location.assign(target.pathname + (query.size ? "?" + query.toString() : ""));
          return;
        }
      } catch (_) { /* Invalid or unapproved next destinations fall back to Customer home. */ }
    }
    root.location.assign("../customer.html");
  }
  function acceptSession(result) {
    if (!result || !result.access_token) throw new Error("Auth Service did not return an access token.");
    var role = String(result.user && result.user.role || "").toUpperCase();
    if (role !== "CUSTOMER") throw new Error("This Customer website is available to CUSTOMER accounts only. Please sign in through the Management Web.");
    setToken(result.access_token, result.user, result.expires_in);
    continueAfterSignIn();
  }
  var bridge = {
    getAccessToken: function () { var value = token(); if (!value) throw new Error("Sign in to continue."); return value; },
    hasAccessToken: function () { return Boolean(token()); },
    hasExpiredSession: function () { return sessionExpired; },
    getCurrentUser: function () { return token() ? request("/api/v1/users/me").then(function (user) { saveUser(user); return user; }).catch(function (error) { if (error.status === 401) clearToken(); throw error; }) : Promise.resolve(null); },
    updateCurrentUser: function (user) { return request("/api/v1/users/me", { method: "PATCH", body: user }).then(function (updated) { saveUser(updated); return updated; }); },
    clearSession: clearToken,
    setSession: setSession
  };
  root.AUTH = bridge;
  // Compatibility for TV1 account/welcome scripts that still consume the old interface.
  root.TV1_AUTH = bridge;

  var state = document.querySelector("#auth-bridge-state"), message = document.querySelector("#auth-message"), forms = document.querySelector("#auth-forms"), profile = document.querySelector("#profile-form");
  if (!state) return;
  function showMessage(text, kind) {
    var friendly = text;
    if (kind === "danger" && /incorrect|inactive/i.test(String(text))) friendly = "That email and password don't match. Check them and try again.";
    else if (kind === "danger" && /already exists/i.test(String(text))) friendly = "An account with this email already exists. Try signing in instead.";
    else if (kind === "danger" && /invalid email|value is not a valid email/i.test(String(text))) friendly = "Enter a valid email address.";
    else if (kind === "danger" && /password/i.test(String(text)) && /at least|shorter|8 characters/i.test(String(text))) friendly = "Choose a password with at least 8 characters.";
    message.textContent = friendly; message.className = "alert alert-" + (kind || "info") + " cb-auth-message"; message.hidden = false;
  }
  function setBusy(form, busy) { form.querySelectorAll("button").forEach(function (button) { button.disabled = busy; }); }
  function renderProfile(user) {
    if (!user) return request("/api/v1/users/me").then(renderProfile);
    if (String(user.role || "").toUpperCase() !== "CUSTOMER") {
      profile.hidden = true;
      forms.hidden = false;
      document.querySelector(".cb-auth-tabs").hidden = false;
      showMessage("Only Customer accounts can use the Customer website. Sign in with a Customer account.", "warning");
      setServiceState("Customer sign-in required", false);
      return null;
    }
    forms.hidden = true; profile.hidden = false;
    document.querySelector(".cb-auth-tabs").hidden = true;
    document.querySelector("#profile-email").textContent = user.email;
    document.querySelector("#profile-role").textContent = user.role === "OWNER" ? "Court owner account" : user.role === "ADMIN" ? "Administrator account" : "Customer account";
    document.querySelector("#profile-status").textContent = user.is_active ? "Active" : "Inactive";
    document.querySelector("#profile-verified").textContent = user.email_verified ? "Verified" : "Not verified";
    var createdAt = user.created_at ? new Date(user.created_at) : null;
    document.querySelector("#profile-created").textContent = createdAt && !Number.isNaN(createdAt.getTime()) ? createdAt.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "—";
    document.querySelector("#profile-name").value = user.full_name || "";
    document.querySelector("#profile-phone").value = user.phone || "";
    state.innerHTML = '<span class="cb-auth-state-dot"></span>Account ready';
    message.hidden = true;
    return user;
  }
  function setServiceState(label, online) {
    state.innerHTML = '<span class="cb-auth-state-dot' + (online ? '' : ' is-offline') + '"></span>' + label;
  }
  function setMode(mode) {
    var register = mode === "register";
    document.querySelector("#login-form").hidden = register;
    document.querySelector("#register-form").hidden = !register;
    document.querySelector("#google-auth-options").hidden = register;
    document.querySelector("#auth-form-title").textContent = register ? "Create your account" : "Welcome back";
    document.querySelector("#auth-form-subtitle").textContent = register ? "It only takes a moment to get started." : "Sign in to continue to CourtBook.";
    document.querySelectorAll("[data-auth-mode]").forEach(function (button) {
      var active = button.dataset.authMode === mode;
      if (button.getAttribute("role") === "tab") { button.classList.toggle("is-active", active); button.setAttribute("aria-selected", String(active)); }
    });
    message.hidden = true;
  }
  if (new URLSearchParams(root.location.search).get("mode") === "register") setMode("register");
  document.querySelector("#auth-panel").addEventListener("click", function (event) {
    var button = event.target.closest("[data-auth-mode]");
    if (button) setMode(button.dataset.authMode);
  });
  document.querySelectorAll("[data-password-toggle]").forEach(function (button) {
    button.addEventListener("click", function () {
      var input = document.getElementById(button.dataset.passwordToggle), visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.setAttribute("aria-label", visible ? "Hide password" : "Show password");
      button.innerHTML = '<i class="bi ' + (visible ? "bi-eye-slash" : "bi-eye") + '"></i>';
    });
  });
  document.querySelector("#login-form").addEventListener("submit", function (event) {
    event.preventDefault(); var form = event.currentTarget; if (!form.reportValidity()) return; setBusy(form, true);
    request("/api/v1/auth/login", { method: "POST", auth: false, body: { email: document.querySelector("#login-email").value.trim(), password: document.querySelector("#login-password").value } })
      .then(acceptSession).catch(function (error) { showMessage(error.message, error.status === 503 ? "warning" : "danger"); }).finally(function () { setBusy(form, false); });
  });
  document.querySelector("#register-form").addEventListener("submit", function (event) {
    event.preventDefault(); var form = event.currentTarget; if (!form.reportValidity()) return; setBusy(form, true);
    request("/api/v1/auth/register", { method: "POST", auth: false, body: { full_name: document.querySelector("#register-name").value.trim(), email: document.querySelector("#register-email").value.trim(), password: document.querySelector("#register-password").value } })
      .then(acceptSession).catch(function (error) { showMessage(error.message, error.status === 503 ? "warning" : "danger"); }).finally(function () { setBusy(form, false); });
  });
  profile.addEventListener("submit", function (event) {
    event.preventDefault(); if (!profile.reportValidity()) return;
    request("/api/v1/users/me", { method: "PATCH", body: { full_name: document.querySelector("#profile-name").value.trim(), phone: document.querySelector("#profile-phone").value.trim() || null } })
      .then(function (user) { renderProfile(user); showMessage("Profile saved.", "success"); }).catch(function (error) { showMessage(error.message, "danger"); });
  });
  document.querySelector("#signout-button").addEventListener("click", function () { clearToken(); profile.hidden = true; forms.hidden = false; document.querySelector(".cb-auth-tabs").hidden = false; document.querySelector("#login-password").value = ""; state.innerHTML = '<i class="bi bi-shield-lock me-2"></i>Signed out'; showMessage("You have signed out.", "info"); });

  function onGoogleCredential(response) {
    request("/api/v1/auth/google", { method: "POST", auth: false, body: { credential: response.credential } }).then(acceptSession).catch(function (error) { showMessage(error.message, "danger"); });
  }
  function configureGoogle(clientId) {
    var slot = document.querySelector("#google-signin");
    if (!clientId) {
      slot.innerHTML = '<div class="cb-google-pending">Google sign-in is not configured yet.</div>';
      return;
    }
    function renderGoogleButton() {
      if (!root.google || !root.google.accounts || !root.google.accounts.id) return;
      root.google.accounts.id.initialize({ client_id: clientId, callback: onGoogleCredential });
      root.google.accounts.id.renderButton(slot, { theme: "outline", size: "large", shape: "rectangular", text: "continue_with", locale: "en", width: Math.min(340, slot.clientWidth || 340) });
    }
    if (root.google && root.google.accounts && root.google.accounts.id) { renderGoogleButton(); return; }
    var script = document.createElement("script"); script.src = "https://accounts.google.com/gsi/client?hl=en"; script.async = true; script.defer = true;
    script.onload = renderGoogleButton;
    script.onerror = function () { slot.innerHTML = '<div class="cb-google-pending">Google sign-in could not be loaded. Try email instead.</div>'; };
    document.head.appendChild(script);
  }

  request("/api/v1/auth/config", { auth: false }).then(function (data) {
    setServiceState("Ready", true);
    configureGoogle(config.googleClientId || data.google_client_id);
  }).catch(function () {
    setServiceState("Service unavailable", false);
    showMessage("Can't connect right now. Please try again in a moment.", "warning");
    configureGoogle(config.googleClientId);
  });
  if (token()) request("/api/v1/users/me").then(renderProfile).catch(function () { clearToken(); setServiceState("Please sign in to continue", false); });
  else setServiceState("Secure sign-in", true);
})(window);
