"""What each follow-up email contains: the right stream and sender, the unsubscribe link and
header, the postal address, and a trial link that still credits the post that brought them."""

from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest

from accounts.models import User
from config.branded_email import html_part
from leads.follow_up import STEPS
from leads.follow_up_email import FollowUpEmail, cards_studied, tip_template, trial_url

from .conftest import make_lead, review

pytestmark = pytest.mark.django_db
ADDRESS = "JapanLang, PO Box 1, Springfield"


@pytest.fixture(autouse=True)
def mail_settings(settings):
    settings.POSTAL_ADDRESS = ADDRESS
    settings.BROADCAST_FROM_EMAIL = "JapanLang <hello@news.example.com>"
    settings.REPLY_TO_EMAIL = "me@example.com"


@pytest.fixture
def lead():
    return make_lead(utm_source="instagram", utm_medium="dm", utm_campaign="sfx-1")


def build(lead, day=1):
    return FollowUpEmail(lead, next(s for s in STEPS if s.day == day)).message()


@pytest.mark.parametrize("step", STEPS, ids=lambda s: s.template)
def test_every_email_has_both_parts_the_trial_link_and_a_way_out(lead, step):
    msg = FollowUpEmail(lead, step).message()
    for body in (msg.body, html_part(msg)):
        assert "/book/?" in body and "/free/unsubscribe/" in body and ADDRESS in body
    assert msg.subject == step.subject_for(lead.guide) and msg.tags == [f"follow-up-day-{step.day}"]


def test_sent_from_the_news_address_with_replies_to_the_tutor(lead):
    msg = build(lead)
    assert msg.from_email == "JapanLang <hello@news.example.com>" and msg.reply_to == ["me@example.com"]


def test_one_click_unsubscribe_headers(lead):
    headers = build(lead).extra_headers
    assert headers["List-Unsubscribe"].startswith("<http") and "/free/unsubscribe/" in headers["List-Unsubscribe"]
    assert headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"


def test_the_trial_link_keeps_the_posts_tags(lead):
    query = parse_qs(urlparse(trial_url(lead, STEPS[3])).query)
    assert query["utm_source"] == ["instagram"] and query["utm_campaign"] == ["sfx-1"]
    assert query["utm_medium"] == ["email-day-7"]


def test_an_untagged_lead_is_tagged_as_email():
    query = parse_qs(urlparse(trial_url(make_lead(), STEPS[0])).query)
    assert query["utm_source"] == ["email"] and query["utm_campaign"] == ["follow-up"]


def test_day_one_names_their_guide(lead):
    assert "Manga Sound Effects Decoded" in build(lead).body


@pytest.mark.parametrize("guide, words, subject", [
    ("learn-hiragana", "ぬ (nu)", "The 3 hiragana pairs everyone mixes up"),
    ("manga-sound-effects", "ドキッ", "The one-letter trick for manga sound effects"),
    ("manga-vs-real-japanese", "俺 (ore)", "The manga word for \"I\" to avoid in real life"),
    ("top-100-manga-words", "大丈夫 (daijoubu)", "The manga word that also means \"no thanks\""),
])
def test_day_one_has_a_tip_and_subject_for_each_guide(guide, words, subject):
    msg = build(make_lead(guide=guide))
    assert words in msg.body and words in html_part(msg) and msg.subject == subject


def test_a_guide_without_its_own_tip_gets_the_hiragana_one():
    assert tip_template("some-new-guide").endswith("tips/learn-hiragana")


@pytest.mark.parametrize("day", [1, 3, 5])
def test_value_emails_mention_the_trial_only_in_a_ps(lead, day):
    msg = build(lead, day)
    assert "P.S." in msg.body and "Book a free 15-minute trial" not in html_part(msg)


@pytest.mark.parametrize("day", [7, 10, 14])
def test_trial_emails_have_the_one_button(lead, day):
    html = html_part(build(lead, day))
    assert html.count("Book a free 15-minute trial") == 1 and "P.S." not in html


def test_follow_ups_use_the_plain_layout_without_a_headline(lead):
    assert "<h1" not in html_part(build(lead, 7))


def test_day_five_invites_new_people_to_the_flashcards(lead):
    assert "Try them free" in build(lead, 5).body


def test_day_five_tells_a_learner_their_progress(lead, hiragana):
    user = User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.LEARNER)
    review(user, hiragana.cards.first())
    body = build(lead, 5).body
    assert "already got a free flashcard account" in body and "studied 1 card so far" in body


def test_day_seven_has_the_testimonial(lead):
    assert "Rick" in build(lead, 7).body


def test_day_ten_answers_the_usual_worries_with_prices(lead):
    body = build(lead, 10).body
    assert "isn't good enough yet" in body and "nervous about speaking" in body
    assert "$50" in body and "$180" in body


def test_cards_studied_counts_each_card_once(hiragana, learner):
    card = hiragana.cards.first()
    review(learner, card)
    review(learner, card)
    assert cards_studied(learner) == 1 and cards_studied(None) == 0


def test_sent_on_the_broadcast_mailer(lead):
    with mock.patch("django.core.mail.EmailMultiAlternatives.send", autospec=True) as send:
        assert FollowUpEmail(lead, STEPS[0]).send()
    assert send.call_args.kwargs == {"using": "broadcast"}
