from django import forms

from config.person_names import no_web_addresses

from .consent import LABEL as CONSENT_LABEL


class GuideRequestForm(forms.Form):
    first_name = forms.CharField(max_length=60, label="First name", validators=[no_web_addresses])
    email = forms.EmailField(label="Email", help_text="We'll email you a link to download the guide.")
    marketing_consent = forms.BooleanField(
        required=False, label=CONSENT_LABEL,
    )
    # Hidden from people; bots tend to fill every field.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    def is_bot(self) -> bool:
        return bool(self.cleaned_data.get("website"))


class RepeatGuideForm(forms.Form):
    """Get it now, for a visitor whose earlier guide was confirmed in this browser (leads/repeat_guide.py)."""

    marketing_consent = forms.BooleanField(required=False, label=CONSENT_LABEL)
