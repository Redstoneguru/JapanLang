from django import forms
from django.contrib.auth import password_validation

from flashcards.models import Deck

from .models import User

EMAIL_TAKEN = "There's already an account with this email."


class AddStudentForm(forms.Form):
    """A new student: just their name and email. They log in with the email."""

    name = forms.CharField(max_length=150)
    email = forms.EmailField(help_text="They log in with this. If it already has a free flashcard account, "
                                       "that account becomes a student account and keeps its progress.")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        taken = User.objects.filter(email__iexact=email).exclude(role=User.Role.LEARNER).first()
        if taken:
            raise forms.ValidationError(f"{taken.name} already uses this email.")
        return email


def email_in_use(email: str, exclude_pk=None) -> User | None:
    """Another account with this email (email login needs one account per address)."""
    return User.objects.filter(email__iexact=email).exclude(pk=exclude_pk).first() if email else None


class StudentNotesForm(forms.ModelForm):
    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        other = email_in_use(email, self.instance.pk)
        if other:
            raise forms.ValidationError(f"{other.name} already uses this email.")
        if email != (self.instance.email or "").lower():
            self.instance.email_confirmed_at = None  # a new address hasn't been proved yet
        return email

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


class DeleteAccountForm(forms.Form):
    """Their password, so nobody can delete the account from a computer left logged in."""

    password = forms.CharField(label="Your password", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_password(self):
        if not self.user.check_password(self.cleaned_data["password"]):
            raise forms.ValidationError("That isn't your password.")
        return self.cleaned_data["password"]


class LearnerSignupForm(forms.Form):
    """Sign up for the free flashcards. One password box keeps it quick; it can be reset by email."""

    first_name = forms.CharField(max_length=60, label="First name")
    email = forms.EmailField(label="Email", help_text="You'll log in with this.")
    password = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                               help_text="At least 8 characters.")
    marketing_consent = forms.BooleanField(
        required=False, label="Also send me free Japanese lessons and tips by email (optional)",
    )
    # Hidden from people; bots tend to fill every field.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))
    # The free trial's answers (JSON from static/js/trial_source.js), checked in accounts/trial_cards.py.
    trial_answers = forms.CharField(required=False, max_length=20000, widget=forms.HiddenInput)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(EMAIL_TAKEN, code="taken")
        return email

    def clean(self):
        data = super().clean()
        if data.get("password") and data.get("email"):
            user = User(username=data["email"], email=data["email"], first_name=data.get("first_name", ""))
            self._validate_password(data["password"], user)
        return data

    def _validate_password(self, password, user):
        try:
            password_validation.validate_password(password, user)
        except forms.ValidationError as error:
            self.add_error("password", error)

    def is_bot(self) -> bool:
        return bool(self.cleaned_data.get("website"))

    @property
    def email_taken(self) -> bool:
        return self.has_error("email", "taken")


class DeckPickForm(forms.Form):
    """The decks a visitor wants to study, picked before they have an account."""

    decks = forms.ModelMultipleChoiceField(
        queryset=None, widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "Pick at least one deck to start with."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["decks"].queryset = Deck.objects.filter(is_library=True).order_by("-is_default", "category", "title")
