from rest_framework import serializers
from .models import ClothingItem

class ClothingItemSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(
        source="get_category_display",
        read_only=True,
    )

    image_url = serializers.SerializerMethodField()
    processed_image_url = serializers.SerializerMethodField()

    class Meta:
        model = ClothingItem
        fields = [
            "id",
            "owner",
            "image",
            "image_url",
            "processed_image",
            "processed_image_url",
            "category",
            "category_display",
            "color",
            "pattern",
            "brand",
            "notes",
            "occasions",
            "weather_bands",
            "created_at",
        ]
        read_only_fields = [
            "id",
            "owner",
            "image_url",           
            "processed_image",       
            "processed_image_url",   
            "category_display",      
            "created_at",
        ]

    def get_image_url(self, obj):
        if not obj.image:
            return None
        request = self.context.get("request")
        url = obj.image.url
        return request.build_absolute_uri(url) if request else url

    def get_processed_image_url(self, obj):
        if not obj.processed_image:
            return None
        request = self.context.get("request")
        url = obj.processed_image.url
        return request.build_absolute_uri(url) if request else url

    def validate_image(self, value):

        max_bytes = 10 * 1024 * 1024
        if value.size > max_bytes:
            raise serializers.ValidationError("Image must be under 10 MB.")

        allowed = {"image/jpeg", "image/png", "image/webp"}
        content_type = getattr(value, "content_type", None)
        if content_type and content_type not in allowed:
            raise serializers.ValidationError(
                f"Unsupported image type: {content_type}. "
                f"Allowed: {', '.join(sorted(allowed))}."
            )
        return value

    def create(self, validated_data):

        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data["owner"] = request.user
        return super().create(validated_data)
