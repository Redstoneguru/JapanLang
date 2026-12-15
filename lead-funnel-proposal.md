# Lead funnel proposal: from social post to student

A plan to bring people in from social media with a free PDF, collect their email, and turn them into students.

## How new customers get in today

1. **The only way in is `/book/`.** The home page `/` needs a login, so an anonymous visitor lands on the login page. It says "Log in with the username your tutor gave you", with a small "New here? Book a free trial lesson" link under it.
2. **Trial booking** (`scheduling/views_public.py`): they pick a 15-minute slot and enter their name, email, and optionally their level, goals, preferred times and how they heard about you. They have 30 minutes to confirm by email, then they get reminders. Good protections are in place: one trial per email, rate limits, a spam trap.
3. **After the trial**, `trial_followup.txt` goes out 2 hours later and asks them to "reply with the days and times that suit you."
4. **The tutor** marks them on the Prospects page and creates an account, optionally with an emailed invitation.

The booking part is solid. For a social funnel, these are the gaps:

| Gap | Why it matters for social traffic |
|---|---|
| No public home page | A click from Instagram or TikTok lands on a login screen. Strangers won't get past that. |
| No way to capture someone not ready for a call | A 15-minute video call with a stranger is a big ask straight from a post. People who aren't ready yet just leave. |
| Only one follow-up, then nothing | If they don't reply to that one email, they're lost. |
| No prices anywhere | "Reply and tell me your times" puts all the work on them, and they don't know what it costs. |
| "How they heard about you" is free text, with no link tracking | You can't tell which post brought in which student. |
| The privacy note says details are used *only* to arrange lessons | As written, you can't legally send marketing emails to trial bookers. Leads need their own consent. |
| Accounts only come from the tutor | Someone who wants to study on their own can't get into the flashcard app, which is the site's strongest free offer. |

## The funnel

```
Social post ──► Free PDF page ─────┐
                                   ├──► Confirm email ──► PDF + "set a password to start studying"
Home page "Start learning free" ───┘            │                         │
                                                │                  Learner account
                                                │          (flashcards, any deck, own decks)
                                                ▼                         │
                                     2-week email sequence ◄──────────────┤ (emails change if they study)
                                                │                         │ in-app nudges
                                                ▼                         ▼
                                           Free trial (existing /book/, pre-filled for learners)
                                                │
                          Follow-up with a clear offer and prices ──► Student (same account, progress kept)
```

Everyone who comes in becomes a **Lead** first. Setting a password makes them a **Learner** as well. Learning on the app is optional, so a PDF-only lead still gets the full email sequence.

### 1. Lead magnet: "Learn Hiragana in 7 Days" (PDF)

This is a better first PDF than a phrasebook or a kanji list:

- It's for complete beginners, and they're the people most likely to need a tutor.
- It's a quick win they can finish in a week, which builds trust.
- It leads straight into what the site already has: Hiragana is the default flashcard deck.

Contents: a chart with memory tricks, a day-by-day plan, a practice sheet, and on the last page "Ready to speak? Book a free trial."

Later, add more PDFs for other groups (for example "50 phrases for your Japan trip" for travellers, or N5 material for JLPT students). Each one tags the lead.

### 2. Landing page (`/free/hiragana/?utm_source=tiktok&utm_campaign=...`)

- One promise, one form: email, first name, level (optional), and an explicit "send me lessons and tips" checkbox.
- A short intro to the tutor: photo, 2–3 lines, ideally a 20-second video. People sign up with a tutor, not a website.
- Double opt-in: the PDF link goes out in the email. That confirms the address and keeps the sending reputation clean. It's the same idea as the trial confirmation.

### 3. Learner accounts: the biggest advantage

Offer a **free study account** from the thank-you page, the confirmation email and the home page. The site already has spaced repetition, streaks and per-student stats. Someone who studies daily on the platform for a week is a much warmer lead than someone who downloaded a PDF. The tutor can also see who is studying and write to them personally ("I saw you finished all the a/i/u/e/o cards — nice!"). That kind of message converts far better than any automated email.

**What a learner gets:** every library deck (Hiragana, Katakana, N5 vocabulary, phrases, numbers), their own decks and card notes, and their progress page. It's free with no time limit. They start with Hiragana in "My decks", as every account does now. Decks aren't locked behind a trial: what a tutor adds is speaking and feedback, so that's what the nudges sell.

**What a learner doesn't get:** Lessons, Notes (the shared lesson documents) and booking regular lessons. Those stay for paying students.

**How it fits the code:**

