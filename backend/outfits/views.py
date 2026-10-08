from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response

from closet.serializers import ClothingItemSerializer
from .models import Outfit
from .serializers import OutfitSerializer
from .matching import suggest_outfits
from .text_request import LLMError, parse_outfit_request
from .weather import get_weather_band_at


def _parse_bool(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


class OutfitViewSet(viewsets.ModelViewSet):
    """
    list:    GET  /api/outfits/
    list:    GET  /api/outfits/?rating=UP  (optional rating filter)
    create:  POST /api/outfits/           (response includes prompt_removal)
    destroy: DELETE /api/outfits/<id>/
    suggest: GET  /api/outfits/suggest/   (candidates only, nothing saved)
    suggest_from_text: POST /api/outfits/suggest_from_text/  {"message": "..."}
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

    @action(detail=False, methods=["post"])
    def suggest_from_text(self, request):
        """
        Body: {"message": "dinner with my in-laws tomorrow at 7pm"}

        An LLM pulls out the occasion and the date/time, the forecast for
        that hour picks a weather band, and the normal outfit matcher returns
        up to 3 outfits. If the occasion or time can't be worked out (or the
        forecast isn't available) that filter is simply skipped.
        """
        message = (request.data.get("message") or "").strip()
        if not message:
            return Response({"detail": "message is required."}, status=status.HTTP_400_BAD_REQUEST)
        if len(message) > 500:
            return Response({"detail": "message must be 500 characters or fewer."},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            parsed = parse_outfit_request(message)
        except LLMError as e:
            return Response({"detail": f"Couldn't read your request: {e}"},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)

        occasion, when = parsed["occasion"], parsed["datetime"]
        weather_band = get_weather_band_at(when) if when else None

        candidates = suggest_outfits(
            request.user,
            occasion=occasion,
            weather_band=weather_band,
            factor_weather=weather_band is not None,  # only filter when we have a forecast
            limit=3,
        )
        outfits = [
            ClothingItemSerializer(items, many=True, context={"request": request}).data
            for items in candidates
        ]
        return Response({
            "occasion": occasion,
            "datetime": when.isoformat() if when else None,
            "weather_band": weather_band,
            "outfits": outfits,
        })
