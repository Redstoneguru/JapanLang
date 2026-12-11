// Show lesson times in the visitor's own time zone, or for the tutor in the zone
// from their booking settings (<body data-show-zone>), so travelling doesn't change them.
// <time data-local datetime="ISO" [data-end="ISO"] [data-style="date|time"]>server fallback</time>
(function () {
  const DATE = { weekday: "short", day: "numeric", month: "short" };
  const TIME = { hour: "numeric", minute: "2-digit" };
  const fixedZone = () => document.body.dataset.showZone || undefined;
  const fmt = (iso, opts) => new Date(iso).toLocaleString(undefined, { ...opts, timeZone: fixedZone() });

  function label(el) {
    const start = el.getAttribute("datetime");
    if (el.dataset.style === "time") return fmt(start, TIME);
    const text = `${fmt(start, DATE)}, ${fmt(start, TIME)}`;
    return el.dataset.end ? `${text}–${fmt(el.dataset.end, TIME)}` : text;
  }

  function zoneName() {
    try { return fixedZone() || Intl.DateTimeFormat().resolvedOptions().timeZone; } catch (e) { return ""; }
  }

  function render(root) {
    root.querySelectorAll("time[data-local]").forEach((el) => { el.textContent = label(el); });
    root.querySelectorAll("[data-tz-name]").forEach((el) => { el.textContent = zoneName(); });
  }

  window.localTimes = render;
  document.addEventListener("DOMContentLoaded", () => render(document));
})();
