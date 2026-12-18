from django import forms
from django.contrib.auth import password_validation

from config.person_names import no_web_addresses
from flashcards.models import Deck
from leads.consent import LABEL as CONSENT_LABEL

from .identity import Person
from .models import User

EMAIL_TAKEN = "There's already an account with this email."


def email_in_use(email: str, exclude_pk=None) -> User | None:
    """Another account with this email (email login needs one account per address)."""
    return User.objects.filter(email__iexact=email).exclude(pk=exclude_pk).first() if email else None


class ChangingEmailMixin:
    """A changed email must be free, and isn't trusted until it's confirmed again. What's kept
    under the old, proved address stays linked to the account (accounts/identity.py)."""

    taken_message = "{name} already uses this email."
    left_proved_email = ""

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        other = email_in_use(email, self.instance.pk)
        if other:
            raise forms.ValidationError(self.taken_message.format(name=other.name))
        if email != (self.instance.email or "").lower():
            self._leave_email()
        return email

    def _leave_email(self):
        """A new address hasn't been proved yet. Remembers the old one if it was."""
        self.left_proved_email = self.instance.email if self.instance.email_confirmed else ""
        self.instance.email_confirmed_at = None

    def save(self, commit=True):
        if commit and self.left_proved_email:
            Person(self.instance).link_inbox(self.left_proved_email)
        return super().save(commit=commit)


class StudentNotesForm(ChangingEmailMixin, forms.ModelForm):

    class Meta:
        model = User
        fields = ("email", "new_cards_per_day", "notes", "is_active")
        labels = {"is_active": "Active (can log in)", "notes": "Private notes", "new_cards_per_day": "New cards per day"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 5})}


class SettingsForm(ChangingEmailMixin, forms.ModelForm):
    """Their own email (confirmed again by a new link if changed) and daily card limit. Names
    can't be changed here (tests/test_app.py, test_students_cannot_change_their_name)."""

    taken_message = "Another account already uses this email."
    WRONG_PASSWORD = "That isn't your password. It's needed to change the email you log in with."
    field_order = ["email", "current_password", "new_cards_per_day"]

    current_password = forms.CharField(
        label="Current password", required=False, strip=False,
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        help_text="Only needed if you change your email.",
    )

    def __init__(self, *args, needs_password: bool = True, **kwargs):
        """needs_password=False while the tutor views as the student (they can change it from the student's page)."""
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        if not needs_password:
            del self.fields["current_password"]

    def clean(self):
        """A new login email takes the account with it (a reset link goes there), so someone at a
        computer left logged in mustn't change it without the password."""
        data = super().clean()
        if "current_password" in self.fields and "email" in self.changed_data and not self._password_ok(data):
            self.add_error("current_password", self.WRONG_PASSWORD)
        return data

    def _password_ok(self, data) -> bool:
        return self.instance.check_password(data.get("current_password") or "")

    class Meta:
        model = User
        fields = ("email", "new_cards_per_day")
        labels = {"email": "Email", "new_cards_per_day": "New cards per day"}
        help_texts = {
            "email": "You log in with this. If you change it, we'll email the new address a link to confirm it.",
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

    first_name = forms.CharField(max_length=60, label="First name", validators=[no_web_addresses])
    email = forms.EmailField(label="Email", help_text="You'll log in with this.")
    password = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                               help_text="At least 8 characters.")
    marketing_consent = forms.BooleanField(
        required=False, label=CONSENT_LABEL,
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
