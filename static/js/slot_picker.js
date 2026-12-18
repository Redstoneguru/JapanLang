// Picker for booking or changing a lesson. Fetches free start times and shows them as
// big time buttons, one column per day, a week at a time (weeks with no free times are
// skipped). Clicking a time opens a window (<dialog>) with the booking form.
// Needs window.slotWeeks (static/js/slot_weeks.js) and window.api.
const DAY = { weekday: "long", day: "numeric", month: "long" };
const WEEKDAY = { weekday: "short" };
const DATE = { day: "numeric", month: "short" };
const TIME = { hour: "numeric", minute: "2-digit" };
const MINUTE = 60000;
const W = window.slotWeeks;

const time = (date) => date.toLocaleTimeString(undefined, TIME);
const day = (date, format) => date.toLocaleDateString(undefined, format);

function describe(start, end) {
  return `${day(start, DAY)}, ${time(start)}–${time(end)}`;
}

function weekTitle(monday) {
  return `${day(monday, DATE)} – ${day(W.addDays(monday, 6), DATE)}`;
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

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

// What a screen reader says for a time button: the day too, not just "11:00 AM".
export function slotLabel(slot) {
  return `${day(slot, DAY)}, ${time(slot)}`;
}

function timeButton(slot, picker) {
  const button = el("button", "slot-btn", time(slot));
  button.type = "button";
  button.setAttribute("aria-label", slotLabel(slot));
  button.dataset.start = slot.toISOString();
  button.classList.toggle("is-chosen", picker.chosen?.getTime() === slot.getTime());
  button.addEventListener("click", () => picker.choose(slot));
  return button;
}

function dayColumn({ day: date, slots }, picker) {
  const column = el("div", "slot-day" + (slots.length ? "" : " is-empty"));
  if (W.sameDay(date, new Date())) column.classList.add("is-today");
  const head = el("h3", "slot-day-head");
  head.append(el("span", "slot-weekday", day(date, WEEKDAY)), el("span", "slot-date", day(date, DATE)));
  const times = el("div", "slot-times");
  times.append(...(slots.length ? slots.map((s) => timeButton(s, picker)) : [el("span", "slot-none", "No times")]));
  column.append(head, times);
  return column;
}

function render(picker) {
  const { root, weeks, index, slots } = picker;
  const monday = weeks[index];
  root.querySelector("[data-week-title]").textContent = weekTitle(monday);
  root.querySelector("[data-week-prev]").disabled = index === 0;
  root.querySelector("[data-week-next]").disabled = index === weeks.length - 1;
  root.querySelector("[data-days]").replaceChildren(...W.weekDays(monday, slots).map((d) => dayColumn(d, picker)));
}

function showSoonest(picker) {
  const button = picker.root.querySelector("[data-soonest]");
  const soonest = picker.slots[0];
  button.querySelector("b").textContent = `${day(soonest, DAY)}, ${time(soonest)}`;
  button.addEventListener("click", () => picker.choose(soonest));
}

function wireWeekButtons(picker) {
  const move = (step) => { picker.index += step; render(picker); };
  picker.root.querySelector("[data-week-prev]").addEventListener("click", () => move(-1));
  picker.root.querySelector("[data-week-next]").addEventListener("click", () => move(1));
}

function makePicker(root, booking, slots) {
  const picker = { root, slots, weeks: W.weeksWithSlots(slots), index: 0, chosen: null };
  picker.choose = (slot) => {
    picker.chosen = slot;
    picker.index = picker.weeks.findIndex((w) => w.getTime() === W.weekStart(slot).getTime());
    render(picker);
    booking.open(slot);
  };
  return picker;
}

function showNoTimes(root, status) {
  status.textContent = "There are no free times right now. Please check back soon.";
  const fallback = root.querySelector("[data-no-times]");
  if (fallback) fallback.hidden = false;
}

function showSlots(root, booking, status, slots) {
  if (!slots.length) return showNoTimes(root, status);
  status.textContent = "";
  const picker = makePicker(root, booking, slots);
  root.querySelector("[data-slot-picker]").hidden = false;
  showSoonest(picker);
  wireWeekButtons(picker);
  render(picker);
}

export function initPicker(root) {
  const booking = bookingDialog(root);
  if (booking.form.elements.time_zone) booking.form.elements.time_zone.value = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
  const status = root.querySelector("[data-picker-status]");
  reopenAfterErrors(root, booking);
  api.get(root.dataset.slotsUrl)
    .then((data) => showSlots(root, booking, status, data.slots.map((iso) => new Date(iso)).sort((a, b) => a - b)))
    .catch(() => { status.textContent = "Couldn't load the available times. Please reload the page."; });
}
