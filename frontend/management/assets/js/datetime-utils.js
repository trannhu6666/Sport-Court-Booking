(function (root) {
  "use strict";

  var zone = "Asia/Ho_Chi_Minh";

  function parts(date, includeTime) {
    var options = { timeZone: zone, day: "2-digit", month: "2-digit", year: "numeric" };
    if (includeTime) Object.assign(options, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    return new Intl.DateTimeFormat("en-GB", options).format(date);
  }

  function validDate(year, month, day) {
    var date = new Date(Date.UTC(year, month - 1, day));
    return date.getUTCFullYear() === year && date.getUTCMonth() + 1 === month && date.getUTCDate() === day;
  }

  function formatBusinessDate(value) {
    var text = String(value || "").trim();
    var match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
    if (match && validDate(Number(match[1]), Number(match[2]), Number(match[3]))) return match[3] + "/" + match[2] + "/" + match[1];
    if (/^\d{4}-\d{2}-\d{2}[T ]/.test(text)) {
      // Naive schedule datetimes are HCMC wall-clock values, not UTC instants.
      if (!hasZone(text)) return text.slice(8, 10) + "/" + text.slice(5, 7) + "/" + text.slice(0, 4);
      var instant = parseInstant(text);
      return instant ? parts(instant, false) : "";
    }
    return "";
  }

  function hasZone(text) {
    return /(?:Z|[+-]\d{2}:?\d{2})$/i.test(text);
  }

  function parseInstant(value) {
    var text = String(value || "").trim();
    if (!text) return null;
    if (!hasZone(text)) text = text.replace(" ", "T") + "Z";
    var millis = Date.parse(text);
    return Number.isFinite(millis) ? new Date(millis) : null;
  }

  function formatInstant(value) {
    var date = parseInstant(value);
    return date ? parts(date, true) : "";
  }

  function formatBusinessTime(value) {
    var text = String(value || "").trim();
    var clock = /(?:T|\s)(\d{2}:\d{2})(?::\d{2}(?:\.\d+)?)?/.exec(text);
    if (!clock && /^\d{2}:\d{2}(?::\d{2})?$/.test(text)) return text.slice(0, 5);
    if (!clock) return "";
    if (!hasZone(text)) return clock[1];
    var instant = parseInstant(text);
    return instant ? new Intl.DateTimeFormat("en-GB", { timeZone: zone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(instant) : "";
  }

  root.ManagementDateTime = {
    formatBusinessDate: formatBusinessDate,
    formatBusinessTime: formatBusinessTime,
    formatInstant: formatInstant,
    parseInstantMilliseconds: function (value) { var date = parseInstant(value); return date ? date.getTime() : NaN; }
  };
})(typeof window === "undefined" ? globalThis : window);
