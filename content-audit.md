# Content audit: what's left before launch

First checked on 22 December 2026: every public page, every email template, the four PDF guides and the home page hero copy. Updated the same day after your decisions.

## Still to do

1. **Intro video.** The tutor card has room for a 30–90 second video, now hidden until you add one. Set `video_url` in `leads/profile.py` (a YouTube embed link) and it appears in the card on the home page.
2. **A bigger photo, if you have one.** `static/img/tutor.jpg` is 400×400. It's fine at its current small sizes, but a landscape photo around 1600px wide would hold up anywhere a larger photo is used later.
3. **Rick's testimonial details.** The quote is his own words, trimmed with "…". Check he's happy to be named as "Rick" with "Studying with Justin for a few months" under it (`leads/profile.py`).

## Decided and done

| Item | What happened |
| --- | --- |
| Made-up testimonials | Replaced with Rick's real testimonial, trimmed to two sentences of his own words, in a single-quote layout. |
| Prices | Confirmed as real. The "Sample prices" note is removed. |
| Dashed "Sample" notes | Hidden (`is_sample=False`), along with the video placeholder. |
| Privacy promise | Softened on the privacy page and the booking page: "we don't keep your details longer than we need them, and we'll delete them whenever you ask." **Correction:** the 12-month deletion *was* already built. `purge_old_prospects` runs daily at 4:00, so the old wording was true. It's softer now, as you asked. You can restore it any time. |
| Weekly lesson email ("coming soon") | Kept as is. |
| "Plan" promises in the PDFs | All four guides now say "See if we're a good fit". Rebuilt, still 10 pages each. A test stops "plan" coming back. |
| Instagram handle `@japanlang_official` | Confirmed correct. |
| JLPT N1 | Marked with *, explained in a footnote at the bottom of the home page. |
| Hero line claiming you learned from manga | Now: "Real lines from real manga, explained one-to-one by Justin, who went from zero to fluent." |

## Checked and fine

- All booking, reminder, follow-up, account and password emails.
- The trial and flashcard pages, the 404 page and the email footer tagline.
- The names "Mia Tanaka" and "example.com" appear only in the email previews on the dashboard, never in sent emails.
- PDF page counts, "50 sound effects" and "100 words" all match the PDFs.
