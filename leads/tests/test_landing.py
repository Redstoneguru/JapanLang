"""The home page, ordered by readiness: free trial, then flashcards, then a free guide."""

import dataclasses

import pytest
from django.urls import reverse
from django.utils.html import escape

from accounts.trial_cards import TRIAL_SIZE
from leads import views
from leads.profile import TUTOR, Testimonial

pytestmark = pytest.mark.django_db
SLUG = "manga-sound-effects"


def home(client) -> str:
    return client.get("/").content.decode()


@pytest.fixture
def real_profile(monkeypatch):
    """The profile once the tutor has filled in their own details."""
    tutor = dataclasses.replace(TUTOR, is_sample=False, video_url="https://www.youtube.com/embed/abc")
    monkeypatch.setattr(views, "TUTOR", tutor)
    return tutor


def test_the_trial_button_comes_before_the_flashcards_and_guides(client):
    page = home(client)
    trial = page.index("Book a Free 15-Min Lesson")
    assert trial < page.index("free flashcards →") < page.index("Just browsing? Take a free guide")


def test_the_hero_picture_comes_before_the_flashcards(client):
    page = home(client)
    assert page.index("hero-art") < page.index("Read hiragana in a week")


def test_testimonials_credentials_and_prices_are_shown(client):
    page = home(client)
    for text in (TUTOR.testimonials[0].name, TUTOR.credentials[0], TUTOR.plans[0].price, "Most popular"):
        assert text in page


def test_trial_links_say_they_came_from_the_home_page(client):
    assert f'{reverse("trial_book")}?from=Home%20page' in home(client)


def test_sample_details_are_labelled_with_where_to_edit_them(client, monkeypatch):
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, is_sample=True))
    page = home(client)
    assert "Sample photo and intro" in page and "leads/profile.py" in page
    assert "Sample prices" not in page  # the prices are real


def test_real_details_hide_the_sample_labels_and_embed_the_video(client, real_profile):
    page = home(client)
    assert "sample-note" not in page and "intro video goes here" not in page
    assert f'src="{real_profile.video_url}"' in page


