// FullCalendar (MIT, standard plugins only) set up the way the site uses it.
// Phones get a list or day view; wider screens get the week grid.
import { Calendar } from "fullcalendar";
import dayGridPlugin from "fullcalendar/daygrid";
import timeGridPlugin from "fullcalendar/timegrid";
import listPlugin from "fullcalendar/list";
import interactionPlugin from "fullcalendar/interaction";
import classicTheme from "fullcalendar/themes/classic";
import "fullcalendar/skeleton.css";
import "fullcalendar/themes/classic/theme.css";
import "fullcalendar/themes/classic/palette.css";

export const PHONE = window.matchMedia("(max-width: 719px)");

const BASE = {
  plugins: [dayGridPlugin, timeGridPlugin, listPlugin, interactionPlugin, classicTheme],
  height: "auto",
  firstDay: 1,
  nowIndicator: true,
  allDaySlot: false,
  expandRows: true,
  eventTimeFormat: { hour: "numeric", minute: "2-digit" },
  // Hour labels down the side of the week grid: "7am", "7:30am" (FullCalendar 7's name; was slotLabelFormat).
  slotHeaderFormat: { hour: "numeric", minute: "2-digit", omitZeroMinute: true, meridiem: "short" },
};

// layouts: { phone: {initialView, headerToolbar}, wide: {...} }
function layoutFor(layouts) {
  return PHONE.matches ? layouts.phone : layouts.wide;
}

export function mountCalendar(el, options, layouts) {
  const layout = layoutFor(layouts);
  const calendar = new Calendar(el, { ...BASE, ...options, ...layout });
  calendar.render();
  PHONE.addEventListener("change", () => {
    const next = layoutFor(layouts);
    calendar.setOption("headerToolbar", next.headerToolbar);
    calendar.changeView(next.initialView);
  });
  return calendar;
}
