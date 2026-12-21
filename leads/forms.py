from django import forms

from .consent import LABEL as CONSENT_LABEL


class GuideRequestForm(forms.Form):
    """Email only: every extra field costs sign-ups, and the guide doesn't need a name."""

    email = forms.EmailField(
        label="Email", help_text="We'll email you a link to download the guide.",
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "Your email address"}),
    )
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