def test_guide_pages_show_a_compact_intro_without_the_video(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert escape(TUTOR.hook) in page and "tutor-video" not in page and "credentials" not in page


def test_the_header_offers_a_free_trial_to_visitors(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert f'{reverse("trial_book")}?from=Site%20header' in page


def test_the_visitor_header_marks_what_phones_can_drop(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert 'class="userbox guest"' in page and 'class="guest-start"' in page
    assert '<span>Free Trial<span class="wide-only"> Lesson</span></span>' in page


def test_check_your_inbox_offers_flashcards_before_the_trial(client):
    page = client.get(reverse("guide_sent", args=[SLUG])).content.decode()
    assert page.index("try the free flashcards") < page.index("Or go straight to a free lesson")


def showcase(page: str) -> str:
    section = page[page.index('class="flashcards-showcase'):]
    return section[:section.index("</section>")]


def test_the_flashcards_button_offers_cards_with_no_sign_up(client):
    section = showcase(home(client))
    assert f"Try {TRIAL_SIZE} cards now, no sign-up" in section and f'href="{reverse("start")}"' in section
    assert "Create a free account" not in section


def test_the_demo_leads_on_to_real_cards_after_a_flip(client):
    section = showcase(home(client))
    assert 'id="demo-next"' in section and f"Keep going with {TRIAL_SIZE} real cards" in section
    assert 'class="demo-next is-waiting" id="demo-next"' in section  # space kept, so showing it moves nothing
    assert section.index('class="demo"') < section.index('class="showcase-rest"')


def test_the_flashcards_section_does_not_push_lessons(client):
    assert "A lesson gets you saying them" not in showcase(home(client))


def test_the_hero_is_short_with_one_main_action(client):
    section = hero(home(client))
    assert f"explained one-to-one by {TUTOR.first_name}, who went from zero to fluent." in section
    assert "learned them the same way" not in section
    assert section.count('class="btn') == 1 and "Free · 15 minutes · no payment or account" in section
    assert "kicker" not in section and "Start Free with Flashcards" not in section


def test_the_hero_offers_flashcards_as_a_lighter_link(client):
    section = hero(home(client))
    assert f'class="hero-secondary" href="{reverse("start")}">or try {TRIAL_SIZE} free flashcards' in section
    assert section.index("Book a Free 15-Min Lesson") < section.index("hero-secondary")


def tutor_card(page: str) -> str:
    card = page[page.index('class="tutor-intro'):]
    return card[:card.index('class="sample-note') if "sample-note" in card else len(card)]


def hero(page: str) -> str:
    section = page[page.index('class="hero hero-panel'):]
    return section[:section.index("</section>")]


def test_the_hero_teaches_a_line_signed_by_you(client):
    section = hero(home(client))
    assert '<span lang="ja">大丈夫？</span>' in section and "<b>daijoubu?</b>" in section
    assert f"{TUTOR.first_name}'s note · {TUTOR.credentials[0]}" in section
    assert "\u00a0· ".join(TUTOR.credentials) in section


def test_phones_get_the_headline_then_the_panel_then_the_action(client):
    section = hero(home(client))
    assert section.index("<h1>") < section.index('class="hero-art"') < section.index("Book a Free 15-Min Lesson")


def test_the_hero_without_a_photo_signs_the_note_by_name(client, monkeypatch):
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, photo=""))
    section = hero(home(client))
    assert "<img" not in section and f"{TUTOR.first_name}" in section and "Book a Free 15-Min Lesson" in section


def test_the_tutor_card_follows_the_hero(client):
    page = home(client)
    card = tutor_card(page)
    assert page.index('class="hero-art"') < page.index('class="tutor-intro panel full"')
    assert f"Hi, I'm {TUTOR.name}" in card and escape(TUTOR.hook) in card
    assert "intro video goes here" not in page  # the placeholder is a sample note too


def test_the_intro_video_shows_once_in_the_card(client, real_profile):
    page = home(client)
    assert page.count(f'src="{real_profile.video_url}"') == 1


def test_guide_pages_keep_their_tutor_card(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    card = tutor_card(page)
    assert "hero-portrait" not in page and f"Hi, I'm {TUTOR.name}" in card
    assert f'class="tutor-headline">{TUTOR.headline}' in card and escape(TUTOR.hook) in card


def test_page_ends_on_one_bold_trial_band(client):
    page = home(client)
    band = page[page.index('class="closing-cta"'):]
    band = band[:band.index("</section>")]
    assert "Ready to say it out loud?" in band and "Book your free lesson" in band
    assert "?from=Home%20page" in band and "<ol" not in band


def test_closing_band_comes_last_before_the_log_in_line(client):
    page = home(client)
    assert page.index('class="closing-cta"') > page.index('id="guides"')
    assert page.index('class="closing-cta"') < page.index("Already have an account?")


def test_trial_steps_are_listed_once(client):
    assert home(client).count("Find your level") == 1


def trial_pitch(page: str) -> str:
    section = page[page.index('class="trial-pitch'):]
    return section[:section.index("</section>")]


def test_the_home_trial_pitch_is_short_and_names_the_call_length(client):
    pitch = trial_pitch(home(client))
    assert "-minute call</h2>" in pitch and "No account, no payment" not in pitch
    assert pitch.count("<li>") == 3 and "See if we're a good fit" in pitch


def test_no_template_comment_shows_on_the_page(client):
    page = home(client)
    assert "{#" not in page and "#}" not in page and "Optional: heading" not in page


def test_the_home_page_promises_no_plan_from_the_short_free_call(client):
    page = home(client)
    assert "plan custom to you" not in page and "Leave with your plan" not in page


def test_other_pages_keep_the_no_payment_line(client):
    page = client.get(reverse("guide_sent", args=[SLUG])).content.decode()
    assert "No account, no payment" in trial_pitch(page)


def test_no_jlpt_claim_and_novels_lead_the_credentials(client):
    page = home(client)
    assert "JLPT" not in page and "landing-footnote" not in page
    assert TUTOR.credentials[0] == "50+ Japanese novels read"


def test_a_footnote_is_shown_at_the_bottom(client, monkeypatch):
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, footnote="A note about a starred fact."))
    page = home(client)
    footnote = page[page.index('class="faint landing-footnote"'):]
    assert escape("* A note about a starred fact.") in footnote
    assert page.index("Already have an account?") < page.index("landing-footnote")


def test_no_footnote_without_one(client, monkeypatch):
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, footnote=""))
    assert "landing-footnote" not in home(client)


def quotes_section(page: str) -> str:
    start = page.index('<section class="testimonials">')
    return page[start:page.index("</section>", start)]


def test_one_testimonial_gets_the_section_as_a_letter(client):
    section = quotes_section(home(client))
    item = TUTOR.testimonials[0]
    assert 'class="testimonial-feature"' in section and "testimonial-grid" not in section
    assert section.count("<p>") == len(item.paragraphs()) and f"<b>{item.name}</b>" in section
    assert f"<mark>{escape(item.highlight)}</mark>" in section and section.count("“") == 1


def test_several_testimonials_share_a_grid(client, monkeypatch):
    two = (Testimonial("Great", "A.", "x"), Testimonial("Fun", "B.", "y"))
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, testimonials=two))
    section = quotes_section(home(client))
    assert "testimonial-grid" in section and "testimonial-feature" not in section and "What students say" in section


def test_no_testimonials_means_no_section(client, monkeypatch):
    monkeypatch.setattr(views, "TUTOR", dataclasses.replace(TUTOR, testimonials=()))
    assert 'class="testimonials"' not in home(client)
