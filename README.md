# JapanLang: Japanese tutoring site

A website for running a Japanese tutoring business. What's built, what's left before launch and the designs on hold are in [`planning.md`](planning.md).

- **Flashcards.** Premade library decks (Hiragana, Katakana, JLPT N5 vocab, everyday phrases, numbers). Students start with Hiragana and add or remove decks from **My decks**, and can make their own decks. Library decks can only be changed by the tutor, but students can add their own private note to any card. The home screen has one **Review** button (every due card from all their decks, mixed) and one **New** button (new cards spread evenly across their decks, up to their own daily limit). Scheduling uses **FSRS** with two buttons (Forgot / Got it).
- **Study tracking.** Every flashcard rep is logged per student: rating, time to answer, and scheduler state. The tutor dashboard shows reviews, accuracy, study minutes, days studied, streaks, the cards each student struggles with most, and a per-deck breakdown. Days in the stats (the daily chart, days studied, streaks) are the student's own study days, 4am to 4am in their time zone, the same days the flashcard scheduler uses. You can export everything as CSV.
- **Shared lesson notes** (called "documents" in the code). Rich-text notes that you and a student edit at the same time, with live cursors. Each document belongs to one student, is saved automatically, and is listed by month with search, pinning and archiving.

## Stack

| Part | Choice | Why |
|---|---|---|
| Backend | **Django 6.1** | Mature, batteries-included (auth, admin, ORM, migrations), and Python, so ML models can run right next to the data. |
| API | **Django REST Framework** | JSON endpoints for the interactive parts (study sessions, deck editor, stats). The same API can later feed ML jobs or a mobile app. |
| Flashcard scheduling | **FSRS** (`fsrs` Python library, MIT) | The modern, ML-based scheduler Anki uses. It predicts when each student will forget each card. |
| Pages | Django templates + small vanilla JS | Simple and long-lived, with no separate SPA to maintain. |
| Live docs | **Tiptap** editor + **Yjs** CRDT, synced by **pycrdt-websocket** on **Django Channels** | All MIT-licensed open source. CRDTs merge simultaneous edits without conflicts. |
| Database | SQLite locally, **PostgreSQL** in production | Set by `DATABASE_URL`. |
| Realtime layer | In-memory locally, **Redis** in production | Set by `REDIS_URL`. |

## Run it locally

```bash
cd ~/JapanLang
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # set your time zone; keeps DJANGO_DEBUG=true for local work
python manage.py migrate
python manage.py seed_decks       # premade library decks (safe to re-run)
python manage.py createtutor      # your login
python manage.py runserver
```

Open http://127.0.0.1:8000 and log in. Students make their own account (the **Start free** link, or a sign-up link you email from a trial's page), confirm their email, and then you press **Make them a student** on their page under **Students**.

To try live editing, open a document in two browsers (or one normal and one private window), logged in as you and as the student.

Run the tests with `pytest` (spread over every CPU core; add `-n0` to run them in one process, e.g. to use a debugger). They use `config/test_settings.py`: in-memory SQLite, a fast password hasher, no Redis.

## Where things live

```
config/          settings, URLs, ASGI (HTTP + WebSocket routing)
accounts/        custom User model (tutor/student roles), student management
flashcards/      decks, cards, spaced-repetition scheduler (srs.py), study logic (services.py), API (api.py)
  seed/          premade deck content (edit decks.json to change or add library decks)
documents/       shared documents + the live-editing WebSocket consumer (consumers.py)
dashboard/       per-student statistics (stats.py), home pages, CSV export
scheduling/      lesson calendar and booking: free times (availability.py), booking rules (booking.py), emails, ICS feed
templates/       HTML pages
static/          CSS, page JS, and the built editor/chart bundles (static/dist)
frontend/        source for the editor, chart and calendar bundles (only needed to change them)
tests/           pytest suite, including a two-user live sync test
```

## How flashcard scheduling works

**My decks.** Every new student starts with the default deck(s): Hiragana, or any library deck you tick *is default* in the admin. Students add or remove decks from the Decks page. Removing a deck only hides it from their sessions; their progress is kept if they add it back. Decks a student makes are added automatically.

**Card notes.** Students (and you) can add a private note to any card, in any deck: from the deck's page, or under the card after flipping it while studying. Notes never change the deck itself. Other students never see them; you can read them in the Django admin (Flashcards → Card notes), as the deck page and the privacy page say.

**Home screen sessions:**

