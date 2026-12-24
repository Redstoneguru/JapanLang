from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import User
from leads.models import Lead
from flashcards.models import Deck, Review
from scheduling.models import Lesson, Prospect


@pytest.fixture(autouse=True)
def clear_rate_limits():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def pdf_dir(tmp_path, settings):
    """A folder with a fake PDF for every guide."""
    from leads.guides import GUIDES
    settings.LEAD_MAGNET_PDF_DIR = tmp_path
    for guide in GUIDES:
        (tmp_path / guide.filename).write_bytes(b"%PDF-1.4 fake")
    return tmp_path


# ---------- people, decks and trials for the nudge and funnel tests ----------
@pytest.fixture
def learner(db):
    return User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER,
                                    display_name="Mia")


@pytest.fixture
def returning_learner(learner, hiragana):
    """A learner past their sign-up day who has studied a card: the home bar may show."""
    return make_returning(learner, hiragana)


def make_returning(user, deck):
    User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=2))
    review(user, deck.cards.first())
    user.refresh_from_db()
    return user


@pytest.fixture
def tutor(db):
    return User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)


@pytest.fixture
def hiragana(db):
    deck = Deck.objects.create(title="Hiragana", is_library=True, is_default=True)
    for front in ("あ", "い"):
        deck.cards.create(front=front, back="?")
    return deck


def make_trial(email: str, start, status="scheduled", **prospect):
    """A trial for this email, starting at `start` (15 minutes long)."""
    p = Prospect.objects.create(name=prospect.pop("name", "Mia"), email=email, **prospect)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=status, prospect=p, hold_until=timezone.now() + timedelta(minutes=30))


def review(user, card, when=None):
    return Review.objects.create(student=user, card=card, deck=card.deck, rating=Review.Rating.GOOD,
                                 reviewed_at=when or timezone.now())


def make_lead(email="kai@example.com", guide="manga-sound-effects", days_ago=0.0, consent=True, confirmed=True,
              now=None, **extra):
    """A free-guide lead who confirmed and said yes to email `days_ago` days before `now`."""
    said_yes = (now or timezone.now()) - timedelta(days=days_ago)
    return Lead.objects.create(email=email, guide=guide, marketing_consent=consent, consent_at=said_yes if consent else None,
                               confirmed_at=said_yes if confirmed else None, **extra)
