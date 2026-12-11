from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import User


class StudentCreateForm(UserCreationForm):
    class Meta:
        model = User
        fields = ("username", "display_name", "email")
        labels = {"display_name": "Name shown on the site"}

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        if commit:
            user.save()
        return user


class StudentNotesForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("display_name", "email", "new_cards_per_day", "notes", "is_active")
        labels = {"is_active": "Active (can log in)", "notes": "Private notes", "new_cards_per_day": "New cards per day"}
        widgets = {"notes": forms.Textarea(attrs={"rows": 5})}


class SettingsForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("display_name", "new_cards_per_day")
        labels = {"display_name": "Your name", "new_cards_per_day": "New cards per day"}
        help_texts = {
            "new_cards_per_day": "The most new cards you'll learn in a day, shared across all your decks. "
            "Each new card adds a few reviews over the following weeks, so 10–20 is a good pace. 0 pauses new cards.",
        }
        widgets = {"new_cards_per_day": forms.NumberInput(attrs={"min": 0, "max": 200, "style": "max-width:8rem"})}
