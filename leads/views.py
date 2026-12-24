"""Public pages for social traffic: the home page for the link in the bio, a page to
get each free PDF guide, the confirm link from the email, the download, and the
"what's next" page that each PDF's last page links to."""

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.identity import link_to_owner
from accounts.proved_email import ProvedEmail
from accounts.trial_cards import TRIAL_SIZE
from accounts.verification import confirm_email_owner, confirm_signed_in_owner, confirmed_message
from config import bot_check
from scheduling.models import BookingSettings
from scheduling.remembered_trial import remembered_trial

from .confirm import expired_lead, lead_for_code
from .emails import send_confirmation
from .forms import GuideRequestForm, RepeatGuideForm
from .guides import GUIDES, Guide, find_guide
from .limits import RateLimit
from .models import Lead
from .newsletter import should_ask, subscribe
from .profile import TUTOR
from .remembered_lead import remember_lead
from .repeat_guide import RepeatGuide
from .showcase import demo_cards, library_decks
from .tracking import count_visit, remember_utm, utm_for

REQUESTS = RateLimit("guide-requests", per_hour=30)  # per connection: people on one mobile network can share an address
SENT_TO = "guide_sent_to"


def _page(request, template: str, status: int = 200, **context):
    """Every public page knows the trial length, the tutor and the other guides to offer."""
    context.setdefault("guides", GUIDES)
    context["tutor"] = TUTOR
    context["trial_minutes"] = BookingSettings.load().trial_minutes
    context["my_trial"] = remembered_trial(request)
    return render(request, template, context, status=status)


def _others(guide: Guide) -> list[Guide]:
    return [g for g in GUIDES if g.slug != guide.slug]


def landing(request):
    count_visit(request)
    remember_utm(request)
    return _page(request, "leads/landing.html", decks=library_decks(), demo_cards=demo_cards(), trial_size=TRIAL_SIZE)


def guide_page(request, slug):
    guide = find_guide(slug)
    count_visit(request)
    remember_utm(request)
    repeat = RepeatGuide(request)
    if repeat.offered:
        return _repeat_guide(request, guide, repeat)
    form = GuideRequestForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and _take_request(request, form, guide):
        return redirect("guide_sent", slug=slug)
    return _page(request, "leads/guide.html", guide=guide, form=form, guides=_others(guide))


def _repeat_guide(request, guide: Guide, repeat: RepeatGuide):
    """They confirmed a guide in this browser: "Get it now" goes straight to the download."""
    form = RepeatGuideForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        lead = repeat.give(guide, form.cleaned_data["marketing_consent"])
        return redirect("guide_thanks", token=lead.token)
    return _page(request, "leads/guide.html", guide=guide, form=form, known=repeat.lead, guides=_others(guide))


def _take_request(request, form, guide: Guide) -> bool:
    """Saves the lead and emails the link. Bots are quietly shown the same success page."""
    if form.is_bot():
        return True
    refusal = _refusal(request)
    if refusal:
        form.add_error(None, refusal)
        return False
    data = form.cleaned_data
    lead = Lead.record(data["email"], guide.slug, "", data["marketing_consent"], utm_for(request))
    send_confirmation(lead, guide)
    request.session[SENT_TO] = lead.email
    return True


def _refusal(request) -> str:
    """Why this request can't go ahead (failed bot check, too many from one connection), or ""."""
    if not bot_check.passes(request):
        return bot_check.FAILED
    if not REQUESTS.allows(request):
        return "Sorry, too many requests from your connection. Please try again later."
    return ""


def guide_sent(request, slug):
    guide = find_guide(slug)
    return _page(request, "leads/sent.html", guide=guide, email=request.session.get(SENT_TO, ""))


def confirm(request, code):
    """The emailed link. Like the trial confirmation, a script presses the button as the
    page opens, so link checkers that open every link in an email can't confirm anything."""
    lead = lead_for_code(code)
    if lead is None:
        old = expired_lead(code)
        return _page(request, "leads/confirm.html", lead=None, signup=bool(old and old.guide == Lead.APP_SIGNUP), status=404)
    if request.method == "POST" or lead.is_confirmed:
        lead.confirm()
        joined = _confirm_account(request, lead)
        link_to_owner(lead)  # a confirmed account with this address now has this request
        return _after_confirm(request, lead, joined)
    guide = None if lead.guide == Lead.APP_SIGNUP else find_guide(lead.guide)
    return _page(request, "leads/confirm.html", lead=lead, guide=guide)


def _confirm_account(request, lead: Lead) -> bool:
    """A sign-up's welcome link is the account's own; a guide link only counts for the logged-in
    account. True if confirming made them a student."""
    if lead.guide == Lead.APP_SIGNUP:
        return confirm_email_owner(lead.email)
    return confirm_signed_in_owner(request, lead.email)


def _after_confirm(request, lead: Lead, joined: bool = False):
    """PDF leads get their download; learners who signed up go back to their flashcards."""
    if joined or lead.guide == Lead.APP_SIGNUP:
        messages.success(request, confirmed_message(joined))
    if lead.guide != Lead.APP_SIGNUP:
        return _guide_confirmed(request, lead)
    return redirect("home")


def _guide_confirmed(request, lead: Lead):
    """This browser opened a link sent to the inbox: the next guide is one click, and signing
    up here with that address needn't confirm it again (accounts/proved_email.py)."""
    ProvedEmail(request).remember(lead.email)
    response = redirect("guide_thanks", token=lead.token)
    remember_lead(response, lead)
    return response


def _confirmed(token) -> tuple[Lead, Guide]:
    lead = get_object_or_404(Lead, token=token, confirmed_at__isnull=False)
    return lead, find_guide(lead.guide)


def thanks(request, token):
    lead, guide = _confirmed(token)
    return _page(request, "leads/thanks.html", lead=lead, guide=guide, guides=_others(guide),
                 ask_newsletter=should_ask(lead))


@require_POST
def join_newsletter(request, token):
    """The one-click yes on the download page."""
    lead, _ = _confirmed(token)
    subscribe(lead)
    messages.success(request, "You're on the list. We'll send you a few short tips by email.")
    return redirect("guide_thanks", token=lead.token)


def download(request, token):
    _, guide = _confirmed(token)
    if not guide.pdf_path.exists():
        raise Http404("The PDF hasn't been built yet")
    return FileResponse(guide.pdf_path.open("rb"), filename=guide.filename, content_type="application/pdf")


def next_steps(request, slug):
    """Linked from the last page of each PDF."""
    guide = find_guide(slug)
    count_visit(request)
    remember_utm(request)
    return _page(request, "leads/next.html", guide=guide, guides=_others(guide))
