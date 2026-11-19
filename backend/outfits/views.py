from datetime import datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response

from closet.serializers import ClothingItemSerializer
from .models import Outfit
from .serializers import OutfitSerializer
from .matching import best_next_buy, suggest_outfits
from .wearlog_views import WearLogActionsMixin
from .text_request import LLMError, parse_outfit_request
from .weather import get_current_weather_band, resolve_forecast, search_places


def _parse_bool(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes", "on")


def _local_now() -> datetime:
    return datetime.now(ZoneInfo(settings.TIME_ZONE))


def _parse_when(date_str: str | None, time_str: str | None) -> datetime:
    """
    Build the wall-clock time to look up weather for. Missing date = today;
    missing time = noon on a given date, or the current hour when no date was
    given. Raises ValueError on bad input.
    """
    now = _local_now()
    day = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else now.date()
    if time_str:
        t = datetime.strptime(time_str, "%H:%M").time()
    elif date_str:
        t = time(12, 0)
    else:
        t = time(now.hour, 0)
    return datetime.combine(day, t)


class OutfitViewSet(WearLogActionsMixin, viewsets.ModelViewSet):
    """
    list:    GET  /api/outfits/
    list:    GET  /api/outfits/?rating=UP  (optional rating filter)
    create:  POST /api/outfits/           (response includes prompt_removal)
    destroy: DELETE /api/outfits/<id>/
    suggest: GET  /api/outfits/suggest/   (candidates only, nothing saved)
    best_next_buy: GET /api/outfits/best_next_buy/  (top 3 items that unlock the most outfits)
    places:  GET  /api/outfits/places/?q=  (city autocomplete)
    suggest_from_text: POST /api/outfits/suggest_from_text/  {"message": "..."}
    """
    serializer_class = OutfitSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        qs = Outfit.objects.filter(owner=self.request.user).select_related("socks").prefetch_related("items")
        # Removed outfits stay in the database (for hiding + dislike learning)
        # but never show up in lists. Detail routes still find them.
        if self.action == "list":
            qs = qs.filter(removed=False)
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

    def perform_destroy(self, instance):
        # Deleting a thumbs-down outfit just marks it removed, so it stays
        # hidden for good and still counts toward dislike learning. Anything
        # else (e.g. a saved thumbs-up outfit) is deleted for real.
        if instance.rating == Outfit.Rating.DOWN:
            instance.removed = True
            instance.removed_at = timezone.now()
            instance.save(update_fields=["removed", "removed_at"])
        else:
            instance.delete()

    @action(detail=False, methods=["get"])
    def best_next_buy(self, request):
        """GET /api/outfits/best_next_buy/ -> the top 3 items to buy next,
        i.e. the ones that unlock the most new outfits."""
        return Response({"suggestions": best_next_buy(request.user)})

    @action(detail=False, methods=["get"])
    def places(self, request):
        """GET /api/outfits/places/?q=new y -> up to 5 matching cities, for
        the location autocomplete. Returns [] for queries under 3 characters."""
        return Response(search_places(request.query_params.get("q", "")))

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
        # Optional, only used when factor_weather is on: forecast for a
        # chosen day (?date=YYYY-MM-DD, optional ?time=HH:MM) and place
        # (?location=Paris). Omit both for the live weather at the default
        # location, as before.
        date_str = request.query_params.get("date")
        time_str = request.query_params.get("time")
        location = (request.query_params.get("location") or "").strip()
        # Exact coordinates, sent when the user picked a city from the
        # autocomplete list (see the `places` action) -- skips re-guessing
        # which "Paris" they meant.
        try:
            lat = float(request.query_params["lat"]) if "lat" in request.query_params else None
            lon = float(request.query_params["lon"]) if "lon" in request.query_params else None
        except ValueError:
            return Response({"detail": "lat and lon must be numbers."},
                            status=status.HTTP_400_BAD_REQUEST)

        weather = None  # what the UI shows: {band, location, when, note}
        if factor_weather and (date_str or location or lat is not None):
            try:
                when = _parse_when(date_str, time_str)
            except ValueError:
                return Response({"detail": "date must be YYYY-MM-DD and time HH:MM."},
                                status=status.HTTP_400_BAD_REQUEST)
            weather = resolve_forecast(when, location or None, lat, lon)
            weather["when"] = when.isoformat()
            weather_band = weather["band"]
            # Only filter when we actually have a forecast -- otherwise the
            # matcher would silently swap in today's weather instead.
            use_weather = weather_band is not None
        elif factor_weather:
            weather_band = weather_band or get_current_weather_band()
            weather = {"band": weather_band, "location": None, "when": None, "note": None}
            use_weather = True
        else:
            use_weather = False

        # Pagination: ?page=2&page_size=6. `seed` keeps the shuffled order the
        # same from page to page (the frontend picks a new one per search).
        def _int(name, default, minimum=1, maximum=None):
            try:
                value = int(request.query_params.get(name, default))
            except (TypeError, ValueError):
                value = default
            value = max(minimum, value)
            return min(value, maximum) if maximum else value

        page_size = _int("page_size", 6, maximum=24)
        seed = _int("seed", 0, minimum=0) if "seed" in request.query_params else None

        candidates = suggest_outfits(
            request.user,
            occasion=occasion,
            weather_band=weather_band,
            factor_weather=use_weather,
            limit=None,
            seed=seed,
        )
        total = len(candidates)
        pages = max(1, -(-total // page_size))  # ceil
        page = min(_int("page", 1), pages)
        start = (page - 1) * page_size
        outfits = [
            ClothingItemSerializer(outfit_items, many=True, context={"request": request}).data
            for outfit_items in candidates[start : start + page_size]
        ]
        return Response({
            "outfits": outfits,
            "weather": weather,
            "total": total,
            "page": page,
            "pages": pages,
            "page_size": page_size,
        })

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

        occasion, when, location = parsed["occasion"], parsed["datetime"], parsed["location"]
        if when is None and location:
            when = _parse_when(None, None)  # a place but no time: use right now
        weather = resolve_forecast(when.replace(tzinfo=None), location) if when else None
        weather_band = weather["band"] if weather else None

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
            "location": weather["location"] if weather else None,
            "weather_note": weather["note"] if weather else None,
            "outfits": outfits,
        })
