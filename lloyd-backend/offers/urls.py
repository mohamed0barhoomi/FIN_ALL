from rest_framework.routers import DefaultRouter

from .views import OfferViewSet, ProviderViewSet

router = DefaultRouter(trailing_slash=True)
router.include_root_view = False
router.register("providers", ProviderViewSet, basename="provider")
router.register("offers", OfferViewSet, basename="offer")

urlpatterns = router.urls
