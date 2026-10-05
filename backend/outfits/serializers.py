from rest_framework import serializers
from .models import Outfit


class OutfitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Outfit
        fields = ["id", "owner", "items", "name", "occasion", "weather_context", "rating", "feedback", "created_at"]
        read_only_fields = ["id", "owner", "created_at"]