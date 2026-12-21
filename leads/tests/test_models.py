from datetime import date

import pytest

from leads.models import FunnelCount, Lead, NudgeState

pytestmark = pytest.mark.django_db
UTM = {"utm_source": "tiktok", "utm_campaign": "sfx"}


def record(email="Mia@Example.com ", consent=False, utm=None, name="Mia"):
    return Lead.record(email, "manga-sound-effects", name, consent, utm or {})


def test_record_creates_a_lead_with_a_lowercased_email_and_utm_tags():
    lead = record(utm=UTM)
    assert (lead.email, lead.utm_source, lead.utm_campaign) == ("mia@example.com", "tiktok", "sfx")
    assert not lead.is_confirmed and not lead.marketing_consent


def test_asking_again_updates_the_same_lead_and_keeps_the_first_utm_tags():
    first = record(utm=UTM)
    again = record(email="mia@example.com", utm={"utm_source": "instagram"}, name="Mia T")
    assert again.pk == first.pk and Lead.objects.count() == 1
    assert again.utm_source == "tiktok" and again.first_name == "Mia T"


def test_a_different_guide_is_a_separate_lead():
    record()
    Lead.record("mia@example.com", "top-100-manga-words", "Mia", False, {})
    assert Lead.objects.count() == 2


def test_consent_only_counts_once_the_emailed_link_is_clicked():
    lead = record(consent=True)
    assert lead.consent_pending and not lead.marketing_consent
    lead.confirm()
    assert lead.marketing_consent and lead.consent_at is not None and not lead.consent_pending


def test_not_ticking_the_box_later_keeps_an_earlier_yes():
    first = record(consent=True)
    first.confirm()
    again = record(consent=False)
    again.confirm()
    assert again.marketing_consent and again.consent_at == first.consent_at


def test_a_stranger_cant_turn_on_consent_or_rename_a_confirmed_lead():
    lead = record()
    lead.confirm()
    again = record(name="Someone else", consent=True)
    assert not again.marketing_consent and again.consent_pending and again.first_name == "Mia"


def test_clicking_a_new_link_on_a_confirmed_lead_applies_the_new_yes():
    lead = record()
    lead.confirm()
    again = record(consent=True)
    again.confirm()
    assert again.marketing_consent and not again.consent_pending


def test_a_box_ticked_after_saying_yes_changes_nothing():
    lead = record(consent=True)
    lead.confirm()
    assert not record(consent=True).consent_pending


def test_confirm_sets_the_time_once():
    lead = record()
    lead.confirm()
    when = lead.confirmed_at
    lead.confirm()
    lead.refresh_from_db()
    assert lead.is_confirmed and lead.confirmed_at == when


def test_funnel_counts_add_up_per_day_and_event():
    for _ in range(3):
        FunnelCount.add(FunnelCount.Event.PICKED_DECKS)
    FunnelCount.add(FunnelCount.Event.SIGNED_UP_WITH_PICKS)
    counts = dict(FunnelCount.objects.values_list("event", "count"))
    assert counts == {"picked_decks": 3, "signed_up_with_picks": 1}


# ---------- FunnelCount with campaigns, and NudgeState ----------
def test_funnel_counts_are_kept_per_campaign_in_lower_case():
    FunnelCount.add(FunnelCount.Event.VISIT, {"utm_source": "TikTok", "utm_campaign": "sfx"})
    FunnelCount.add(FunnelCount.Event.VISIT, {"utm_source": "tiktok", "utm_campaign": "sfx"})
    FunnelCount.add(FunnelCount.Event.VISIT)
    rows = {(r.utm_source, r.utm_campaign): r.count for r in FunnelCount.objects.all()}
    assert rows == {("tiktok", "sfx"): 2, ("", ""): 1}


def test_nudge_state_allows_one_kind_a_day(learner):
    state, today = NudgeState.for_user(learner), date(2026, 12, 14)
    assert state.may_show("home", today)
    state.record("progress", today)
    assert not state.may_show("home", today) and state.may_show("progress", today, repeatable=True)
    assert not state.may_show("session-end", today, repeatable=True)
    assert state.may_show("home", date(2026, 12, 15))


def test_nudge_state_remembers_each_milestone_once(learner):
    state = NudgeState.for_user(learner)
    state.record("milestone-x", date(2026, 12, 14), milestone="x")
    state.record("milestone-x", date(2026, 12, 15), milestone="x")
    assert NudgeState.for_user(learner).milestones == ["x"]


def test_a_blank_name_never_wipes_an_earlier_one():
    record()
    assert record(email="mia@example.com", name="").first_name == "Mia"


def test_a_lead_without_a_name_reads_as_its_email():
    assert str(record(name="")) == "<mia@example.com> · manga-sound-effects"
