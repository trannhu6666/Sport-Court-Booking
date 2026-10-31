(function () {
  "use strict";
  var buttons = Array.prototype.slice.call(document.querySelectorAll("[data-preview-role]"));
  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      var role = button.dataset.previewRole === "ADMIN" ? "ADMIN" : "OWNER";
      window.MANAGEMENT_PREVIEW_ROLE = role;
      buttons.forEach(function (item) { item.setAttribute("aria-pressed", String(item === button)); });
      window.dispatchEvent(new CustomEvent("management:preview-role-change", { detail: { role: role } }));
    });
  });
})();