- **Review:** every card that's due, from all of My decks, shuffled together.
- **New:** new cards taken evenly from each deck in turn (round-robin, each deck in its own order), then shuffled. The total is capped by the student's **new cards per day**, shared across all decks. A card that isn't learned by the end of a New session stays in the New pile with its progress (it never goes to Review); on a later day it takes one of that day's places before any fresh card. Students change it under Settings (the ⚙ next to their name), and you can set it on their student page. The starting value for new students is `FLASHCARDS_NEW_PER_DAY` (10). 0 pauses new cards. The count resets at 4am on the student's own clock, the same study day the scheduler uses.
- **Extra practice** (on each deck's page): that deck's learned cards only. It's locked until no reviews are due anywhere. Answers are logged (they appear in your stats, marked `is_practice` in the review log and CSV), but they don't change the FSRS schedule, so cramming can't distort when cards next come due. A missed practice card comes back later in the session until they get it right.

Students answer each card with **Forgot** or **Got it** (keys `1`/`2` or `←`/`→`). Those are stored as FSRS ratings Again (1) and Good (3). The API also accepts Hard (2) and Easy (4) if you want finer grading later.

For every student and card, FSRS keeps a *stability* (days until the chance of recall falls to about 90%) and a *difficulty* (1–10). It schedules the next review for when recall is predicted to drop to `FSRS_DESIRED_RETENTION` (90% by default).

- **New card (New session):** it comes back later in the same session until it's had two **Got it**s in a row (a **Forgot** starts the count again). If the session ends first, it waits in the New pile and carries on from where it was. Then it's learned and due the **next study day**: from 4am in the student's own time zone, wherever they are (studying after midnight counts as the evening before). Their browser updates their time zone each time they log in or start studying; until it's known, `DJANGO_TIME_ZONE` is used. After that, FSRS decides every gap.
- **Review session:** no card comes back within the session. FSRS's due date decides when it's seen next.
- **Forgot on a learned card:** the card's stability drops and it's due for a re-check about 10 minutes later, i.e. in the student's next Review session.
- **Got it on a learned card:** the gap grows, by more each time the card proves stable. Difficulty can come back down, so a card that was hard early on doesn't stay on a short cycle forever.

The logic is in `flashcards/srs.py` (a thin wrapper around the library) and `flashcards/services.py`. After changing `FSRS_DESIRED_RETENTION` or `FSRS_PARAMETERS`, run `python manage.py rebuild_schedules`. It replays the whole review log so every card follows the new settings. The log itself is never changed.

## Lessons and booking

The calendar pictures come from [FullCalendar](https://fullcalendar.io) (MIT). The booking rules live in `scheduling/`.

- **You (Calendar):** a month, week or list view of every lesson, with your open hours shaded. Drag a lesson to move it, or select an empty time to book one. **Open hours & settings** sets your weekly hours, time off, weekly repeating lessons, the default meeting link and the rules: 60-minute lessons, 15-minute trials, 24 hours' notice, 28 days ahead, and an optional break between lessons. You can book outside your open hours or at short notice. Students can't. Students and prospects can only start on the hour.
- **Students (Lessons):** a simple list of upcoming lessons with **Join**, **Change** and **Cancel**. Change and cancel close 24 hours before the lesson. **Book a lesson** shows a calendar of free times only.
- **Prospects (`/book/`, linked from the login page):** pick a free 15-minute trial, enter their name and email, and optionally answer a few questions (level, goals, preferred lesson times, how they heard about you). No account needed. The time is held for 30 minutes until they click the confirmation link we email them; only then is it booked and are you told. The link keeps working for two days if the time is still free, and unconfirmed bookings are removed after that. Their confirmation email has a private link to change or cancel (with a "Cancel your trial?" step).
- **Who can book a trial:** one free trial per email. Emails that belong to a student are asked to log in, and someone who has had a trial can't book another unless you tick **Allow repeat trials**. Also 5 bookings an hour per IP and a hidden spam trap. You can cap trials per week, and choose **Trial times: packed into the last hour of each open-hours block** so short trials don't break up hours you'd rather keep for full lessons.
- **Prospects page:** everyone who confirmed a trial, in one table you can sort and search (Tabulator). Tick boxes pick which groups to show: waiting for your decision (trial done) and upcoming trials are shown at first; already decided and cancelled are a tick away. Each has their answers, a status (new, attended, didn't show up, became a student, not a fit) and private notes. Students always make their own account; you never make one for them. A prospect's page shows the next step: **Email them a sign-up link** (no account yet: the link opens the sign-up page with their name and email filled in), **Resend confirmation email** (they signed up but haven't confirmed), or **Make them a student** (confirmed). Becoming a student moves all their trials to the account and keeps their time zone. Someone you sent a sign-up link becomes a student by themselves as soon as they confirm their email.
- **Email confirmation:** an account is confirmed once its owner uses any link we emailed to it: the welcome email, the free-guide link, a trial confirmation, a password reset, or the **confirm your email** email. Until then a learner sees a banner with **Resend it** (at most 3 links an hour per account), and can use the flashcards but can't become a student. When you change someone's email on their page, the new address is sent a confirmation link. Links work for 7 days.
- **Emails** go to the attendee (with an `.ics` file) and to you when a lesson is booked, moved or cancelled. Emails to students and prospects reply to you: to `REPLY_TO_EMAIL` if it's set, otherwise to your account's email. **Preview emails** (on the Prospects and settings pages) shows every email with made-up people, without sending anything. Set `SITE_URL` and either `POSTMARK_SERVER_TOKEN` (plus `POSTMARK_MESSAGE_STREAM`) or `EMAIL_*` in `.env`; with neither, emails are printed to the console. A local server (`DJANGO_DEBUG` on) always prints them to the console unless `SEND_REAL_EMAIL=true`. Through Postmark, each email is tagged with its kind (e.g. `confirm`, `reminder`, `followup`, `followup-2`, `noshow`, `tutor-booked`, `signup-link`, `confirm-email`, `guide-confirm`, `learner-welcome`) so its stats show them separately, and open and link tracking are off so private links aren't rewritten. **Bounces and spam complaints:** set `POSTMARK_WEBHOOK_USER` and `POSTMARK_WEBHOOK_PASSWORD`, then in Postmark add a webhook on the lesson stream to `https://user:password@yourdomain.com/webhooks/postmark/` with Bounce and Spam Complaint ticked. Hard bounces and complaints then show as a warning on that student's or prospect's page.
- **Your phone's calendar:** subscribe to the private feed link under **Show lessons in Google or Apple Calendar**.
- **Reminders and follow-ups:** `python manage.py send_lesson_reminders` runs every 15 minutes in the `scheduler` service of `docker-compose.prod.yml` (no crontab needed; locally, run it by hand). It sends a reminder about 48 hours before each lesson and free trial, while it can still be changed (not for one booked or moved less than 48 hours ahead, whose booking email is fresh), another about an hour before, and follow-ups 2 hours, 3 days and 10 days after a trial with your prices (from `leads/profile.py`), a few open times and a private link to pick a first lesson in the calendar (`/book/<token>/first-lesson/`, no account needed). They stop once the prospect books a lesson or becomes a student, or when you mark them not a fit or tick "Replied, pause follow-ups" on their Prospects page, where you can also write a recap line for the first email. Marking someone "Didn't show up" sends one "sorry we missed each other" email instead, and lets them book one more trial. It also removes trial bookings nobody confirmed.
- **Old prospects:** the details of people who don't go on to take lessons are deleted 12 months after their last lesson (the privacy page says only that we don't keep them longer than needed). `python manage.py purge_old_prospects` runs daily at 4:00 in the `scheduler` service (`--dry-run` by hand to see who would be deleted).
- **Backups:** the `backup` service in `docker-compose.prod.yml` dumps the database every night at 3:15 (`BACKUP_AT`) into `~/backups/japanlang` (`BACKUP_DIR`) and keeps 14 days (`KEEP_DAYS`). `scripts/backup-db.sh` takes one right away; `deploy.sh` runs it before each deploy.
- **Error alerts:** with `DJANGO_DEBUG` off, a crashed page, a failed email or a failing scheduled job is emailed to `ERROR_EMAIL` (or `REPLY_TO_EMAIL` if that isn't set), at most once an hour per error (`config/error_alerts.py`).
- **HSTS:** browsers are told to use HTTPS only, for `DJANGO_HSTS_SECONDS` (1 hour to start). Raise it to a year (`31536000`) once the site has run well over HTTPS for a while.
- **Nudges for free learners** (`leads/nudges.py`): learners are invited to book a free trial at the end of a study session (or congratulated on a milestone: a 7-day streak, every starter-deck card started, a first Katakana session), on a home page bar they can close for a week, and on their progress page. At most one a day, none while they have a trial booked, and after a trial only a quiet "ready for regular lessons?" link (unless repeat trials are on). If this week's trials are full, the nudge says which week has free ones.
- **Deleting an account:** free learners can delete their own account under **Settings → Delete my account** (they type their password). It removes their study history, decks and notes, and every free-guide request and past trial booking under their email. A trial that's still coming up has to be cancelled first. Students can't delete themselves, because their lessons and notes are shared with you, so they ask you instead.
- **Funnel page (`/funnel/`, tutor only):** visits → leads → confirmed → learners → studied in week 1 → trials → students, per campaign. Tag links in your posts with `utm_source` and `utm_campaign` (e.g. `/free/manga-sound-effects/?utm_source=tiktok&utm_campaign=sfx-1`). People are matched by email and counted under the post that first brought them; visits are counted once per browser session. Nudge links are tagged `utm_source=app`, and a separate table shows which nudge each trial was booked from.

**Time zones.** Your time zone is a setting under **Open hours & settings** (it starts as `DJANGO_TIME_ZONE`). You pick it from a short list of about 140 familiar zones, west to east, each with its current UTC offset and the cities it covers (from Ruby on Rails' time zone list, MIT licensed; see `scheduling/zone_list.py`). Pages and emails show friendly names such as "Tokyo" or "Pacific Time (US & Canada)" instead of names like `Asia/Tokyo`. Your calendar, forms and emails use it, and your open hours are clock times in it. Students and prospects see times in their browser's zone. Their zone is saved when they log in or book, shown on their student page and lesson pages ("Their time"), and used in their emails. Changing your zone never moves a lesson: booked lessons are fixed moments, and each weekly lesson stays in the zone it was set up in. Only your open hours follow the new zone, for example 4–8pm becomes 4–8pm in the new zone.

## Changing the editor, charts or calendar

The built bundles in `static/dist/` are already included, so you only need Node to change them:

```bash
cd frontend && npm install && npm run build
```

## Data for ML later

- `flashcards.Review` is an append-only log of every rep: student, card, rating, response time, whether it was new, interval and FSRS stability/difficulty before and after, and FSRS's *predicted* recall at that moment. Comparing predicted recall with the actual answer tells you how well the scheduler fits your students.
- `documents.Document.text_snapshot` holds a plain-text copy of every lesson doc.
- **Personalised FSRS:** once you have a few thousand reviews, FSRS's optimizer (`pip install "fsrs[optimizer]"`, which pulls in PyTorch) can fit its 21 weights to your students' history. Put the result in `FSRS_PARAMETERS` and run `rebuild_schedules`.
- Download everything from **Students → Export all reviews (CSV)**, or query the database directly.
- For heavier models, run them in background jobs (Django 6's tasks framework or Celery), or in a separate FastAPI service that reads the same database.

## Deploying

The app needs a host that supports WebSockets and runs a long-lived process (Railway, Render, Fly.io, a VPS, etc.). Serverless platforms that only handle short HTTP requests won't work for live docs.

1. Provision PostgreSQL and Redis.
2. Set the environment variables listed in `.env.example` (production section).
3. Build with the included `Dockerfile`, which runs migrations, seeds the decks and starts Daphne on port 8091.
4. Run `python manage.py createtutor` once on the server.

`docker compose up --build` runs the full production-style stack (app + Postgres + Redis) on your machine.

To scale beyond one process, run several Daphne workers behind a load balancer. Redis keeps live-edit rooms in sync between them, and document saves merge safely.

## Abuse limits

Anyone can book a trial, ask for a guide or sign up, so the public side is limited:

- Wrong passwords: 10 per connection or per account in 15 minutes, on the login page and `/admin/` (`accounts/login_limits.py`).
- Emails strangers can trigger (trial and guide confirmations, welcome emails, password resets): never to an address that bounced, at most 5 a day to one address and `UNASKED_EMAIL_DAILY_CAP` a day in all (`deliverability/guard.py`).
- Only confirmed trials count toward the weekly trial limit, and `name+tag@` or Gmail-dot spellings count as one person (`scheduling/email_keys.py`).
- Free accounts: up to 50 decks and 2,000 cards a deck (`flashcards/limits.py`).
- Optional Cloudflare Turnstile on the public forms when `TURNSTILE_SITE_KEY` and `TURNSTILE_SECRET_KEY` are set (`config/bot_check.py`).

A link sent for a trial or a guide only confirms an account's email when that account is logged in, and deleting an account only removes records under its email when the email is confirmed, so signing up with someone else's address gains nothing.

JavaScript tests: `node --test static/js/tests/*.test.js`.

## Admin

`/admin/` (tutor only) lets you edit anything directly: students, decks, cards, reviews and documents. It's also where you reset a student's password.
