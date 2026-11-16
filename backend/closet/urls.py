from rest_framework.routers import DefaultRouter
from .views import ClothingItemViewSet, TagEditViewSet

router = DefaultRouter()
router.register(r"items", ClothingItemViewSet, basename="clothing-item")
router.register(r"tag_edits", TagEditViewSet, basename="tag-edit")

urlpatterns = router.urls