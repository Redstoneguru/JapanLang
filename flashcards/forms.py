from django import forms

from .models import Deck


class DeckForm(forms.ModelForm):
    """The New deck page. The model's lengths are checked here: Postgres refuses a longer
    title or category outright, which was a server error. A blank title is "Untitled deck"."""

    title = forms.CharField(max_length=Deck._meta.get_field("title").max_length, required=False, strip=True)

    class Meta:
        model = Deck
        fields = ["title", "category", "description"]

    def clean_title(self) -> str:
        return self.cleaned_data["title"] or "Untitled deck"

    def save_for(self, user, library: bool) -> Deck:
        """Saves the deck as `user`'s. Only the tutor can put it in the library."""
        self.instance.owner = user
        self.instance.is_library = user.is_tutor and library
        return self.save()
