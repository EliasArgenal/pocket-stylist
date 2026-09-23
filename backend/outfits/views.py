from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from closet.serializers import ClothingItemSerializer
from .models import Outfit
from .serializers import OutfitSerializer
from .matching import suggest_outfits


class OutfitViewSet(viewsets.ModelViewSet):
    """
    list:    GET  /api/outfits/
    create:  POST /api/outfits/
    suggest: GET  /api/outfits/suggest/   (candidates only, nothing saved)
    """
    serializer_class = OutfitSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Outfit.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    @action(detail=False, methods=["get"])
    def suggest(self, request):
        occasion = request.query_params.get("occasion")
        candidates = suggest_outfits(request.user, occasion=occasion)
        data = [
            ClothingItemSerializer(outfit_items, many=True, context={"request": request}).data
            for outfit_items in candidates
        ]
        return Response(data)