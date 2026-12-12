from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class StudentCreateForm(UserCreationForm):
    """A new student. Either email them an invitation to choose their own password, or set one here."""

    send_invite = forms.BooleanField(
        required=False, initial=True, label="Email them an invitation to choose their own password",
    )
    field_order = ["username", "email", "send_invite", "password1", "password2"]

    class Meta:
        model = User
        fields = ("username", "email")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("password1", "password2"):
            self.fields[name].required = False
            self.fields[name].help_text = "Only if you're not sending an invitation."
        # Ticking "send an invitation" greys out the password boxes (static/js/toggle_fields.js).
        self.fields["send_invite"].widget.attrs["data-disables"] = "#id_password1, #id_password2"

    def clean(self):
        data = super().clean()
        if data.get("send_invite") and not data.get("email"):
            self.add_error("email", "Add their email to send an invitation.")
        elif not data.get("send_invite") and not data.get("password1"):
            self.add_error("password1", "Choose a password, or send an invitation instead.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        if self.cleaned_data.get("send_invite"):
            user.set_unusable_password()  # they choose one from the invitation link
        if commit:
            user.save()
        return user


class StudentNotesForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("email", "new_cards_per_day", "notes", "is_active")
        labels = {"is_active": "Active (can log in)", "notes": "Private notes", "new_cards_per_day": "New cards per day"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 5})}


class SettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("new_cards_per_day",)
        labels = {"new_cards_per_day": "New cards per day"}
        help_texts = {
            "new_cards_per_day": "The most new cards you'll learn in a day, shared across all your decks. "
            "Each new card adds a few reviews over the following weeks, so 10–20 is a good pace. 0 pauses new cards.",
        }
        widgets = {"new_cards_per_day": forms.NumberInput(attrs={"min": 0, "max": 200, "style": "max-width:8rem"})}
