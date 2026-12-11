from datetime import timedelta

from django import forms
from django.utils.dateparse import parse_datetime

from accounts.models import User

from .models import BookingSettings, Lesson, LessonSeries, TimeOff, WeeklyAvailability
from .zones import canonical, clean_zone, zone_choices

TIME = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")
DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
DATETIME = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


def active_students():
    return User.objects.filter(role=User.Role.STUDENT, is_active=True).order_by("display_name", "username")


class PickedTimeField(forms.CharField):
    """The start time chosen in the calendar picker (an ISO 8601 string with a time zone)."""

    widget = forms.HiddenInput

    def clean(self, value):
        parsed = parse_datetime(super().clean(value) or "")
        if parsed is None or parsed.tzinfo is None:
            raise forms.ValidationError("Please pick a time in the calendar.")
        return parsed


class PickTimeForm(forms.Form):
    start = PickedTimeField(error_messages={"required": "Please pick a time in the calendar."})
    time_zone = forms.CharField(required=False, widget=forms.HiddenInput)  # filled in from the browser

    def clean_time_zone(self):
        return clean_zone(self.cleaned_data.get("time_zone"))


class TrialBookingForm(PickTimeForm):
    name = forms.CharField(max_length=120)
    email = forms.EmailField(help_text="We'll send the meeting link here.")
    message = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3}),
        label="Anything you'd like the tutor to know? (optional)",
    )
    # Hidden from people; bots tend to fill every field.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))


class BookingSettingsForm(forms.ModelForm):
    class Meta:
        model = BookingSettings
        fields = [
            "time_zone", "default_meeting_link", "lesson_minutes", "trial_minutes", "notice_hours",
            "days_ahead", "buffer_minutes",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = canonical(self.instance.time_zone)
        self.initial["time_zone"] = current
        self.fields["time_zone"].widget = forms.Select(choices=zone_choices(current))


class WeeklyAvailabilityForm(forms.ModelForm):
    class Meta:
        model = WeeklyAvailability
        fields = ["weekday", "start_time", "end_time"]
        widgets = {"start_time": TIME, "end_time": TIME}


class TimeOffForm(forms.ModelForm):
    class Meta:
        model = TimeOff
        fields = ["start", "end", "reason"]
        widgets = {"start": DATETIME, "end": DATETIME}


class LessonSeriesForm(forms.ModelForm):
    class Meta:
        model = LessonSeries
        fields = ["student", "weekday", "start_time", "starts_on", "meeting_link"]
        widgets = {"start_time": TIME, "starts_on": DATE}
        help_texts = {"meeting_link": "Leave empty to use your default meeting link."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = active_students()


class TutorLessonForm(forms.ModelForm):
    """The tutor's form for adding or editing a lesson (any time, any length)."""

    minutes = forms.IntegerField(min_value=5, max_value=480, initial=60, label="Length (minutes)")

    class Meta:
        model = Lesson
        fields = ["student", "start", "meeting_link", "tutor_notes"]
        widgets = {"start": DATETIME, "tutor_notes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = active_students()
        if self.instance.pk:
            self._setup_existing()

    def _setup_existing(self):
        self.fields["minutes"].initial = int(self.instance.duration.total_seconds() // 60)
        if self.instance.prospect_id:  # trial lessons belong to a prospect, not a student
            del self.fields["student"]

    def clean(self):
        data = super().clean()
        if "student" in self.fields and not data.get("student"):
            self.add_error("student", "Choose a student.")
        return data

    def apply(self) -> Lesson:
        """Fill in the lesson from the form without saving it (BookingService saves it)."""
        lesson = self.instance
        for name, value in self.cleaned_data.items():
            if name != "minutes":
                setattr(lesson, name, value)
        lesson.end = lesson.start + timedelta(minutes=self.cleaned_data["minutes"])
        return lesson
