# Content audit: filler and promises to fix before launch

Checked on 22 December 2026: every public page, every email template, the four PDF guides and the home page hero copy.

## Must fix before launch

1. **The three testimonials are made up.** "Sam R." (the Yotsuba quote), "Priya K." and "Leo M." are sample text in `leads/profile.py`, and the file itself warns never to publish them as real. They show on the home page and the guide pages. Replace them with real quotes from students, or remove them: the section hides when the list is empty.
2. **The prices are samples.** "$50 per 60 minutes" and "4-lesson pack $180 (Save $20, use within a year)" are in `leads/profile.py`. They show on the home page and in the follow-up email sent after a trial lesson.
3. **Done (22 Dec): hidden along with the sample notes.** ~~The video placeholder is visible to visitors.~~ The tutor card says "▶ Your 30–90 second intro video goes here. Say hi, who you help and what a lesson feels like." It goes away once `video_url` is set in `leads/profile.py`. The alternative is to hide the box until there is a video.
4. **Done (22 Dec): `is_sample=False`.** ~~The dashed "Sample … edit in leads/profile.py" notes show on the live site.~~ Set `is_sample=False` in `leads/profile.py` once items 1 and 2 are done.
5. **The privacy page makes a promise the site doesn't keep.** `templates/privacy.html` says "If you book a trial but don't go on to take lessons, we delete your details after 12 months." Automatic deletion isn't built; it's on hold. Either soften the wording or build the deletion.

## Promises about the weekly lesson email, which doesn't exist yet

6. Three places offer it:
   - the sign-up and guide checkbox: "Send me one short Japanese lesson a week (coming soon)" (`leads/consent.py`)
   - the download page: "Want one short Japanese lesson a week? Free, starting soon." (`templates/leads/thanks.html`)
   - the guide confirmation email: "You can say yes on the download page." (`templates/leads/emails/confirm.*`)

   "Coming soon" is honest, but it collects sign-ups for something that's on hold. Decide whether to keep it or hide it.

## The PDF guides

7. **All four guides still promise a plan.** The last page of each, under "In a free 15-minute trial lesson we'll:", contradicts the "no plan" change already made on the site:
   - `lead-magnets/magnets/content/kana.py`: "Make a plan for katakana and your first 100 words"
   - `lead-magnets/magnets/content/role.py`: "Make a plan that uses the manga you love to get you there faster"
   - `lead-magnets/magnets/content/sfx.py`: "Make a plan to get you reading manga in Japanese"
   - `lead-magnets/magnets/content/words.py`: "Make a plan to get you reading manga in Japanese"

   Suggested fix: change each to "See if we're a good fit", then rebuild the PDFs with `python3 lead-magnets/build.py`.
8. **Check the social handle.** `@japanlang_official` (`lead-magnets/magnets/brand.py`) is printed on every PDF page. Confirm it's the real account.
9. Already correct: page counts (10 each), "50 sound effects" and "100 words" all match the actual PDFs.

## Please confirm these are true

10. **Credentials:** "JLPT N1", "200+ lessons taught" and "50+ Japanese novels read" (`leads/profile.py`). They appear in the hero, the tutor card and the hero note.
11. **The hero line:** "Real lines from real manga, explained by Justin, who learned them the same way." (`templates/leads/landing.html`). It claims you learned through manga. If that isn't accurate, change it back to "who went from zero to fluent."

## Checked and fine

- All booking, reminder, follow-up, account and password emails.
- The trial and flashcard pages, the 404 page and the email footer tagline.
- The names "Mia Tanaka" and "example.com" appear only in the email previews on the dashboard (`scheduling/email_preview.py`, `scheduling/account_previews.py`), never in sent emails.

## Ready to do without new details

- Replace "plan" with "See if we're a good fit" in all four PDFs and rebuild them (item 7).
- Soften the 12-month deletion line on the privacy page (item 5).

The testimonials, prices and credentials need real details from you.