- A third role, `LEARNER`, on `User`. Pages that list students filter on `role=STUDENT`, so free sign-ups won't fill the tutor's home page or Students list. A separate **Learners** page shows who is studying, with streaks and last study date.
- **The trial page needs a fix first.** `/book/` currently sends anyone logged in who isn't the tutor to the paid lesson booking page (`trial_book` checks `is_student`, which means "not the tutor"). Learners must get the trial page instead, with their name and email filled in. They also need to be kept out of `book_lesson` and the other student-only lesson pages.
- **Becoming a student upgrades the same account.** Today the tutor's "new student" form always creates a new user. For a learner, it should change the role to `STUDENT` and keep all their study history, matched by email through `Prospect`.
- Sign-up reuses what exists: the email-confirmation pattern from trial booking, its rate limit and spam trap, `suggest_username` for the username, and the welcome link for setting a password. Learners log in with their email. A "forgot password" page and "delete my account" are added for self-serve users.
- The login page's "username your tutor gave you" wording changes to work for both kinds of user.

**In-app nudges to book a trial:**

| Where | Example |
|---|---|
| End of a study session | "28 cards today. Want to say them out loud with a tutor? Book a free 15-minute trial." |
| Milestones | First 7-day streak, all Hiragana cards started, first Katakana session |
| Home page banner (dismissable) | Comes back no sooner than a week after it's closed |
| Progress page | "You're remembering 85% of your cards. A tutor can get you speaking them." |

Rules: at most one nudge a day. None once their email has a trial booked or has had one (matching the existing one-trial-per-email check, unless repeat trials are on). If the weekly trial cap is reached, the nudge shows the next week with free trials instead of a dead end. Clicks are tagged `utm_source=app` so the funnel stats show which nudge worked. Learners who had a trial and didn't sign up keep their account, and the nudges are replaced by a quieter "ready for regular lessons?" link.

### 4. Email sequence (about 2 weeks, then a newsletter every week or two)

> **On hold (December 2026): not being worked on yet.** No marketing emails go out for now: no sequence, no newsletter, no broadcast stream. Consent is still collected (`Lead.marketing_consent`), so the list builds up for when this starts. Before the first marketing email: unsubscribe link, postal address, a separate Postmark broadcast stream, and a consent tick plus a new privacy note on the trial booking page.

| Day | Email |
|---|---|
| 0 | The PDF, and "reply and tell me why you're learning Japanese" (replies also help deliverability) |
| 1 | A quick tip: the 3 hiragana pairs everyone mixes up |
| 3 | The tutor's story, or a student's story |
| 5 | Not a learner yet: "Practise with the flashcards", with a link to create the free account. Already studying: their progress so far, and what a lesson would add |
| 7 | **Trial invitation**: what happens in the 15 minutes and what they'll leave with |
| 10 | Student results or a testimonial, plus prices |
| 14 | Last nudge for a trial, then switch to the newsletter |

Every email ends with "Book a free trial". Stop the sequence automatically once they book.

Emails and in-app nudges are one campaign, not two. A learner who sees a nudge today shouldn't also get a trial email today. Day 7 and day 14 can mention what they've studied ("you've learned 40 hiragana").

### 5. Trial → student (tighten what exists)

- Learners who book from the app skip the "how did you hear about us" question: it's filled in as the app nudge they clicked.
- Rewrite the follow-up so it makes a **specific offer**: price, what a weekly lesson includes, and "here are 3 open times this week".
- Add two more follow-ups (day 3 and day 10) if they don't reply. Then move them back to the newsletter instead of dropping them.
- Optionally, add online payment for a first package later. That's the next friction point after this.

### 6. Tracking

Link Lead → Learner → Prospect → Student by email, carrying the UTM tags through. Then add a simple funnel view: visits → leads → confirmed → learners (and how many studied in their first week) → trials → students, by campaign. That shows which posts actually bring in paying students, not just likes.

## Sizing it

These are rough industry rules of thumb, not guarantees. Warm social traffic might sign up at around 25%, about 75% confirm, roughly 3–5% of the list books a trial within a month, and 1-to-1 tutoring trials often close at 30–50%.

**4 new students a month ≈ 10 trials ≈ 250–300 new subscribers ≈ about 1,000–1,200 page visits.**

There is no good public benchmark for how many learners book a trial. Measure it: if learners book noticeably more often than PDF-only leads, push the free account harder in posts and emails.

The weekly trial cap (`max_trials_per_week`) is the safety valve if a post takes off.

## Build or buy

