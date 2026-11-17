from rest_framework import serializers
from .models import ClothingItem
from .formality import ITEM_TYPE_FORMALITY
from .models import ClothingItem, TagEdit

class ClothingItemSerializer(serializers.ModelSerializer):
    category_display = serializers.CharField(
        source="get_category_display",
        read_only=True,
    )
    item_type_display = serializers.CharField(
        source="get_item_type_display",
        read_only=True,
    )
    formality = serializers.SerializerMethodField()
    MAX_IMAGE_BYTES = 10 * 1024 * 1024 #created a way to validate types of images allowed so 10MB, JPEG, PNG, and WebP
    ALLOWED_CONTENT_TYPES = {
        "image/jpeg": "JPEG",
        "image/png":  "PNG",
        "image/webp": "WebP",
    }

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
            "item_type",
            "item_type_display",
            "formality",
            "color",
            "pattern",
            "brand",
            "notes",
            "quantity",
            "occasions",
            "weather_bands",
            "created_at",
        ]
        # Category is optional on upload: if it's left out, the auto-tagger
        # (tagging.py) detects it. A category the user does send always wins.
        extra_kwargs = {"category": {"required": False}}
        read_only_fields = [
            "id",
            "owner",
            "image_url",           
            "processed_image",       
            "processed_image_url",
            "item_type_display",
            "category_display", 
            "formality",        
            "created_at",
        ]
    
    def get_formality(self, obj):
        """ 
        Return the formality level (1-4) or None if no item_type. 
        """
        if not obj.item_type:
            return None
        return ITEM_TYPE_FORMALITY.get(obj.item_type, None)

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

    def create(self, validated_data):

        request = self.context.get("request")
        if request and request.user.is_authenticated:
            validated_data["owner"] = request.user
        return super().create(validated_data)

    def to_internal_value(self, data): #Checks whether or not the image is over 10MB, if it is it gives an error
        image = data.get("image") if hasattr(data, "get") else None
        if image is not None and hasattr(image, "size"):
            if image.size > self.MAX_IMAGE_BYTES:
                limit_mb = self.MAX_IMAGE_BYTES // (1024 * 1024)
                actual_mb = round(image.size / (1024 * 1024), 1)
                raise serializers.ValidationError({
                    "image": [
                        f"Image is too large ({actual_mb} MB). Maximum is {limit_mb} MB."
                    ]
                })
        return super().to_internal_value(data)

    def validate_image(self, value):
        if value.size > self.MAX_IMAGE_BYTES:
            limit_mb = self.MAX_IMAGE_BYTES // (1024 * 1024)
            actual_mb = round(value.size / (1024 * 1024), 1)
            raise serializers.ValidationError(
                f"Image is too large ({actual_mb} MB). Maximum is {limit_mb} MB."
            )

        content_type = getattr(value, "content_type", None)
        if content_type and content_type not in self.ALLOWED_CONTENT_TYPES:
            allowed = ", ".join(sorted(self.ALLOWED_CONTENT_TYPES.values()))
            raise serializers.ValidationError(
                f"Unsupported file type: {content_type}. "
                f"Allowed types: {allowed}."
            )

         # 3. Sanity check — is it actually a decodable image?
        try:
            from PIL import Image
            value.seek(0)
            img = Image.open(value)
            img.verify()          # raises if the file isn't a real image
            value.seek(0)         # reset cursor for the storage backend
        except Exception:
            raise serializers.ValidationError(
                "The uploaded file is not a valid image. "
                "Please upload a JPEG, PNG, or WebP."
            ) #It will not show as an error message for now due to the DRF's built in message is prioritised but we can get this running later

        return value

class TagEditSerializer(serializers.ModelSerializer):
    class Meta:
        model = TagEdit
        fields = [
            "id", 
            "item",
            "field",
            "old_value",
            "new_value",
            "created_at"]

        read_only_fields = [    
            "id",
            "item",
            "field",
            "old_value",
            "new_value",
            "created_at",
            ]