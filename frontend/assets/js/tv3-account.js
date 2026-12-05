(function () {
  "use strict";
  var state = document.querySelector("#auth-bridge-state");
  if (!state) return;
  var bridgeReady = Boolean(window.AUTH && typeof window.AUTH.getAccessToken === "function");
  state.innerHTML = bridgeReady
    ? '<i class="bi bi-shield-check me-2"></i>Authentication adapter available'
    : '<i class="bi bi-hourglass-split me-2"></i>Authentication integration pending';
})();