- **Buy** (MailerLite or Kit, with free plans for the first ~1,000 subscribers): live in a weekend and a good way to test whether the PDF pulls people in. The catch is that leads don't link to Prospects or Students. Learner accounts still work, because they live on the site: the welcome email can link to the sign-up page, but the email tool won't know who studies, so emails can't change for learners.
- **Build into the site** (recommended once the PDF has proven itself): a new `leads` app with `LeadMagnet`, `Lead` (UTM tags, consent, unsubscribe), `EmailStep`, a management command on the existing 15-minute cron, and a link to `Prospect` by email. Send marketing email through a separate stream (Postmark broadcast, SES or Resend) with SPF/DKIM/DMARC. Include an unsubscribe link and a postal address to meet anti-spam law. Also update the privacy note on the booking page, and add one for learner sign-up. Creating an account allows account emails only (confirmation, password reset). Marketing emails still need the separate checkbox. In-app nudges need no extra consent.

## Order of work

1. Public home page plus PDF landing page. This alone stops social traffic hitting a login screen.
2. Learner accounts and in-app nudges, including the `/book/` fix. Moved ahead of the email sequence: it only needs the email setup that already exists, and it gives the sequence something to point to.
3. Email sequence (with the learner and non-learner versions of day 5). **On hold: not being worked on yet.**
4. Better post-trial offer, and upgrading a learner to a student.
5. Funnel stats.

## Status (14 December 2026)

**Done:** the public home page and free PDF pages (three manga guides plus "Learn Hiragana in 7 Days"), learner accounts with email login and confirmation, the `/book/` fix, upgrading a learner to a student, in-app nudges, the funnel page (`/funnel/`), and self-serve "delete my account" for learners.

**On hold:** the marketing email sequence (step 3 above).

**Before sending traffic:** replace the sample tutor profile in `leads/profile.py` (name, photo, bio, testimonials, prices) and set `is_sample=False`.

### Done: follow-ups after the trial (step 5 above)

Built in December 2026. Prices are one lesson for $50 (60 minutes) and a 4-lesson pack for $180, with no 30-minute lesson.

| When | Email |
|---|---|
| 2 hours after | Thanks, the tutor's recap line if they wrote one (it goes out without it), both prices, 3 open times in their time zone, and a private link to **pick their first lesson themselves** in the calendar. |
| Day 3 | Short: "just checking in", tied to the goal they gave on the booking form, with fresh times and the same link. |
| Day 10 | The last one: the link again, plus the free flashcards if they don't have an account. |
| No-show (instead of the above) | Sent when the tutor marks "Didn't show up": "Sorry we missed each other", with a link to book a new trial. Someone who missed their only trial may book one more. |

**When they stop:** they became a student, were marked a no-show or not a fit, booked a lesson (even one that's already over) or another trial, or the tutor ticked **"Replied, pause follow-ups"** on their Prospects record. Each email offers "reply 'stop'".

**The first-lesson page** (`/book/<trial link>/first-lesson/`) opens only after the trial happened. It books a regular lesson for the prospect (no account needed), emails both sides, and lets them move it later. They can hold one upcoming lesson at a time. Payment is arranged by email until online payment exists.

**No first-package deal for now** (question 2): just the normal prices. See "Later".

**Not done yet:** learners who book from the app still see the "how did you hear about us" question.

### Later

- **Online payment** for a first package. Lessons booked from the follow-up link are paid by email for now; this is the next sticking point. See "Payment and lessons remaining" below.
- **A first-package deal**, if trial-to-student conversion is low: for example, the 4-lesson pack for $160 if booked within 7 days of the trial. The follow-up emails would mention it and the deadline.
- **Detect replies automatically** with Postmark's inbound webhook, so "pause follow-ups" ticks itself.
- **Filter bots out of visit counts** if they skew the funnel page. Visitors that don't keep cookies (mostly bots) are currently counted on every page view.
- **When marketing emails come back:** an unsubscribe link, a postal address, a separate Postmark stream for marketing, and a consent tick plus a new privacy note on the trial booking page, before the first one goes out.

## Payment and lessons remaining (proposal)

A plan for taking payment and keeping track of how many paid lessons each student has left. **Not built yet, on purpose:** the decisions below were made on 15 December 2026, and building waits until you say go.

**In short:** everything runs on credits. Every lesson, single or from a pack, uses one credit. Credits last a year, late cancellations and no-shows use one, and credits are never refunded.

### Today

- Prices live in `leads/profile.py`: **one lesson for $50** and a **4-lesson pack for $180, used within 6 weeks**. They appear on the home page and in the follow-up emails.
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

**This changes the prices text.** The 4-lesson pack currently says "Use within 6 weeks" (`leads/profile.py`, shown on the home page and in the follow-up emails). It must say "Use within a year" before this goes live.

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

