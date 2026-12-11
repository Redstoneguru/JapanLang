from rest_framework import serializers

from .models import Card, Deck, Review


class CardSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = Card
        fields = ["id", "front", "reading", "back", "notes", "position"]
        extra_kwargs = {"position": {"required": False}}


class DeckSerializer(serializers.ModelSerializer):
    card_count = serializers.IntegerField(read_only=True)
    owner_name = serializers.CharField(source="owner.name", read_only=True, default="")
    can_edit = serializers.SerializerMethodField()
    enrolled = serializers.SerializerMethodField()

    class Meta:
        model = Deck
        fields = [
            "id", "title", "description", "category", "is_library",
            "owner_name", "card_count", "can_edit", "enrolled", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def get_can_edit(self, deck):
        request = self.context.get("request")
        return bool(request and deck.can_edit(request.user))

    def get_enrolled(self, deck):
        request = self.context.get("request")
        return bool(request and deck.enrollments.filter(student=request.user, active=True).exists())

    def validate_is_library(self, value):
        request = self.context["request"]
        if value and not request.user.is_tutor:
            raise serializers.ValidationError("Only the tutor can create library decks.")
        return value


class StudyCardSerializer(serializers.ModelSerializer):
    is_new = serializers.BooleanField(read_only=True)
    deck_title = serializers.CharField(source="deck.title", read_only=True)

    class Meta:
        model = Card
        fields = ["id", "front", "reading", "back", "notes", "is_new", "deck_title"]


class ReviewInSerializer(serializers.Serializer):
    card = serializers.IntegerField()
    session = serializers.IntegerField(required=False, allow_null=True)
    rating = serializers.ChoiceField(choices=Review.Rating.choices)
    response_ms = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=3_600_000)
    reading_shown = serializers.BooleanField(required=False, default=False)
