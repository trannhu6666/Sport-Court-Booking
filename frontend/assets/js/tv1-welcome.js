(function (root) {
  "use strict";
  var auth = root.TV1_AUTH;
  var nav = document.querySelector("#welcome-nav");
  if (!auth || !nav) return;

  function renderGuest() {
    nav.innerHTML = '<a class="cb-welcome-nav-link" href="sign-in.html">Sign in</a>' +
      '<a class="cb-welcome-nav-register" href="sign-in.html?mode=register">Register</a>';
    document.querySelectorAll("[data-guest-link]").forEach(function (link) { link.hidden = false; });
    document.querySelectorAll("[data-authenticated-link], [data-authenticated-only]").forEach(function (link) { link.hidden = true; });
  }

  function renderSignedIn() {
    nav.innerHTML = '<a class="cb-welcome-nav-link" href="find-courts.html">Find courts</a>' +
      '<a class="cb-welcome-nav-link" href="my-bookings.html">My bookings</a>' +
      '<a class="cb-welcome-nav-link" href="account.html">Account</a>' +
      '<button class="cb-welcome-nav-signout" type="button" data-tv1-signout>Sign out</button>';
    document.querySelectorAll("[data-guest-link]").forEach(function (link) { link.hidden = true; });
    document.querySelectorAll("[data-authenticated-link], [data-authenticated-only]").forEach(function (link) { link.hidden = false; });
  }

  nav.addEventListener("click", function (event) {
    if (!event.target.closest("[data-tv1-signout]")) return;
    auth.clearSession();
    renderGuest();
  });

  if (!auth.hasAccessToken() && auth.hasExpiredSession()) root.location.replace("sign-in.html");
  else if (auth.hasAccessToken()) auth.getCurrentUser().then(function (user) { user ? renderSignedIn() : renderGuest(); }).catch(renderGuest);
  else renderGuest();
})(window);
