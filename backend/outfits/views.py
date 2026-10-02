from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response

from closet.serializers import ClothingItemSerializer
from .models import Outfit
from .serializers import OutfitSerializer
from .matching import suggest_outfits


def _parse_bool(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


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
        # "Factor in today's weather" toggle -- off by default, so
        # suggestions include every occasion-matching combo regardless of
        # weather unless the user turns this on.
        factor_weather = _parse_bool(request.query_params.get("factor_weather"))
        # Optional override, e.g. ?weather=COLD -- mainly for testing/demo
        # without depending on the real current temperature. Only applies
        # when factor_weather is on.
        weather_band = request.query_params.get("weather")
        candidates = suggest_outfits(
            request.user,
            occasion=occasion,
            weather_band=weather_band,
            factor_weather=factor_weather,
        )
        data = [
            ClothingItemSerializer(outfit_items, many=True, context={"request": request}).data
            for outfit_items in candidates
        ]
        return Response(data)
