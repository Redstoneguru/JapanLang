from django import forms


class GuideRequestForm(forms.Form):
    first_name = forms.CharField(max_length=60, label="First name")
    email = forms.EmailField(label="Email", help_text="We'll email you a link to download the guide.")
    marketing_consent = forms.BooleanField(
        required=False, label="Also send me free Japanese lessons and tips by email (optional)",
    )
    # Hidden from people; bots tend to fill every field.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    def is_bot(self) -> bool:
        return bool(self.cleaned_data.get("website"))
