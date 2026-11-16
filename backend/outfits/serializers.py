from django.utils import timezone
from rest_framework import serializers

from closet.serializers import ClothingItemSerializer
from .models import Outfit, WearLog


class OutfitSerializer(serializers.ModelSerializer):
    # Read-only full details (photos, category, color...) for each item, so a
    # "Saved Outfits" page can render an outfit without extra requests.
    # `items` stays a plain list of ids, which is what POST expects.
    item_details = ClothingItemSerializer(source="items", many=True, read_only=True)

    color_combo = serializers.CharField(read_only=True)

    class Meta:
        model = Outfit
        fields = ["id", "owner", "items", "item_details", "name", "occasion", "weather_context", "rating", "feedback", "removed", "removed_at", "dislike_reason", "color_combo", "created_at"]
        read_only_fields = ["id", "owner", "removed_at", "color_combo", "created_at"]

    def update(self, instance, validated_data):
        # Stamp removed_at when an outfit flips to removed (and clear it if restored).
        if "removed" in validated_data:
            validated_data["removed_at"] = timezone.now() if validated_data["removed"] else None
        return super().update(instance, validated_data)


class WearLogSerializer(serializers.ModelSerializer):
    # Full outfit (items, photos) so the calendar can render without extra requests.
    outfit_details = OutfitSerializer(source="outfit", read_only=True)

    class Meta:
        model = WearLog
        fields = ["id", "outfit", "outfit_details", "date", "created_at"]
        read_only_fields = fields
