from django.shortcuts import get_object_or_404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Collection, Outfit
from .serializers import CollectionSerializer


class CollectionViewSet(viewsets.ModelViewSet):
    serializer_class = CollectionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Collection.objects.filter(owner=self.request.user).prefetch_related("outfits__items")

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