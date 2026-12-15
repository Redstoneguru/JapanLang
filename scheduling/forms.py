from datetime import timedelta

from django import forms
from django.utils.dateparse import parse_datetime

from accounts.models import User

from .models import BookingSettings, Lesson, LessonSeries, Prospect, TimeOff, WeeklyAvailability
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
    email = forms.EmailField(help_text="We'll email you a link to confirm, then the meeting link.")
    level = forms.ChoiceField(
        required=False, choices=[("", "Choose one (optional)")] + list(Prospect.Level.choices),
        label="Your Japanese so far",
    )
    goals = forms.CharField(
        required=False, max_length=1000, widget=forms.Textarea(attrs={"rows": 2}),
        label="What would you like to do with Japanese? (optional)",
        help_text="For example: travel, anime without subtitles, work, the JLPT, talking with family.",
    )
    preferred_times = forms.CharField(
        required=False, max_length=200, label="When would regular lessons suit you? (optional)",
        help_text="For example: weekday evenings, Saturday mornings.",
    )
    heard_from = forms.CharField(required=False, max_length=200, label="How did you hear about us? (optional)")
    message = forms.CharField(
        required=False, widget=forms.Textarea(attrs={"rows": 3}),
        label="Anything else you'd like the tutor to know? (optional)",
    )
    # Hidden from people; bots tend to fill every field.
    website = forms.CharField(required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"}))

    DETAILS = ("name", "email", "message", "level", "goals", "preferred_times", "heard_from", "time_zone")
    FROM_THE_APP = "The flashcard app"

    def __init__(self, *args, from_app: bool = False, **kwargs):
        """from_app: a logged-in learner, who obviously found us through the app, so isn't asked."""
        super().__init__(*args, **kwargs)
        self.from_app = from_app
        if from_app:
            del self.fields["heard_from"]

    def prospect_details(self) -> dict:
        details = {name: self.cleaned_data.get(name, "") for name in self.DETAILS}
        return details | ({"heard_from": self.FROM_THE_APP} if self.from_app else {})


class ProspectForm(forms.ModelForm):
    """The tutor's status and private notes for a prospect."""

    class Meta:
        model = Prospect
        fields = ["status", "notes", "recap", "followups_paused"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 5}), "recap": forms.Textarea(attrs={"rows": 2})}


class BookingSettingsForm(forms.ModelForm):
    class Meta:
        model = BookingSettings
        fields = [
            "time_zone", "default_meeting_link", "lesson_minutes", "trial_minutes", "notice_hours",
            "days_ahead", "buffer_minutes", "max_trials_per_week", "trial_times", "allow_repeat_trials",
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
