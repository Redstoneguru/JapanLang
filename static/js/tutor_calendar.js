// The tutor's full calendar: lessons (drag to move), open hours and time off.
const LAYOUTS = {
  phone: {
    initialView: "listWeek",
    headerToolbar: { left: "prev,next", center: "title", right: "timeGridDay,listWeek" },
  },
  wide: {
    initialView: "timeGridWeek",
    headerToolbar: { left: "prev,next today", center: "title", right: "dayGridMonth,timeGridWeek,listWeek" },
  },
};

// A notice at the bottom of the screen; it fades after a while (errors stay longer).
let hideTimer = null;
function notify(el, text, isError) {
  el.textContent = text;
  el.className = "calendar-status" + (isError ? " is-error" : "");
  el.hidden = !text;
  clearTimeout(hideTimer);
  hideTimer = setTimeout(() => { el.hidden = true; }, isError ? 10000 : 5000);
}

// "Move Aiko's lesson to Thu 4 Mar, 10:00? They'll be emailed the new time."
export function moveQuestion(event, timeZone) {
  const when = event.start.toLocaleString(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", timeZone,
  });
  return `Move ${event.title} to ${when}? They'll be emailed the new time.`;
}

// Lessons can't be dragged into the past, or out of it.
export function canDrop(dropInfo, draggedEvent, now = new Date()) {
  return dropInfo.start > now && draggedEvent.end > now;
}

export function initTutorCalendar(mountCalendar, root) {
  const status = root.querySelector("[data-calendar-status]");
  const { eventsUrl, newUrl, moveUrl, slotMin, slotMax, timeZone } = root.dataset;

  async function move(info) {
    if (!window.confirm(moveQuestion(info.event, timeZone))) {
      info.revert();
      return;
    }
    try {
      await api.post(moveUrl.replace("0", info.event.id), { start: info.event.start.toISOString() });
      notify(status, `Moved ${info.event.title}. They've been emailed the new time.`, false);
    } catch (e) {
      info.revert();
      notify(status, e.message, true);
    }
  }

  mountCalendar(root.querySelector("[data-calendar]"), {
    events: { url: eventsUrl }, timeZone,
    slotMinTime: slotMin, slotMaxTime: slotMax,
    editable: true, eventDurationEditable: false, selectable: true, selectMirror: true,
    eventMinHeight: 24, // a 15-minute trial stays readable
    todayText: "Today", monthText: "Month", weekTextLong: "Week", dayText: "Day", listText: "List",
    noEventsText: "No lessons this week.",
    select: (info) => { window.location = `${newUrl}?start=${encodeURIComponent(info.start.toISOString())}`; },
    eventDrop: move,
    eventAllow: (dropInfo, draggedEvent) => canDrop(dropInfo, draggedEvent),
  }, LAYOUTS);
}
