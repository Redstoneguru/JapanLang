# Planning: status, open items and designs on hold

The one planning doc for the site. It replaces `lead-funnel-proposal.md`, `postmark-prep.md` and `prospect-booking-fixes.md`, which are in git history for the full original reasoning. The README describes how everything that's built works.

## Built (as of 15 December 2026)

- **Free trials** (`/book/`): email confirmation, one trial per email (one more after a no-show), a weekly cap, rate limits and a spam trap, booking questions (level, goals, preferred times, how they heard about us; learners booking from the app aren't asked the last one), reminders 48 hours and 1 hour before, and a private page to change or cancel.
- **Prospects page**: status, private notes, a recap line for the first follow-up, and "Replied, pause follow-ups". Prospects who never became students are deleted 12 months after their last lesson, as the booking page promises.
- **After the trial**: follow-ups 2 hours, 3 days and 10 days later with prices (one lesson $50, a 4-lesson pack $180) and three open times, or one no-show email instead. A private page lets them pick their first paid lesson; that first booking also emails them the sign-up link once.
- **Accounts**: anyone can sign up for the free flashcards (a learner) with email login, confirmation, password reset and "delete my account". The tutor never makes accounts. A confirmed learner becomes a student from their page, keeping their progress; a prospect who was sent the sign-up link becomes a student by themselves once they confirm their email.
- **Funnel**: public home page, free PDF guides (three manga guides and "Learn Hiragana in 7 Days") with double opt-in, UTM tracking from link to student, in-app trial nudges, and the funnel stats page (`/funnel/`).
- **Email**: Postmark on the `japanlang-transactional` stream from mail.japanlang.com, replies to the japanlang.com inbox, branded HTML with plain text, a tag per email type, no open or link tracking. DKIM, Return-Path and DMARC (`p=none`) are set for japanlang.com, mail. and news.; mail.japanlang.com scored 10/10 on mail-tester.com.
- **Bounces and complaints**: `/webhooks/postmark/` records hard bounces and spam complaints and warns on the student's or prospect's page. It refuses every request until the webhook username and password are set.
- **Security and UX pass** (15 December 2026, every item in the "Security and user experience fixes" doc): trial and guide links only confirm the logged-in account with that email; deleting an unconfirmed account keeps records under its email; wrong-password limits on login and admin; daily caps and bounce checks on emails strangers can trigger; optional Turnstile; only confirmed trials fill the weekly cap; email variants count as one person; caps on free accounts' decks and cards; spreadsheet-safe review export. People can change their email in Settings; booking a first lesson makes a confirmed account a student; branded 404/403/500 pages; trial-aware learner menu and home bar; series start/stop emails; time-off clash warning with one-click cancel; confirmations on destructive buttons; study answers retried on a bad connection; plain deck-editor errors and safer bulk import; tutor delete buttons for students and prospects; privacy page and footer.
- **Running it**: Docker Compose with two app copies for no-downtime deploys, a `scheduler` service (reminders every 15 minutes, prospect purge daily) and a `backup` service (nightly, 14 days kept on the server). Error alerts by email, at most once an hour per error. HSTS at 1 hour.

## Open: before real students or traffic

The full launch list, in order, is the pre-launch checklist doc: https://claude.ai/artifact/MPdYzQTyQrE3wgGjdsZGZX

- [ ] **Bounce webhook in Postmark**, after the next deploy: set `POSTMARK_WEBHOOK_USER` and `POSTMARK_WEBHOOK_PASSWORD` in the server's `.env`, deploy, then add a webhook on `japanlang-transactional` to `https://<user>:<password>@<domain>/webhooks/postmark/` with Bounce and Spam Complaint ticked. Send Postmark's test bounce and check the warning appears.
- [ ] **After the next deploy**: check `docker compose -f docker-compose.prod.yml logs scheduler backup`, and remove any old crontab lines for reminders, the purge or backups.
- [ ] **Postmark plan**: the free plan stops at 100 emails a month. Move to the 10,000-a-month plan ($15) before real students start.
- [ ] **Inbox checks**: send each email type to a Gmail and an Outlook address; "show original" should report DKIM, SPF and DMARC as passed.
- [ ] **Sample tutor profile**: replace the made-up tutor and testimonials in `leads/profile.py` with your name, photo, bio and real quotes (or none), then set `is_sample=False`.
- [ ] Two-factor sign-in on the Postmark account.
- [ ] **Meeting link**: turn on the waiting room (or "only signed-in users") for the default meeting link, since it's the same link for every lesson and trial.
- [ ] Optional: create a Cloudflare Turnstile widget and set `TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY` if fake bookings or sign-ups show up.
- [ ] Set `REPLY_TO_EMAIL` in production so the footer, privacy page and help text show a contact address.
- [ ] Later: raise `DJANGO_HSTS_SECONDS` to a year (`31536000`) once the site has run well over HTTPS. After a few weeks of clean DMARC reports, tighten DMARC beyond `p=none`.
- [ ] After launch: keep Postmark's spam complaint rate well under 0.1%.
- [ ] **Live docs reconnect every 10 seconds** (found 16 December 2026). Apache closes a shared document's live connection after about 10 quiet seconds, and the editor reconnects straight away. Edits aren't lost and typing keeps the connection busy, so it only shows on an idle page. For now the status label hides drops shorter than 4 seconds (`frontend/src/connection_status.js`); other people's initial bubbles can still blink briefly. Real fix: give `/ws/` its own balancer with a long timeout in the Apache site config, above `ProxyPass /`, e.g. `BalancerMember ws://127.0.0.1:8091 timeout=3600` (and 8092), with `proxy_wstunnel` enabled. Optionally add `--ping-interval 5` to the `daphne` commands as a backup keep-alive. Once fixed, the label workaround can stay (it still helps on flaky networks).

## On hold

Not being worked on until you say so.

- **Off-site backups**: backups stay on the server for now. Later, a nightly copy to another machine or cloud storage.
- **Data retention for leads and learners**: they're kept for now. The 12-month rule used for prospects would be consistent; the purge job can be extended once decided.
- **Marketing emails**: the follow-up sequence is built but switched off; see below.
- **Payment and lesson credits**: see below.

## Later ideas

- **A first-package deal**, if trial-to-student conversion is low: for example, the 4-lesson pack for $160 if booked within 7 days of the trial, mentioned in the follow-ups.
- **Detect replies automatically** with Postmark's inbound webhook, so "pause follow-ups" ticks itself.
- **Filter bots out of visit counts** if they skew the funnel page. Visitors that don't keep cookies (mostly bots) are counted on every page view.
- **More free PDFs** for other groups (for example "50 phrases for your Japan trip", or N5 material), each tagging the lead.

## Sizing the funnel

Rough industry rules of thumb, not guarantees: warm social traffic signs up at around 25%, about 75% confirm, roughly 3–5% of the list books a trial within a month, and 1-to-1 tutoring trials often close at 30–50%.

**4 new students a month ≈ 10 trials ≈ 250–300 new subscribers ≈ about 1,000–1,200 page visits.**

There's no good public benchmark for how many learners book a trial: compare learners with PDF-only leads on the funnel page. The weekly trial cap (`max_trials_per_week`) is the safety valve if a post takes off.

## Marketing emails: follow-ups built, switched off

Built 24 December 2026 (`leads/follow_up.py`): six emails on days 1, 3, 5, 7, 10 and 14 to people who confirmed a free PDF and said yes to email, sent hourly by the `scheduler` service. They stop when someone books or has had a trial, becomes a student, unsubscribes, bounces or complains. An email more than 2 days late is skipped, so switching on never sends a backlog. Progress per person is in the admin under **Follow-ups**. No newsletter yet.

**To switch on:** set `FOLLOW_UP_EMAILS_ON=true`, `POSTAL_ADDRESS`, `BROADCAST_FROM_EMAIL` (a news.japanlang.com address) and, if it isn't called `broadcast`, `POSTMARK_BROADCAST_STREAM`. In Postmark, set the Broadcast stream's unsubscribe handling to "None" (the site adds its own link and header), and point its webhook at `/webhooks/postmark/` with Subscription Change and Spam Complaint ticked.

- [x] Send through the Broadcast stream (news.japanlang.com), kept apart from lesson emails.
- [x] An unsubscribe link and the one-click unsubscribe header in every email; Postmark's unsubscribe reports update the lead's consent.
- [x] A footer with a **postal address** (anti-spam law requires one; a PO box works). Nothing is sent until `POSTAL_ADDRESS` is set.
- [ ] A consent tick and a new privacy note on the trial booking page.
- [x] Sending stays in the `scheduler` service, in batches, so no web request waits on Postmark.
- [x] The tick box (`leads/consent.py`) now says "Email me short Japanese tips and free-trial offers."
- [ ] Your rewrites of the sequence emails (`templates/leads/emails/follow_up/`, especially day 3, your story), and final versions of the free PDFs (`lead-magnets/`).
- [ ] Check that clicking an unsubscribe link stops the sequence.

### The sequence (built: `templates/leads/emails/follow_up/`)

Revised 24 December 2026 against published nurture-sequence advice: one job per email, value before the ask, social proof before objections, a tip tailored to the guide, and a plain layout like a personal email.

| Day | Email | Its one job |
|---|---|---|
| 0 | The guide email (tells people who ticked the box that tips are coming) | Download the PDF, reply with why you're learning |
| 1 | A tip for their guide: hiragana lookalikes, the ドキドキ/ドキッ pattern, 俺 vs 私, or 大丈夫 as "no thanks" | Value; trial only in a P.S. |
| 3 | Your story, and "why are you learning Japanese?" | Get a reply; trial only in a P.S. |
| 5 | The free flashcards (or, for learners, how to use them) | Flashcards; trial only in a P.S. |
| 7 | Rick's quote, and what the trial is | Book a trial |
| 10 | The four usual worries (level, nerves, time, cost) with prices | Book a trial |
| 14 | Last nudge | Book a trial |

Stops automatically once they book.

Emails and in-app nudges are one campaign, not two. A learner who sees a nudge today shouldn't also get a trial email today. Day 7 and day 14 can mention what they've studied ("you've learned 40 hiragana").

## On hold: payment and lessons remaining

A plan for taking payment and keeping track of how many paid lessons each student has left. **Not built yet, on purpose:** the decisions below were made on 15 December 2026, and building waits until you say go.

**In short:** everything runs on credits. Every lesson, single or from a pack, uses one credit. Credits last a year, late cancellations and no-shows use one, and credits are never refunded.

### Today

- Prices live in `leads/profile.py`: **one lesson for $50** and a **4-lesson pack for $180, used within a year**. They appear on the home page and in the follow-up emails.
- Nothing records who has paid. Students book any free time, weekly series (`LessonSeries`) create lessons a few weeks ahead by themselves, and the first-lesson page books a lesson for a prospect with no account. Payment is arranged by email.
- So the only record of "how many lessons does Aiko have left?" is in your head or your inbox.

### The idea: lessons are paid in advance, as credits

Each student has a balance of lessons. Buying a single lesson adds 1, buying a pack adds 4, and each lesson uses 1. The balance is shown to both of you everywhere it matters, and **every booking needs a credit**.

**One system for everything (decision c and d).** There's no separate "pay for this lesson" path. Buying one lesson for $50 adds 1 credit, and the booking immediately holds it. To the ledger, a single lesson and a pack lesson look the same. If a single lesson is cancelled with notice, its credit goes back to their balance for another booking, because credits are never refunded as money.

The balance is never stored as a single number. It's worked out from a **ledger**: one line for every change, each with a reason. That gives a full history for any question ("why do I have 2 left?"), and a mistake is fixed with a correcting line instead of an edit nobody can trace.

| Line | Change | Example |
|---|---|---|
| Purchase | +1 or +4 | "4-lesson pack, $180, paid by card" (linked to the payment) |
| Lesson | −1 | "Tuesday 9 March, 17:00" (linked to the lesson) |
| Late cancel or no-show | −1 | Cancelled 6 hours before |
| Returned | +1 | Cancelled with notice, or you cancelled |
| Adjustment | ± any | "Free make-up lesson", with your note |
| Expired | −n | Credits unused a year after they were bought |

**Credits last a year (decision b)**, whether bought singly or in a pack. Each purchase line keeps its own use-by date, one year after the purchase, and credits are used oldest first so none expire while newer ones are spent.

**This changes the prices text.** Done: the 4-lesson pack now says "Use within a year" (`leads/profile.py`, shown on the home page and in the follow-up emails).

### When a lesson uses a credit

| What happens | The credit |
|---|---|
| A lesson is booked (by the student, by you, or by a weekly series) | **Held** for that lesson. It no longer counts as available, but isn't spent. |
| The lesson takes place | **Spent.** |
| Cancelled or moved with at least 24 hours' notice | **Returned** (or moves with the lesson). |
| Cancelled late, or a no-show | **Spent**, as your 24-hour policy says (decision a). One click on the lesson gives it back if you want to make an exception. |
| You cancel | **Returned.** |

**Every booking needs a credit**, with no exceptions for anyone booking themselves. A student with no available credit chooses a time, then buys 1 lesson or a pack to confirm it. The time is held for 30 minutes while they pay, as trial bookings are.

**Lessons you book for a student** also use a credit. If they have none, you're told so, and you can book it anyway as a recorded exception, which shows as **owing a credit**. The next credit they buy settles it first.

**Weekly series** need one decision when building (see "Still open"). Recommended: a series lesson is only created when a credit is free. When credits run out, the next weeks' slots stay reserved for that student, and they're asked to top up. A reserved slot without a credit is released to other students when the 24-hour notice period begins.

### Taking payment

| Option | How it works | Cost | Fit |
|---|---|---|---|
| **A. Record payments yourself** | They pay you by bank transfer, PayPal and so on. On their page you press **Record payment**, choose "4-lesson pack", and the credits appear. | No fees beyond your bank's | Works from day one, and stays useful for cash or transfers. |
| **B. Stripe Checkout** | A **Buy lessons** button opens Stripe's hosted payment page (cards, Apple Pay, Google Pay). When Stripe tells the site the payment succeeded, the credits appear by themselves. | Stripe's card fee, about 3% per payment (check Stripe's current pricing for your country) | The real fix for "the next sticking point": students pay without waiting for you. |
| C. Stripe Payment Links | Fixed links you paste into emails. Simple, but you still match payments to students and add credits by hand. | Same as B | Only as a stopgap. |

**Plan: A first, then B on top of the same ledger.** Card details only ever go to Stripe, never to this site. The site verifies Stripe's messages (webhooks) and handles each payment only once, so a repeated message can't add credits twice.

**The first paid lesson after a trial** works like any other booking: the first-lesson page holds the chosen time for 30 minutes and offers 1 lesson or a pack. With Stripe, it confirms when payment arrives. Before Stripe exists, the time is held until you record their payment, which adds the credit and confirms the lesson.

**No refunds (decision e).** Once money becomes credits, it isn't refunded. The prices section and the checkout page say so plainly before anyone pays ("Lessons are paid in advance and can't be refunded. Unused lessons last a year."). Your one-click give-back after a late cancel returns a credit, never money.

### What students see

- **Lessons page:** "3 lessons left · next ones expire 15 December 2027", with **Buy 1 lesson ($50)** and **Buy 4 lessons ($180)**, plus their history of purchases and lessons.
- **Booking confirmation email:** "This uses 1 of your lessons. You have 2 left."
- **New emails**, in the same branded style:
  - "You have 1 lesson left", sent after a lesson.
  - "Your lessons expire in 30 days", for credits nearing their one-year limit. With a year's validity, a month's warning is fairer than a week's.
  - A payment receipt. Stripe can send its own, or the site sends a branded one.

### What you see

- **Student page:**
  - Their balance and full ledger.
  - **Record payment** and **Adjust** (add or remove credits, with a note).
  - **Extend** a purchase's use-by date, for an exception.
- **Students list:** a "lessons left" column. Students at 0 or owing a credit stand out.
- **Calendar:** lessons you booked without a credit (owing) are marked.
- **Income:** monthly totals and a CSV export of payments, for your bookkeeping.

### Decisions (15 December 2026)

| | Question | Decision |
|---|---|---|
| a | Do late cancellations and no-shows use a credit? | **Yes**, matching the 24-hour policy. You can give one back with a click. |
| b | When do credits expire? | **A year after purchase**, for packs and single lessons alike. The pack's "Use within 6 weeks" text changes to match. |
| c | Do single lessons work differently? | **No: everything is credits.** Buying one lesson adds a credit and the booking uses it straight away. |
| d | Can anyone book without a credit? | **No.** Students buy before the booking is confirmed. Your own bookings for a student without a credit are recorded as owing. |
| e | Refunds? | **None** once payment has become credits. Said clearly before anyone pays. |
| f | Sales tax or VAT? | **Not decided.** Ask an accountant before taking card payments. Stripe Tax can calculate it if needed. |
| g | Starting balances for existing students? | **Not needed:** there are no existing students. |

### Still open

- **Tax (f):** needed before Stripe goes live (step 3). Manual payments (step 1) can start without it.
- **Weekly series when credits run out:** the recommendation above (reserve the slot, ask them to top up, release it at the 24-hour mark). Confirm before step 2.
- **Owing credits:** should owing be limited (for example, at most 1 lesson owed)? Recommended: at most 1.

### Build order

Each step is useful on its own:

1. **Ledger and manual payments:** the new data, Record payment and Adjust, balances on the student page, students list and Lessons page, one-year use-by dates, and the prices text ("Use within a year", "No refunds").
2. **Booking uses credits:** hold, spend and return as in the table above, the booking gate (buy to confirm, with the 30-minute hold), owing credits for your own bookings, weekly series, and the balance line in booking emails.
3. **Stripe Checkout:** Buy buttons, the webhook, receipts, and paying for the first lesson after a trial.
4. **Expiry and reminders:** the daily expiry run, plus the "1 lesson left" and "expires in 30 days" emails.

**Where it lives in the code:** a new `billing` app, kept apart from scheduling. Its models are `Payment` and `CreditEntry`. `billing/ledger.py` holds balances and hold, spend and return. `billing/stripe_checkout.py` handles Checkout and the webhook. It has its own pages and emails. Scheduling only calls the ledger when a lesson is booked, moved, cancelled or takes place.

