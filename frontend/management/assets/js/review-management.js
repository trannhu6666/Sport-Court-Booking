(function () {
  "use strict";
  var activeRoute = "", reviews = [], loading = false, errorMessage = "", filter = "ALL", pending = false;
  function esc(value) { return String(value == null ? "" : value).replace(/[&<>"']/g, function (c) { return { "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" }[c]; }); }
  function isAdmin() { return activeRoute === "admin-reviews"; }
  function endpoint() { return isAdmin() ? "/api/v1/admin/reviews" : "/api/v1/owner/reviews"; }
  function dateLabel(value) { if (!value) return "—"; var d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString("vi-VN"); }
  function statusLabel(value) { return ({ VISIBLE:"Visible", HIDDEN:"Hidden", REPORTED:"Reported" })[value] || value || "Unknown"; }
  function renderCard(r) {
    var stars = Math.max(0, Math.min(5, Number(r.rating) || 0)), actions = "";
    if (isAdmin()) actions = '<div class="review-actions">' + (r.status === "HIDDEN" ?
      '<button class="btn btn-sm btn-outline-success" data-review-moderate="VISIBLE" data-review-id="' + esc(r.id) + '">Show review</button>' :
      '<button class="btn btn-sm btn-outline-danger" data-review-moderate="HIDDEN" data-review-id="' + esc(r.id) + '">Hide review</button>') +
      '<button class="btn btn-sm btn-danger" data-review-delete="' + esc(r.id) + '"><i class="bi bi-trash me-1"></i>Delete review</button></div>';
    else if (r.status !== "HIDDEN") actions = '<div class="review-actions"><button class="btn btn-sm btn-outline-success" data-review-reply="' + esc(r.id) + '">' +
      (r.owner_reply ? "Edit reply" : "Reply") + '</button><button class="btn btn-sm btn-outline-danger" data-review-report="' + esc(r.id) + '">Report</button></div>' +
      '<form class="review-reply-form" data-review-reply-form="' + esc(r.id) + '" hidden><label class="form-label" for="review-reply-' + esc(r.id) + '">Your response</label><textarea class="form-control" id="review-reply-' + esc(r.id) + '" name="owner_reply" maxlength="500" rows="3" required>' + esc(r.owner_reply || "") + '</textarea><div class="review-actions"><button class="btn btn-sm btn-success" type="submit">Save response</button><button class="btn btn-sm btn-outline-secondary" type="button" data-review-reply-cancel>Cancel</button></div></form>';
    return '<article class="review-card"><div class="review-card-top"><div><div class="review-stars" aria-label="' + stars + ' out of 5 stars">' + "★".repeat(stars) + '<span>' + "☆".repeat(5-stars) + '</span></div><strong>' +
      esc(r.customer_name || ("Customer #" + r.customer_id)) + '</strong><small>' + esc(dateLabel(r.created_at)) + '</small></div><span class="badge-soft ' +
      (r.status === "REPORTED" ? "warning" : r.status === "HIDDEN" ? "danger" : "neutral") + '">' + esc(statusLabel(r.status)) + '</span></div><p class="review-comment">' +
      esc(r.comment) + '</p><div class="review-location"><span><i class="bi bi-building me-1"></i>' + esc(r.venue_name || ("Venue #" + r.venue_id)) +
      '</span><span><i class="bi bi-grid me-1"></i>' + esc(r.court_name || ("Court #" + r.court_id)) + '</span></div>' +
      (r.venue_address ? '<div class="review-address"><i class="bi bi-geo-alt me-1"></i>' + esc(r.venue_address) + '</div>' : '<div class="review-address">Venue address unavailable</div>') +
      (r.owner_reply ? '<div class="review-owner-reply"><strong>Owner response</strong><p>' + esc(r.owner_reply) + '</p><small>' + esc(dateLabel(r.replied_at)) + '</small></div>' : "") +
      (r.report_reason ? '<div class="review-report-reason"><strong>Report reason:</strong> ' + esc(r.report_reason) + '</div>' : "") + actions + '</article>';
  }
  function paint() {
    var host = document.querySelector("[data-review-root]"); if (!host) return;
    if (loading) { host.innerHTML = '<div class="panel-card panel-body text-secondary">Loading reviews…</div>'; return; }
    if (errorMessage) { host.innerHTML = '<div class="panel-card panel-body"><p class="text-danger mb-3">' + esc(errorMessage) + '</p><button class="btn btn-outline-secondary" data-review-retry>Try again</button></div>'; return; }
    var shown = reviews.filter(function (r) { return filter === "ALL" || r.status === filter; });
    host.innerHTML = '<div class="review-toolbar"><div><strong>' + reviews.length + '</strong> reviews</div><select class="form-select" data-review-filter aria-label="Filter reviews">' +
      ["ALL","VISIBLE","REPORTED","HIDDEN"].map(function (s) { return '<option value="' + s + '" ' + (filter === s ? "selected" : "") + '>' + (s === "ALL" ? "All statuses" : statusLabel(s)) + '</option>'; }).join("") +
      '</select></div>' + (shown.length ? '<div class="review-list">' + shown.map(renderCard).join("") + '</div>' : '<div class="panel-card panel-body text-secondary">No reviews match this filter.</div>');
  }
  function load() {
    loading = true; errorMessage = ""; paint();
    return window.CourtApi.get(endpoint()).then(function (result) { reviews = Array.isArray(result) ? result : []; })
      .catch(function (e) { errorMessage = e && e.status === 403 ? "You do not have permission to view these reviews." : (e.message || "Could not load reviews."); })
      .finally(function () { loading = false; paint(); });
  }
  function mutate(path, body, method) {
    if (pending) return; pending = true;
    var request = method === "PATCH" ? window.CourtApi.patch(path, body) : window.CourtApi.post(path, body);
    request.then(load).catch(function (e) { window.alert(e.message || "The review action failed."); }).finally(function () { pending = false; });
  }
  function mount(route) {
    activeRoute = route;
    var host = document.querySelector("[data-review-root]");
    if (!host || host.dataset.bound === "true") return;
    host.dataset.bound = "true";
    host.addEventListener("change", function (e) { if (e.target.matches("[data-review-filter]")) { filter = e.target.value; paint(); } });
    host.parentElement.addEventListener("click", function (e) {
      var retry=e.target.closest("[data-review-retry]"), reply=e.target.closest("[data-review-reply]"), cancel=e.target.closest("[data-review-reply-cancel]"),
          report=e.target.closest("[data-review-report]"), moderate=e.target.closest("[data-review-moderate]"), remove=e.target.closest("[data-review-delete]");
      if (retry) load();
      else if (reply) { var form=host.querySelector('[data-review-reply-form="' + reply.dataset.reviewReply + '"]'); if (form) { form.hidden=!form.hidden; if (!form.hidden) form.querySelector("textarea").focus(); } }
      else if (cancel) { var f=cancel.closest("form"); if (f) f.hidden=true; }
      else if (report) { var reason=window.prompt("Why should this review be reported? (max 255 characters)"); if (reason && reason.trim() && reason.trim().length<=255) mutate("/api/v1/owner/reviews/"+encodeURIComponent(report.dataset.reviewReport)+"/report",{report_reason:reason.trim()}); }
      else if (moderate) { var target=moderate.dataset.reviewModerate; if (window.confirm((target==="HIDDEN"?"Hide":"Show")+" this review?")) mutate("/api/v1/admin/reviews/"+encodeURIComponent(moderate.dataset.reviewId)+"/moderate",{status:target},"PATCH"); }
      else if (remove) {
        var reviewId = remove.dataset.reviewDelete;
        var item = reviews.find(function (row) { return String(row.id) === String(reviewId); });
        var place = item ? [item.venue_name, item.venue_address, item.court_name].filter(Boolean).join(" — ") : ("Review #" + reviewId);
        if (window.confirm("Permanently delete this review?\\n\\n" + place + "\\n\\nThis action cannot be undone.")) {
          if (pending) return;
          pending = true;
          window.CourtApi.delete("/api/v1/admin/reviews/" + encodeURIComponent(reviewId)).then(load)
            .catch(function (error) { window.alert(error.message || "Could not delete review."); })
            .finally(function () { pending = false; });
        }
      }
    });
    host.addEventListener("submit", function (e) {
      var form=e.target.closest("[data-review-reply-form]"); if (!form) return; e.preventDefault();
      var value=String(new FormData(form).get("owner_reply")||"").trim(); if (!value || value.length>500) { window.alert("Response must contain 1–500 characters."); return; }
      mutate("/api/v1/owner/reviews/"+encodeURIComponent(form.dataset.reviewReplyForm)+"/reply",{owner_reply:value});
    });
    load();
  }
  function render(route) {
    activeRoute=route;
    return '<section class="review-workspace"><div class="review-page-heading"><div><p class="eyebrow">' + (isAdmin()?"Platform moderation":"Customer feedback") +
      '</p><h1>Reviews</h1><p>' + (isAdmin()?"Review customer feedback across all venues and moderate reported content.":"Read and respond to reviews for venues you own.") +
      '</p></div><button class="btn btn-outline-secondary" type="button" data-review-retry><i class="bi bi-arrow-clockwise me-1"></i>Refresh</button></div><div data-review-root></div></section>';
  }
  window.ManagementReviews={render:render,mount:mount};
})();