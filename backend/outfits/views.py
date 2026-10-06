from rest_framework import viewsets, permissions, status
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
    list:    GET  /api/outfits/?rating=UP  (optional rating filter)
    create:  POST /api/outfits/           (response includes prompt_removal)
    destroy: DELETE /api/outfits/<id>/
    suggest: GET  /api/outfits/suggest/   (candidates only, nothing saved)
    """
    serializer_class = OutfitSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Outfit.objects.filter(owner=self.request.user).prefetch_related("items")
        # Optional ?rating=UP|DOWN, e.g. the Saved Outfits page uses ?rating=UP.
        rating = self.request.query_params.get("rating")
        if rating:
            qs = qs.filter(rating=rating.upper())
        return qs

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)

    def create(self, request, *args, **kwargs):
        # Same as the default create, plus a `prompt_removal` flag: true when
        # the outfit was just rated thumbs down, so the UI knows to ask
        # "remove this outfit?" (confirming = DELETE /api/outfits/<id>/).
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        data = dict(serializer.data)
        data["prompt_removal"] = serializer.instance.rating == Outfit.Rating.DOWN
        return Response(data, status=status.HTTP_201_CREATED)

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
