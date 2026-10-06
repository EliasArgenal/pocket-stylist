from rest_framework import serializers

from closet.serializers import ClothingItemSerializer
from .models import Outfit


class OutfitSerializer(serializers.ModelSerializer):
    # Read-only full details (photos, category, color...) for each item, so a
    # "Saved Outfits" page can render an outfit without extra requests.
    # `items` stays a plain list of ids, which is what POST expects.
    item_details = ClothingItemSerializer(source="items", many=True, read_only=True)

    class Meta:
        model = Outfit
        fields = ["id", "owner", "items", "item_details", "name", "occasion", "weather_context", "rating", "feedback", "created_at"]
        read_only_fields = ["id", "owner", "created_at"]
