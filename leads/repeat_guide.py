"""Another free guide for someone who already confirmed one in this browser: one click,
no form and no second confirmation email (they've proved the inbox is theirs)."""

from accounts.identity import link_to_owner

from .guides import Guide
from .models import Lead
from .remembered_lead import remembered_lead
from .tracking import utm_for

OTHER_EMAIL = "other"  # ?other=1 on a guide page: the full form, for a different email


class RepeatGuide:
    def __init__(self, request):
        self.request = request
        self.lead = remembered_lead(request)

    @property
    def offered(self) -> bool:
        return self.lead is not None and not self.request.GET.get(OTHER_EMAIL)

    def give(self, guide: Guide, consent: bool) -> Lead:
        """The guide's lead under the remembered address, confirmed already. A ticked box counts
        at once, as it would after the emailed link: this browser opened one."""
        lead = Lead.record(self.lead.email, guide.slug, self.lead.first_name, consent, utm_for(self.request))
        lead.confirm()
        link_to_owner(lead)
        return lead
