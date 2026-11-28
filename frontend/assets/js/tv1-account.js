(function (root) {
  "use strict";
  var auth = root.TV1_AUTH;
  var loading = document.querySelector("#account-loading");
  var signedOut = document.querySelector("#account-signed-out");
  var profileView = document.querySelector("#account-profile-view");
  var profileForm = document.querySelector("#account-profile-form");
  var error = document.querySelector("#account-error");
  var message = document.querySelector("#account-message");
  if (!loading || !profileView || !profileForm) return;

  function showSignedOut() {
    loading.hidden = true;
    profileView.hidden = true;
    signedOut.hidden = false;
  }
  function showError(text) {
    loading.hidden = true;
    error.textContent = text;
    error.hidden = false;
  }
  function render(user) {
    if (!user) return showSignedOut();
    loading.hidden = true;
    signedOut.hidden = true;
    profileView.hidden = false;
    document.querySelector("#profile-email").textContent = user.email || "";
    document.querySelector("#profile-summary-name").textContent = user.full_name || "CourtBook member";
    document.querySelector("#profile-role").textContent = user.role === "OWNER" ? "Court owner account" : user.role === "ADMIN" ? "Administrator account" : "Customer account";
    document.querySelector("#profile-status").textContent = user.is_active ? "Active" : "Inactive";
    document.querySelector("#profile-verified").textContent = user.email_verified ? "Verified" : "Not verified";
    var createdAt = user.created_at ? new Date(user.created_at) : null;
    document.querySelector("#profile-created").textContent = createdAt && !Number.isNaN(createdAt.getTime()) ? createdAt.toLocaleDateString(undefined, { year: "numeric", month: "long", day: "numeric" }) : "—";
    document.querySelector("#profile-name").value = user.full_name || "";
    document.querySelector("#profile-phone").value = user.phone || "";
  }

  if (auth && !auth.hasAccessToken() && auth.hasExpiredSession()) {
    root.location.replace("sign-in.html");
    return;
  }
  if (!auth || !auth.hasAccessToken()) {
    showSignedOut();
    return;
  }
  auth.getCurrentUser().then(render).catch(function (e) {
    if (e.status === 401) showSignedOut();
    else showError(e.message || "We couldn't load your account. Please try again.");
  });

  profileForm.addEventListener("submit", function (event) {
    event.preventDefault();
    if (!profileForm.reportValidity()) return;
    var submit = profileForm.querySelector('[type="submit"]');
    submit.disabled = true;
    auth.updateCurrentUser({ full_name: document.querySelector("#profile-name").value.trim(), phone: document.querySelector("#profile-phone").value.trim() || null }).then(function (user) {
      render(user);
      message.textContent = "Your profile has been updated.";
      message.className = "account-form-message";
      message.hidden = false;
    }).catch(function (e) {
      message.textContent = e.message || "We couldn't save your profile.";
      message.className = "account-form-message is-error";
      message.hidden = false;
    }).finally(function () { submit.disabled = false; });
  });

  document.querySelector("#account-signout").addEventListener("click", function () {
    auth.clearSession();
    root.location.assign("sign-in.html");
  });
})(window);
