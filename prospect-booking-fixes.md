# Prospect booking fixes

A review of the free-trial booking system for prospective students (on `feature/lesson-calendar`): what it does today, and what to improve, most important first.

> **Status (11 Dec 2026): all of these are built on `feature/lesson-calendar`** (not yet committed). For #3, the default is unchanged ("on any hour"); choose **Trial times: packed into the last hour of each open-hours block** in Open hours & settings to use it. For #1, email confirmation is always on; the "approve trials myself" alternative wasn't built. For #10, a weekly cap was built but not separate trial-only hours. Every email can be read at **Prospects → Preview emails**.

## What it does today

### Booking (`/book/`, linked from the login page)
- A visitor picks a time from the tutor's open hours and enters their name and email, plus an optional message. There's no account and no approval step, so the booking is confirmed straight away.
- Trials follow the Booking rules: 15 minutes, starting on the hour, at least 24 hours' notice, up to 28 days ahead.
- Their browser's time zone is saved with the booking.
- A logged-in student who opens `/book/` is sent to the normal lesson booking page instead.

### Protection
- Each email can have one upcoming trial at a time.
- Each address is limited to 5 bookings an hour; the count is kept in Redis, so it applies across both app copies.
- A hidden "website" field catches bots.
- Two people grabbing the same time are handled one after the other (`booking_lock()`), and the second is told the time was just taken.

### After booking
- The prospect gets an email in their own time zone with the meeting link, a calendar file (`.ics`) and a private link (`/book/<token>/`).
- From that link they can join, change the time or cancel, up to 24 hours before. After that the page says it's too late to change online.
- The tutor gets an email showing the prospect's time and the tutor's own.
- Everyone gets the day-before reminder (`send_lesson_reminders`).

### Tutor's side
- Trials show on the calendar as "Name · trial".
- The lesson page shows their email, their message, their local time and a **Create a student account for them** button.
- That button prefills a username from their name, plus their email. On save, their trial moves onto the new student account (`convert_prospect`).
- Prospects are otherwise only visible in the Django admin.

## Fixes and improvements

### 1. Anyone can book with any email
The address is never checked, so someone could fill the open hours with fake trials, or book in another person's name.

**Fix:** hold the time for about 30 minutes until the prospect clicks a confirmation link in the email; unconfirmed holds are released. Alternatively, add an "approve trials myself" setting.

### 2. Unlimited trials over time
Only *upcoming* trials are limited (`_require_no_other_trial`), so someone can book a new free trial after each one ends. An existing student could also log out and book one with their email.

**Fix:** refuse emails that already had a trial or belong to a student account, with a setting if repeats should be allowed.

### 3. A 15-minute trial blocks most of an hour
Lessons can only start on the hour, so a 10:00–10:15 trial leaves 10:15–11:00 unusable.

**Options:**
- Let trials start at :00 and :30.
- Offer trials only in the last hour of each open block.
- Accept the lost time, since trials are rare.

### 4. Duplicate prospect records
`book_trial` creates a new `Prospect` for every booking, even for the same email (for example, cancel and rebook). Converting someone only moves the trials from that one booking onto their account.

**Fix:** reuse the prospect for the same email (case-insensitive), and convert all their trials.

### 5. The time zone is lost on conversion
When the student account is created, the prospect's `time_zone` isn't copied to it. The new student then starts with the server's 4am study day until they log in.

**Fix:** copy `prospect.time_zone` to the new student in `convert_prospect`. This is a one-line change.

### 6. No place to follow up on prospects
The calendar shows only upcoming trials, and once a trial is over there's no list of who to follow up with.

**Fix:** add a **Prospects** page for the tutor. It would list:
- upcoming trials
- past trials needing a decision
- a status (attended, no-show, became a student, not a fit)
- private notes

### 7. Little information before the call
A free-text message is all the tutor gets.

**Fix:** add optional questions to the booking form: current level, goals, preferred lesson days and times, how they found the site.

### 8. Nothing happens after the trial
**Fix:** send a follow-up email a few hours after the trial, either a thank-you with next steps or an invitation link (see #9).

### 9. Clumsy account handover
Today the tutor chooses a password and passes it on themselves.

**Fix:** send an invitation email where the new student sets their own password, with their trial and time zone already attached.

### 10. Smaller items
- A setting to cap trials per week, or to set trial-only hours.
- A privacy note on the booking form, and deleting prospects who never became students after some months. This matters for bookings from the EU.
- A "Cancel your trial?" confirmation step on the manage page.
- A shorter reminder 1 hour before the trial, to cut no-shows.

## Suggested order

1. **Quick fixes:** #5, #4 and #2. They're small and close real gaps.
2. **Biggest protection:** #1, email confirmation.
3. **Biggest day-to-day help:** #6 and #9 together, a Prospects page plus invitation emails. That makes taking someone from trial to student nearly hands-off.
4. The rest as needed.
