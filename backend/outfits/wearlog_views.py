from datetime import date, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import WearLog
from .serializers import WearLogSerializer


class WearLogActionsMixin:
    """
    Wear log endpoints, mixed into OutfitViewSet:
      POST   /api/outfits/<id>/wear/            {"date": "2026-11-10"}  (date optional = today)
      GET    /api/outfits/wear_log/?month=2026-11   (month optional = everything)
      DELETE /api/outfits/wear_log/<log_id>/
    Past dates and today are allowed, future dates are not. The same outfit can be
    logged on several days, and several outfits on one day.
    """

    @action(detail=True, methods=["post"])
    def wear(self, request, pk=None):
        outfit = self.get_object()
        raw = request.data.get("date")
        if raw:
            try:
                day = date.fromisoformat(str(raw))
            except ValueError:
                return Response({"detail": "date must be YYYY-MM-DD."},
                                status=status.HTTP_400_BAD_REQUEST)
        else:
            day = timezone.localdate()
        # One day of slack so a user ahead of the server's timezone isn't rejected.
        if day > timezone.localdate() + timedelta(days=1):
            return Response({"detail": "date can't be in the future."},
                            status=status.HTTP_400_BAD_REQUEST)

        entry, created = WearLog.objects.get_or_create(
            owner=request.user, outfit=outfit, date=day
        )
        data = WearLogSerializer(entry, context=self.get_serializer_context()).data
        return Response(data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=False, methods=["get"])
    def wear_log(self, request):
        qs = (
            WearLog.objects.filter(owner=request.user)
            .select_related("outfit", "outfit__socks")
            .prefetch_related("outfit__items")
        )
        month = request.query_params.get("month")
        if month:
            try:
                year, mon = (int(part) for part in month.split("-"))
                start = date(year, mon, 1)
            except (ValueError, TypeError):
                return Response({"detail": "month must be YYYY-MM."},
                                status=status.HTTP_400_BAD_REQUEST)
            end = date(year + 1, 1, 1) if mon == 12 else date(year, mon + 1, 1)
            qs = qs.filter(date__gte=start, date__lt=end)
        return Response(WearLogSerializer(qs, many=True, context=self.get_serializer_context()).data)

    @action(detail=False, methods=["delete"], url_path=r"wear_log/(?P<log_id>[0-9]+)")
    def wear_log_entry(self, request, log_id=None):
        entry = get_object_or_404(WearLog, pk=log_id, owner=request.user)
        entry.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
