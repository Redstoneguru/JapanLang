# Flow recommendations

Suggestions for improving the site's user flows, especially for new visitors. They come from walking every flow end to end while capturing the user-flow screenshots on 2026-12-16 (see `~/JapanLang-user-flows/`). The screenshots predate that day's later commits, so a few points may already be handled.

**Do first:** 2 and 5 (both done). They act at the moments a new person is most likely to leave or feel pushed. (1 is done.)

## New-user flows

### 1. Shorten the trial booking pop-up (done)
On a phone the pop-up had 7 fields: name, email, level, goals, good times, how you heard about us, and a message. The form scrolled inside the window, so "Book my free trial" sat below questions most people won't answer.

- Done: it now asks only for name, email and level. Where the visitor came from is still recorded from `?from=` links, without asking.
- Decided against asking goals, good times and the message on the "You're booked!" page afterwards, so they aren't collected anywhere now.

### 2. Give people something to do after booking a trial
"You're booked!" offers the calendar button, change, cancel and "what happens next", but no next step. The warmest leads sit idle for days until the trial.

- Add a "Start learning hiragana before your lesson" link into Start free.
- It keeps them engaged and gives you a learner account tied to the prospect.

### 3. Let "Start free" skip the deck picker
Hiragana is already ticked and most beginners keep it, so the picker is an extra screen before the first card.

- Start the cards right away, with a small "Change decks" link above the first card.

### 4. Nothing above a new learner's first screen (done)
New learners landed under two stacked notices: "Please confirm your email" plus "Welcome! Your decks are ready" after `/start/account/`, or "Progress saved" after the free cards, while the Review tile said "all caught up". Confirming blocks nothing on day one, and the welcome email already asks for it.

- Done: no "Welcome!" or "Progress saved" message. The Review tile says "5 cards saved, back for review tomorrow" (or "nothing to review yet").
- Done: the confirm banner is hidden on the first day after sign-up, has a Close button that hides it for a week, and waits whenever the page shows another message.

### 5. Hold the trial invitation until after a first session (done)
Right after confirming their email, a new learner's home already showed "Want to say these words out loud? Try a short free lesson." They hadn't studied yet, so it read as a pitch.

- Done: the home bar waits until the learner has studied a card and is past their sign-up day. Their first invitation is the one at the end of a study session.
- Counting visits was dropped: "has studied a card" is simpler and matches fix 6's rule.
- The menu's "Free trial lesson" link always shows, and the limit of one invitation a day stays.
- To check after launch: trials booked from `utm_campaign=home` vs `session-end` on the funnel page.

### 6. Let New lead the home page when nothing is due (done)
New learners saw a greyed-out Review 0 tile taking half the main area, above the one thing they could do.

- With nothing due, New is one wide button ("Start your first cards" before any card is started, else "Learn N new cards") and Review is a line under it keeping fix 4's hint ("5 cards saved, back for review tomorrow"). Rules: `flashcards/home_hero.py`.
- The rule is "nothing due", not "no reviews yet": most new learners arrive from Start free with 5 cards saved.
- With nothing new either, one "Done for today" panel replaces two greyed-out tiles.
- To check after launch: share of new learners who start New cards on day one, and who come back to review on day two.

### 7. Keep each visitor to one identity
Someone can request a guide, book a trial and do Start free, and end up as three separate records: a lead, a prospect and a learner. These only come together after the first paid lesson.

- The trial form already fills in a logged-in learner's name and email. Add the reverse: the trial confirmation offers "Set a password to keep your lessons and flashcards in one place."

## Smaller things

- **Cancelling a lesson uses the browser's built-in confirm box,** while cancelling a trial has its own page. A styled confirm step would match and is kinder on phones.

## Left out on purpose

Payment at the first lesson and email follow-ups for guide leads are both on hold (see `planning.md`), so they aren't covered here.
