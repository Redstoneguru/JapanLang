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

## The funnel

```
Social post ──► Free PDF page ──► Confirm email ──► PDF + "start the Hiragana deck free"
                                                         │
                                  2-week email sequence ◄┘
                                         │
                                  Free trial (existing /book/)
                                         │
                       Follow-up with a clear offer and prices ──► Student
```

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

### 3. Thank-you page: the biggest advantage

Offer a **free study account with just the Hiragana deck**. The site already has spaced repetition, streaks and per-student stats. Someone who studies daily on the platform for a week is a much warmer lead than someone who downloaded a PDF. The tutor can also see who is studying and write to them personally ("I saw you finished all the a/i/u/e/o cards — nice!"). That kind of message converts far better than any automated email.

### 4. Email sequence (about 2 weeks, then a newsletter every week or two)

| Day | Email |
|---|---|
| 0 | The PDF, and "reply and tell me why you're learning Japanese" (replies also help deliverability) |
| 1 | A quick tip: the 3 hiragana pairs everyone mixes up |
| 3 | The tutor's story, or a student's story |
| 5 | "Practise with the flashcards": link to the free deck |
| 7 | **Trial invitation**: what happens in the 15 minutes and what they'll leave with |
| 10 | Student results or a testimonial, plus prices |
| 14 | Last nudge for a trial, then switch to the newsletter |

Every email ends with "Book a free trial". Stop the sequence automatically once they book.

### 5. Trial → student (tighten what exists)

- Rewrite the follow-up so it makes a **specific offer**: price, what a weekly lesson includes, and "here are 3 open times this week".
- Add two more follow-ups (day 3 and day 10) if they don't reply. Then move them back to the newsletter instead of dropping them.
- Optionally, add online payment for a first package later. That's the next friction point after this.

### 6. Tracking

Link Lead → Prospect → Student by email, carrying the UTM tags through. Then add a simple funnel view: visits → leads → confirmed → trials → students, by campaign. That shows which posts actually bring in paying students, not just likes.

## Sizing it

These are rough industry rules of thumb, not guarantees. Warm social traffic might sign up at around 25%, about 75% confirm, roughly 3–5% of the list books a trial within a month, and 1-to-1 tutoring trials often close at 30–50%.

**4 new students a month ≈ 10 trials ≈ 250–300 new subscribers ≈ about 1,000–1,200 page visits.**

The weekly trial cap (`max_trials_per_week`) is the safety valve if a post takes off.

## Build or buy

- **Buy** (MailerLite or Kit, with free plans for the first ~1,000 subscribers): live in a weekend and a good way to test whether the PDF pulls people in. The catch is that leads don't link to Prospects or Students, and there's no free study account.
- **Build into the site** (recommended once the PDF has proven itself): a new `leads` app with `LeadMagnet`, `Lead` (UTM tags, consent, unsubscribe), `EmailStep`, a management command on the existing 15-minute cron, and a link to `Prospect` by email. Send marketing email through a separate stream (Postmark broadcast, SES or Resend) with SPF/DKIM/DMARC. Include an unsubscribe link and a postal address to meet anti-spam law. Also update the privacy note on the booking page.

## Order of work

1. Public home page plus PDF landing page. This alone stops social traffic hitting a login screen.
2. Email sequence.
3. Free Hiragana study account.
4. Better post-trial offer.
5. Funnel stats.
