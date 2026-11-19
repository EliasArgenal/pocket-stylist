from collections import Counter

from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from closet.serializers import ClothingItemSerializer
from .models import Collection, Outfit
from .serializers import CollectionSerializer

# Order the packing list groups are shown in.
PACKING_CATEGORY_ORDER = ["TOP", "BOTTOM", "SHOES", "OUTERWEAR", "SOCKS", "ACCESSORY"]


class CollectionViewSet(viewsets.ModelViewSet):
    serializer_class = CollectionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Collection.objects.filter(owner=self.request.user).prefetch_related("outfits__items", "outfits__socks")

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def _outfit_from_request(self, request):
        """Returns (outfit, error_response). Only the user's own, non-removed outfits."""
        raw = request.data.get("outfit")
        try:
            outfit_id = int(raw)
        except (TypeError, ValueError):
            return None, Response({"detail": "outfit (id) is required."},
                                  status=status.HTTP_400_BAD_REQUEST)
        outfit = get_object_or_404(Outfit, pk=outfit_id, owner=request.user, removed=False)
        return outfit, None

    @action(detail=True, methods=["post"])
    def add_outfit(self, request, pk=None):
        collection = self.get_object()
        outfit, error = self._outfit_from_request(request)
        if error:
            return error
        collection.outfits.add(outfit)  # adding twice does nothing
        return Response(self.get_serializer(collection).data)

    @action(detail=True, methods=["post"])
    def remove_outfit(self, request, pk=None):
        collection = self.get_object()
        outfit, error = self._outfit_from_request(request)
        if error:
            return error
        collection.outfits.remove(outfit)
        return Response(self.get_serializer(collection).data)
    @action(detail=True, methods=["get"])
    def packing_list(self, request, pk=None):
        """
        Everything to pack for the trip: each unique item across the trip's
        outfits (plus their chosen socks), grouped by category, with how many
        of the trip's outfits use it. A shared item shows up once.
        """
        collection = self.get_object()
        outfits = list(
            collection.outfits.filter(removed=False).select_related("socks").prefetch_related("items")
        )

        used_in = Counter()
        items_by_id = {}
        for outfit in outfits:
            in_outfit = {item.id: item for item in outfit.items.all()}
            socks = outfit.socks
            if socks is not None and not socks.is_deleted:
                in_outfit[socks.id] = socks
            for item_id, item in in_outfit.items():
                used_in[item_id] += 1  # once per outfit, even if listed twice
                items_by_id[item_id] = item

        groups = []
        for category in PACKING_CATEGORY_ORDER:
            in_category = [i for i in items_by_id.values() if i.category == category]
            if not in_category:
                continue
            in_category.sort(key=lambda i: (-used_in[i.id], i.id))  # most-used first
            groups.append({
                "category": category,
                "items": [
                    {
                        "item": ClothingItemSerializer(i, context={"request": request}).data,
                        "used_in": used_in[i.id],
                    }
                    for i in in_category
                ],
            })

        return Response({
            "collection": collection.id,
            "name": collection.name,
            "days": collection.days,
            "outfit_count": len(outfits),
            "total_items": len(items_by_id),
            "groups": groups,
        })
