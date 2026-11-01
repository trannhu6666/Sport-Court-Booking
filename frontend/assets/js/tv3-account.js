(function () {
  "use strict";
  var state = document.querySelector("#auth-bridge-state");
  if (!state) return;
  var bridgeReady = Boolean(window.TV1_AUTH && typeof window.TV1_AUTH.getAccessToken === "function");
  state.innerHTML = bridgeReady
    ? '<i class="bi bi-shield-check me-2"></i>Authentication adapter available'
    : '<i class="bi bi-hourglass-split me-2"></i>Authentication integration pending';
})();
