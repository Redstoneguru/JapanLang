// Calendar picker for booking or changing a lesson. Fetches free start times and shows
// them as events. Clicking one opens a window (<dialog>) with the chosen time and the
// booking form, right where the person is looking.
const DAY = { weekday: "long", day: "numeric", month: "long" };
const TIME = { hour: "numeric", minute: "2-digit" };
const MINUTE = 60000;

const LAYOUTS = {
  phone: { initialView: "listWeek", headerToolbar: { left: "prev,next", center: "title", right: "" } },
  wide: { initialView: "timeGridWeek", headerToolbar: { left: "prev,next today", center: "title", right: "" } },
};

function toEvents(slots, minutes) {
  return slots.map((iso, i) => {
    const start = new Date(iso);
    return { id: String(i), start, end: new Date(start.getTime() + minutes * MINUTE), title: "Available", className: "slot-event" };
  });
}

// Show only the hours that have free times (in the visitor's own time zone).
function hourRange(events) {
  const hours = events.flatMap((e) => [e.start.getHours(), e.end.getHours() + (e.end.getMinutes() ? 1 : 0)]);
  const pad = (h) => String(Math.max(0, Math.min(24, h))).padStart(2, "0") + ":00";
  return { slotMinTime: pad(Math.min(...hours)), slotMaxTime: pad(Math.max(...hours)) };
}

function describe(start, end) {
  const day = start.toLocaleDateString(undefined, DAY);
  return `${day}, ${start.toLocaleTimeString(undefined, TIME)}–${end.toLocaleTimeString(undefined, TIME)}`;
}

// The booking window: shows a chosen time with the form, closes on × / "Pick a different
// time" / Esc / a click outside it.
function bookingDialog(root) {
  const dialog = root.querySelector("[data-picker-dialog]");
  const form = dialog.querySelector("form");
  const minutes = Number(root.dataset.minutes);
  dialog.querySelectorAll("[data-close]").forEach((b) => b.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  function open(start, { keepErrors = false } = {}) {
    form.elements.start.value = start.toISOString();
    dialog.querySelector("[data-chosen]").textContent = describe(start, new Date(start.getTime() + minutes * MINUTE));
    if (!keepErrors) dialog.querySelector("[data-booking-errors]").replaceChildren();
    dialog.showModal();
  }
  return { form, open };
}

// After a refused booking the page comes back with errors: reopen the window on the same time.
function reopenAfterErrors(root, booking) {
  const start = booking.form.elements.start.value;
  if (root.hasAttribute("data-reopen") && start) booking.open(new Date(start), { keepErrors: true });
}

export function initPicker(mountCalendar, root) {
  const booking = bookingDialog(root);
  if (booking.form.elements.time_zone) booking.form.elements.time_zone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  const status = root.querySelector("[data-picker-status]");
  reopenAfterErrors(root, booking);
  api.get(root.dataset.slotsUrl)
    .then((data) => showSlots(mountCalendar, root, booking, status, toEvents(data.slots, data.minutes)))
    .catch(() => { status.textContent = "Couldn't load the available times. Please reload the page."; });
}

function showSlots(mountCalendar, root, booking, status, events) {
  status.textContent = events.length ? "" : "There are no free times right now. Please check back soon.";
  if (!events.length) return;
  let chosen = null;
  const choose = (event) => {
    if (chosen) chosen.setProp("className", "slot-event");
    event.setProp("className", "slot-event is-chosen");
    chosen = event;
    booking.open(event.start);
  };
  mountCalendar(root.querySelector("[data-picker-calendar]"), {
    events, initialDate: events[0].start, ...hourRange(events),
    noEventsText: "No free times this week. Try the next week.",
    eventClick: (info) => { info.jsEvent.preventDefault(); choose(info.event); },
  }, LAYOUTS);
}
