# TODO (Andres): ClothingItemViewSet — handle upload/list/retrieve and call
# into tagging.py on create.
import base64
import io
import requests
import os
import json
import logging
logger = logging.getLogger(__name__)
from django.conf import settings

from .link_reader import read_product_link
from .tagging import remove_background, classify_attributes

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from .models import ClothingItem, TagEdit
from .serializers import ClothingItemSerializer, TagEditSerializer
from .tagging import tag_clothing_item


from django.utils import timezone
from datetime import timedelta

class ClothingItemViewSet(viewsets.ModelViewSet): #viewset gives a list of actions shown below
    """
    list:      GET  /api/items/ 
    create:    POST /api/items/        
    retrieve:  GET  /api/items/{id}/   
    update:    PUT/PATCH /api/items/{id}/
    destroy:   DELETE /api/items/{id}/
    retag:     POST /api/items/{id}/retag/ 
    """
    serializer_class = ClothingItemSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        return ClothingItem.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        item = serializer.save(owner=self.request.user)

        try:
            tag_clothing_item(item)
        except Exception:
            if not item.category:
                # No user-chosen category and the tagger failed: don't leave
                # an uncategorized item behind (it could never be used in an
                # outfit).
                item.delete()
                raise ValidationError(
                    {"category": ["Couldn't auto-detect a category. Please pick one."]}
                )
            raise

        item.refresh_from_db()
        if not item.category:
            item.delete()
            raise ValidationError(
                {"category": ["Couldn't auto-detect a category. Please pick one."]}
            )

    def perform_update(self, serializer):
        instance = self.get_object()
        old_values = {
            "CATEGORY": instance.category,
            "TYPE": instance.item_type,
            "COLOR": instance.color,
            "PATTERN": instance.pattern,
        }

        updated_item = serializer.save()

        new_values = {
            "CATEGORY": updated_item.category,
            "TYPE": updated_item.item_type,
            "COLOR": updated_item.color,
            "PATTERN": updated_item.pattern,
        }

        for field_key, old_val in old_values.items():
            new_val = new_values[field_key]

            if old_val != new_val:
                TagEdit.objects.create(
                    owner=self.request.user,
                    item = updated_item,
                    field = field_key, 
                    old_value = str(old_val) if old_val else "", 
                    new_value = str(new_val) if new_val else "",
                )

    @action(detail=False, methods=["post"])
    def from_link(self, request):
        """
        Parses a product URL, downloads the image, strips the background, and runs CLIP.
        Returns pre-filled data WITHOUT saving to the DB.
        """
        url = request.data.get("url")
        if not url:
            return Response(
                {"message": "URL is required"}, 
                status=status.HTTP_400_BAD_REQUEST
            )

        # 1. Scrape the link
        link_data = read_product_link(url)
        
        # 2. Fallback if we couldn't find an image (e.g., Amazon/Abercrombie block)
        if not link_data.get("image_url"):
            return Response({
                "success": False,
                "message": "Couldn't read this link, fill in manually",
                "prefill": {
                    "name": link_data.get("name"),
                    "category": None,
                    "color": link_data.get("color"),
                    "brand": link_data.get("brand"),
                    "image_base64": None
                }
            }, status=status.HTTP_200_OK)

        try:
            # 3. Download the image
            img_response = requests.get(link_data["image_url"], timeout=10)
            img_response.raise_for_status()
            
            # 4. Run rembg (strip background)
            processed_img = remove_background(img_response.content)

            # 5. Run CLIP tagger
            attrs = classify_attributes(processed_img)

            # 6. Convert the processed image to Base64 for the frontend
            buffered = io.BytesIO()
            processed_img.save(buffered, format="PNG")
            img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
            
            # 7. Return pre-filled data
            return Response({
                "success": True,
                "message": "Successfully parsed link",
                "prefill": {
                    "name": link_data.get("name"),
                    "category": attrs.get("category"),
                    # If CLIP failed but the site had a color, use the site's color
                    "color": attrs.get("color") or link_data.get("color"),
                    "brand": link_data.get("brand") or attrs.get("brand"),
                    "image_base64": f"data:image/png;base64,{img_str}"
                }
            }, status=status.HTTP_200_OK)

        except Exception as e:
            # If image download or rembg fails, fail gracefully
            return Response({
                "success": False,
                "message": f"Couldn't process image: {str(e)}",
                "prefill": {
                    "name": link_data.get("name"),
                    "category": None,
                    "color": link_data.get("color"),
                    "brand": link_data.get("brand"),
                    "image_base64": None
                }
            }, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"])
    def retag(self, request, pk=None):
        """Re-run tagging on an existing item (manual trigger)."""
        item = self.get_object()
        tag_clothing_item(item)
        item.refresh_from_db()
        return Response(self.get_serializer(item).data, status=status.HTTP_200_OK)

    def get_queryset(self):
        # This will now automatically exclude is_deleted=True because of our custom manager
        return ClothingItem.objects.filter(owner=self.request.user)

    def list(self, request, *args, **kwargs):
        # --- AUTO PURGE LOGIC ---
        # Find items deleted more than 1 minute ago and permanently wipe them
        cutoff = timezone.now() - timedelta(minutes=1)
        expired_items = ClothingItem.all_objects.filter(
            is_deleted=True, 
            deleted_at__lte=cutoff
        )
        for item in expired_items:
            item.delete()  # This triggers your file-cleanup override!
        # ------------------------

        return super().list(request, *args, **kwargs)

    def perform_destroy(self, instance):
        # Instead of deleting, just hide it
        instance.is_deleted = True
        instance.deleted_at = timezone.now()
        instance.save()

    @action(detail=True, methods=["post"])
    def restore(self, request, pk=None):
        """Brings back a soft-deleted item."""
        # Must use all_objects to find the hidden item
        try:
            item = ClothingItem.all_objects.get(pk=pk, owner=request.user)
        except ClothingItem.DoesNotExist:
            return Response({"detail": "Item not found or already purged."}, status=status.HTTP_404_NOT_FOUND)

        # Check if it's too late
        cutoff = timezone.now() - timedelta(minutes=1)
        if item.is_deleted and item.deleted_at < cutoff:
            item.delete() # Purge it immediately
            return Response({"detail": "Too late to undo, item has been permanently deleted."}, status=status.HTTP_400_BAD_REQUEST)

        # Restore it
        item.is_deleted = False
        item.deleted_at = None
        item.save()
        return Response(self.get_serializer(item).data, status=status.HTTP_200_OK)

    @action(detail=False, methods=["post"], url_path="demo/load")
    def load(self, request):
        """POST /api/closet/demo/load/"""
        manifest_path = os.path.join(settings.BASE_DIR, 'demo_closet', 'manifest.json')
        if not os.path.exists(manifest_path):
            return Response({"error": "Manifest not found"}, status=status.HTTP_404_NOT_FOUND)

        with open(manifest_path, 'r') as f:
            manifest = json.load(f)

        created_count = 0
        for entry in manifest:
            filename = entry["filename"]
            filepath = os.path.join(settings.BASE_DIR, 'demo_closet', filename)

            # Skip if already loaded (check by filename in image field or a specific naming convention)
            if ClothingItem.objects.filter(owner=request.user, is_demo=True, notes=f"demo:{filename}").exists():
                continue
            
            if not os.path.exists(filepath):
                continue # Skip if the physical file isn't there

            item = ClothingItem(
                owner=request.user,
                category=entry["category"],
                item_type=entry["item_type"],
                color=entry["color"],
                pattern=entry["pattern"],
                # Multi-value. Blank stays blank so socks still fit anything.
                # Formality is not stored; it is derived from item_type.
                occasions=entry.get("occasions") or [],
                weather_bands=entry.get("weather_bands") or [],
                is_demo=True,
                notes=f"demo:{filename}" # Store filename in notes to track duplicates
            )
            
            # Save the raw image directly (skip CLIP/rembg)
            with open(filepath, 'rb') as img_file:
                item.image.save(filename, img_file, save=False)
                img_file.seek(0)
                item.processed_image.save(filename, img_file, save=False)
            
            item.save()
            created_count += 1

        return Response({"message": f"Successfully loaded {created_count} demo items."})

    @action(detail=False, methods=["delete"], url_path="demo/clear")
    def clear(self, request):
        """DELETE /api/closet/demo/clear/"""
        deleted_count, _ = ClothingItem.objects.filter(owner=request.user, is_demo=True).delete()
        return Response({"message": f"Successfully removed {deleted_count} demo items."})

class TagEditViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Get /api/closet/tag_edits/ - returns the current user's tag edits
    """

    serializer_class = TagEditSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return TagEdit.objects.filter(owner=self.request.user)