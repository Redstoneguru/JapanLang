// Date helpers for the booking picker: group free start times into weeks (Monday first)
// and days, in the visitor's own time zone. Tested with Node
// (accounts/tests/js/slot_weeks.test.js); the browser gets them as window.slotWeeks.
(function (root) {
  function startOfDay(date) {
    const day = new Date(date);
    day.setHours(0, 0, 0, 0);
    return day;
  }

  // setDate, not milliseconds, so a daylight-saving change can't shift the day.
  function addDays(date, days) {
    const next = new Date(date);
    next.setDate(next.getDate() + days);
    return next;
  }

  function weekStart(date) {
    const day = startOfDay(date);
    return addDays(day, -((day.getDay() + 6) % 7));
  }

  function sameDay(a, b) {
    return a.toDateString() === b.toDateString();
  }

  // The Mondays of every week that has at least one free time, earliest first.
  function weeksWithSlots(slots) {
    const times = new Set(slots.map((slot) => weekStart(slot).getTime()));
    return [...times].sort((a, b) => a - b).map((t) => new Date(t));
  }

  // The 7 days of the week starting on `monday`, each with its free times in order.
  function weekDays(monday, slots) {
    const sorted = [...slots].sort((a, b) => a - b);
    return Array.from({ length: 7 }, (_, i) => {
      const day = addDays(monday, i);
      return { day, slots: sorted.filter((slot) => sameDay(slot, day)) };
    });
  }

  const slotWeeks = { startOfDay, addDays, weekStart, sameDay, weeksWithSlots, weekDays };
  if (typeof module !== "undefined" && module.exports) module.exports = slotWeeks;
  else root.slotWeeks = slotWeeks;
})(this);
