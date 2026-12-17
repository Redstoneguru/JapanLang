"""One person across their records (accounts/identity.py): which trial bookings and guide
requests belong to an account, and when they get linked to it."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.identity import Person, link_to, link_to_owner, owner_of
from accounts.models import User
from leads.models import Lead
from scheduling.models import Lesson, Prospect

pytestmark = pytest.mark.django_db


def account(email="mia@gmail.com", confirmed=True, role=User.Role.LEARNER, username="mia") -> User:
    user = User.objects.create_user(username, email=email, password="pw", role=role)
    if confirmed:
        user.confirm_email()
    return user


def booking(email="mia@gmail.com", status=Lesson.Status.SCHEDULED, **extra) -> Prospect:
    prospect = Prospect.objects.create(name="Mia", email=email, **extra)
    start = timezone.now() + timedelta(days=2)
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                          status=status, prospect=prospect, hold_until=timezone.now() + timedelta(minutes=30))
    return prospect


def guide_request(email="mia@gmail.com", guide="kana") -> Lead:
    return Lead.objects.create(email=email, first_name="Mia", guide=guide)


# ---------- owner_of ----------
def test_the_owner_is_the_confirmed_account_reaching_that_inbox():
    user = account("mia@gmail.com")
    assert owner_of("M.ia+trial@googlemail.com") == user


def test_an_unconfirmed_account_owns_nothing():
    account(confirmed=False)
    assert owner_of("mia@gmail.com") is None


def test_the_tutor_owns_nothing():
    account(role=User.Role.TUTOR)
    assert owner_of("mia@gmail.com") is None


# ---------- linking ----------
def test_a_confirmed_record_joins_the_owner():
    user, prospect = account(), booking("m.i.a@gmail.com")
    link_to_owner(prospect)
    prospect.refresh_from_db()
    assert prospect.account == user


def test_a_record_already_linked_stays_with_its_account():
    first = account("first@example.com", username="first")
    account("mia@gmail.com")
    prospect = booking(account=first)
    link_to_owner(prospect)
    prospect.refresh_from_db()
    assert prospect.account == first


def test_link_to_never_takes_a_record_from_another_account():
    first, second = account("first@example.com", username="first"), account()
    lead = guide_request()
    link_to(lead, first)
    link_to(lead, second)
    lead.refresh_from_db()
    assert lead.account == first


def test_link_proved_links_everything_under_the_address():
    user = account()
    prospect, lead = booking("mia+x@gmail.com"), guide_request("M.ia@gmail.com")
    Person(user).link_proved()
    assert Prospect.objects.get(pk=prospect.pk).account == user
    assert Lead.objects.get(pk=lead.pk).account == user


def test_link_proved_does_nothing_for_an_unconfirmed_account():
    user, prospect = account(confirmed=False), booking()
    Person(user).link_proved()
    assert Prospect.objects.get(pk=prospect.pk).account is None


def test_link_inbox_links_an_old_address():
    user = account("new@example.com")
    lead = guide_request("old@example.com")
    Person(user).link_inbox("old@example.com")
    assert Lead.objects.get(pk=lead.pk).account == user


# ---------- what's theirs ----------
def test_a_confirmed_account_has_its_linked_records_and_those_under_its_address():
    user = account()
    linked, by_email = booking("old@example.com", account=user), booking("m.ia@gmail.com")
    booking("ben@gmail.com")
    assert set(Person(user).prospects()) == {linked, by_email}


def test_an_unconfirmed_account_has_only_its_linked_records():
    user = account(confirmed=False)
    linked = booking(account=user)
    booking()
    assert list(Person(user).prospects()) == [linked]


def test_a_students_converted_bookings_are_theirs():
    user = account(confirmed=False, role=User.Role.STUDENT)
    converted = booking("other@example.com", student=user)
    assert list(Person(user).prospects()) == [converted]


def test_trials_are_the_lessons_of_their_bookings():
    user = account(confirmed=False)
    prospect = booking(account=user)
    assert list(Person(user).trials()) == list(prospect.lessons.all())


def test_leads_follow_the_same_rule():
    user = account(confirmed=False)
    mine = guide_request(guide="kana")
    link_to(mine, user)
    guide_request(guide="numbers")
    assert list(Person(user).leads()) == [mine]


# ---------- becoming a student ----------
def test_take_trials_moves_every_booking_and_its_lessons():
    user = account()
    old, current = booking("old@example.com", account=user), booking("mia@gmail.com")
    Person(user).take_trials()
    for prospect in (old, current):
        prospect.refresh_from_db()
        assert prospect.student == user and prospect.status == Prospect.Status.STUDENT
    assert Lesson.objects.filter(student=user).count() == 2
