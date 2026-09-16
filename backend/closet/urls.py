from rest_framework.routers import DefaultRouter
from .views import ClothingItemViewSet

router = DefaultRouter()
router.register(r"items", ClothingItemViewSet, basename="clothing-item")

urlpatterns = router.urls