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

### Next: follow-ups after the trial (step 5 above)

Today there's one email, 2 hours after the trial, saying "reply with the days and times that suit you". The plan is three emails, plus a separate one for no-shows:

| When | Email |
|---|---|
| 2 hours after | Thanks, a one-line recap the tutor writes after the trial ("we worked on…"), the price and what a weekly lesson includes, and **3 open times this week** in their time zone. They reply with the one they want. |
| Day 3 | Short and personal: "Did you get a chance to think about it?", tied to the goal they gave on the booking form, with fresh times. |
| Day 10 | The last one: "I'll stop here, the door's open", plus the free flashcards if they don't have an account. Nothing after that until marketing emails exist. |
| No-show (instead of the above) | "Sorry we missed each other. Pick a new time." The booking rules count a no-show as "already had a trial", so these people need an exception. |

**When they stop:** they became a student, were marked not a fit, booked a lesson, or the tutor ticked a new **"Replied, pause follow-ups"** box on their Prospects record. The site can't see replies, which go to the tutor's inbox, so without that box someone who already replied would still get the day-3 email.

These stay within the booking page's promise ("we use your details to arrange your lessons") as long as they're about arranging lessons. Each ends with "reply 'stop' and I won't email again".

**Also in this step:** learners who book from the app skip the "how did you hear about us" question.

**How it would be built:** `sent_at` fields for the day-3 and day-10 emails, alongside the existing `Lesson.followup_sent_at`; new steps in `scheduling/reminders.py`, run by the existing `send_lesson_reminders` cron; templates next to `trial_followup.txt`; entries on the email preview page; Postmark tags `followup-2` and `followup-3`. The offer comes from the plans in `leads/profile.py`, and the times from the slot finder in the prospect's time zone.

**Open questions for the tutor before building:**

1. What are the real prices? The ones in `leads/profile.py` are still sample text.
2. Is there a first-package deal or a deadline, or just the normal price?
3. Do people reply to pick a time (simplest), or get a one-click "claim this time" link that holds the slot and tells the tutor?
4. Does the 2-hour email wait for the tutor's recap line, or go out without it?

### Later

- **Online payment** for a first package. After the follow-ups, this is the next sticking point.
- **Detect replies automatically** with Postmark's inbound webhook, so "pause follow-ups" ticks itself.
- **Filter bots out of visit counts** if they skew the funnel page. Visitors that don't keep cookies (mostly bots) are currently counted on every page view.
- **When marketing emails come back:** an unsubscribe link, a postal address, a separate Postmark stream for marketing, and a consent tick plus a new privacy note on the trial booking page, before the first one goes out.
