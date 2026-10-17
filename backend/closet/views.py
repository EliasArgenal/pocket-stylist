# TODO (Andres): ClothingItemViewSet — handle upload/list/retrieve and call
# into tagging.py on create.

from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError

from .models import ClothingItem
from .serializers import ClothingItemSerializer
from .tagging import tag_clothing_item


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

    @action(detail=True, methods=["post"])
    def retag(self, request, pk=None):
        """Re-run tagging on an existing item (manual trigger)."""
        item = self.get_object()
        tag_clothing_item(item)
        item.refresh_from_db()
        return Response(self.get_serializer(item).data, status=status.HTTP_200_OK)