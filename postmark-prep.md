# Postmark prep: action items

Getting the site ready to send lesson emails and lead-funnel emails through Postmark. Goes with `lead-funnel-proposal.md`.

Today the site sends email through SMTP when `EMAIL_HOST` is set, and prints it to the log otherwise (`config/settings.py`). Reminders and follow-ups go out from `send_lesson_reminders`, run every 15 minutes from cron.

## Your side: accounts, DNS, content

### Postmark account (start now: approval takes a day or more)

- [ ] Sign up and create a Server, e.g. "JapanLang".
- [ ] Request account approval. Describe what you'll send: lesson confirmations and reminders to your students, and newsletter emails only to people who confirmed by double opt-in. Until you're approved, Postmark only delivers to addresses on your own domain.
- [ ] In that Server, keep the default **Transactional** stream and add a **Broadcast** stream for marketing.

### Domain and DNS

- [ ] Add your domain under Sender Signatures and add the **DKIM** record Postmark gives you.
- [ ] Add the **custom Return-Path** CNAME (e.g. `pm-bounces.yourdomain`). Email providers trust your messages more with it.
- [ ] Add a **DMARC** record, starting with `p=none` and a report address. Tighten it after a few weeks of clean reports.
- [ ] Optional: send marketing from a subdomain such as `news.yourdomain`, so its reputation is kept apart from lesson emails.
- [ ] Choose sender addresses, e.g. `lessons@yourdomain` (lesson emails) and `hello@yourdomain` (marketing). Make sure replies go to an inbox you read.

### Keys for the server's `.env`

Placeholders go in `.env.example`; the real values go only in the server's `.env`.

- [ ] Server API token.
- [ ] A username and password you choose for webhooks (Postmark uses them when it tells the site about bounces and unsubscribes).

### Content and legal

- [ ] A **postal address** for the marketing email footer. Anti-spam law requires one; a PO box works.
- [ ] Approve the privacy wording: the update to the booking page note, and the new one for sign-up. Decide how long to keep leads and learners who go quiet. The booking page already promises to delete prospects after 12 months, so the same rule would be consistent.
- [ ] Prices and what a weekly lesson includes, for the post-trial offer and the day 10 email.
- [ ] A tutor photo and 2–3 lines about you for the landing page. Optional: a 20-second video.
- [ ] Final versions of the free PDFs (drafts and builds are in `lead-magnets/`).
- [ ] Your rewrites of the 7 sequence emails, once they're drafted.

## Code prep

### Step 1: move lesson emails to Postmark (about 30 minutes; nothing changes for students)

- [ ] Add `django-anymail[postmark]`. Use the Postmark backend when `POSTMARK_SERVER_TOKEN` is set, and keep the SMTP and console fallbacks so local development still prints emails to the log.
- [ ] Add `POSTMARK_SERVER_TOKEN` and the webhook username and password to settings and `.env.example`. Update the README's email section.
- [ ] Tag each email type (confirm, reminder, follow-up, invite) so Postmark's stats show each one separately.
- [ ] Tests for both the configured and the unconfigured case.

### Step 2: bounces and spam complaints

- [x] A webhook page for Postmark, protected by the username and password from `.env`, that records hard bounces and spam complaints.
- [x] Show a warning on a Prospect or Student page when their email bounces, so you know a reminder didn't arrive.

### Step 3: groundwork for marketing email (part of the `leads` app)

- [ ] Send marketing through the Broadcast stream, kept separate from lesson emails.
- [ ] Postmark's unsubscribe webhook updates the lead's consent. Every marketing email has an unsubscribe link and the one-click unsubscribe header.
- [ ] A footer template with the postal address and the unsubscribe link.
- [ ] Sending stays in the 15-minute cron job, in batches, so no web request waits on Postmark.
- [ ] Extend `purge_old_prospects` (or add a similar command) for leads and learners who go quiet.

### Step 4: fixes needed before learner accounts

- [ ] Fix the `/book/` redirect (`scheduling/views_public.py`, `trial_book`): it sends anyone logged in who isn't the tutor to the paid lesson booking page. A learner must get the trial page.
- [ ] Change the login page's "username your tutor gave you" wording so it works for people who sign up themselves.

## Launch checks

- [ ] Send each email type to a Gmail and an Outlook address. Check it lands in the inbox and that "show original" reports DKIM, SPF and DMARC as passed.
- [x] Check deliverability with mail-tester.com, aiming for 9/10 or better. (mail.japanlang.com scored 10/10 on 2026-12-15.)
- [ ] Trigger a test bounce with Postmark's test address and confirm it shows on the site.
- [ ] Make sure clicking an unsubscribe link stops the sequence.
- [ ] After launch, keep Postmark's spam complaint rate well under 0.1%.

## Order

Start Postmark approval and the DNS records first, since they take the longest. Code step 1 can happen at the same time, and lesson emails switch over the day the account is approved. Steps 2–4 don't depend on approval.
