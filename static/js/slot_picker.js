// Calendar picker for booking or changing a lesson. Fetches free start times,
// shows them as events, and puts the chosen one into the form's hidden `start`.
const DAY = { weekday: "long", day: "numeric", month: "long" };
const TIME = { hour: "numeric", minute: "2-digit" };

const LAYOUTS = {
  phone: { initialView: "listWeek", headerToolbar: { left: "prev,next", center: "title", right: "" } },
  wide: { initialView: "timeGridWeek", headerToolbar: { left: "prev,next today", center: "title", right: "" } },
};

function toEvents(slots, minutes) {
  return slots.map((iso, i) => {
    const start = new Date(iso);
    return { id: String(i), start, end: new Date(start.getTime() + minutes * 60000), title: "Available", className: "slot-event" };
  });
}

// Show only the hours that have free times (in the visitor's own time zone).
function hourRange(events) {
  const hours = events.flatMap((e) => [e.start.getHours(), e.end.getHours() + (e.end.getMinutes() ? 1 : 0)]);
  const pad = (h) => String(Math.max(0, Math.min(24, h))).padStart(2, "0") + ":00";
  return { slotMinTime: pad(Math.min(...hours)), slotMaxTime: pad(Math.max(...hours)) };
}

function describe(event) {
  const day = event.start.toLocaleDateString(undefined, DAY);
  return `${day}, ${event.start.toLocaleTimeString(undefined, TIME)}–${event.end.toLocaleTimeString(undefined, TIME)}`;
}

export function initPicker(mountCalendar, root) {
  const form = root.querySelector("form");
  if (form.elements.time_zone) form.elements.time_zone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  const status = root.querySelector("[data-picker-status]");
  let calendar = null, chosen = null;

  function choose(event) {
    if (chosen) chosen.setProp("className", "slot-event");
    event.setProp("className", "slot-event is-chosen");
    chosen = event;
    form.elements.start.value = event.start.toISOString();
    root.querySelector("[data-chosen]").textContent = describe(event);
    root.querySelector("[data-confirm]").hidden = false;
    form.querySelector("button[type=submit]").disabled = false;
  }

  function show(events) {
    calendar = mountCalendar(root.querySelector("[data-picker-calendar]"), {
      events, initialDate: events[0].start, ...hourRange(events),
      noEventsText: "No free times this week. Try the next week.",
      eventClick: (info) => { info.jsEvent.preventDefault(); choose(info.event); },
    }, LAYOUTS);
  }

  api.get(root.dataset.slotsUrl)
    .then((data) => {
      const events = toEvents(data.slots, data.minutes);
      status.textContent = events.length ? "" : "There are no free times right now. Please check back soon.";
      if (events.length) show(events);
    })
    .catch(() => { status.textContent = "Couldn't load the available times. Please reload the page."; });
}
