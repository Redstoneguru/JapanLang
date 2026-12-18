"""The marketing tickbox says the same thing, the same way, on every form that has it."""

import pytest
from django.urls import reverse

from accounts.forms import LearnerSignupForm
from leads.consent import BENEFIT, LABEL, WAY_OUT
from leads.forms import GuideRequestForm

pytestmark = pytest.mark.django_db
OLD = "lessons and tips"


def test_the_label_is_the_benefit_then_the_way_out():
    assert LABEL == "Send me one short Japanese lesson a week (coming soon). Unsubscribe anytime."
    assert LABEL == f"{BENEFIT} {WAY_OUT}"


def test_both_forms_use_the_shared_label():
    assert GuideRequestForm().fields["marketing_consent"].label == LABEL
    assert LearnerSignupForm().fields["marketing_consent"].label == LABEL


@pytest.mark.parametrize("url", [reverse("guide_page", args=["manga-sound-effects"]), reverse("signup")])
def test_each_form_shows_the_bold_benefit_and_muted_way_out_unticked(client, url):
    page = client.get(url).content.decode()
    assert f'<b>{BENEFIT}</b> <span class="muted">{WAY_OUT}</span>' in page
    box = page.split('name="marketing_consent"')[1].split(">")[0]
    assert "checked" not in box and OLD not in page and "(optional)" not in page


def test_the_privacy_page_matches(client):
    page = client.get(reverse("privacy")).content.decode()
    assert "whether you asked for the weekly lesson" in page and OLD not in page
